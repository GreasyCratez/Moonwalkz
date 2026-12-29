// moonwalkz_engine.h - Moonwalkz DSP: a dual dynamic flanger, a six-stage series delay network with a triangle LFO on
// every stage, and a dual barberpole phaser, modelled on the Meris Polymoon (manual v4: numbers and behaviour only).
//
// SPDX-License-Identifier: MIT
//
// Signal flow (stereo in, stereo out):
//
//   inL/inR --+--------------------------------------------------------------+--> dry (x1, Kill Dry removes it)
//             |                                                              |
//             +-> dynamic flanger L / R (envelope or LFO swept comb,         |
//             |     negative feedback optional) --+--> direct 0.5 x delayed --+--> wetL / wetR
//             |                                   |                           |
//             +----------- mono sum --------------+-> network input           |
//                                                     |                        |
//    +--------------------------------------------------------------------+  |
//    | stage 1 -> stage 2 -> ... -> stage n   (n = Multiply, 1..6;        |  |
//    |   every stage is T/n long, has its own self feedback (Dimension),  |  |
//    |   its own tap to the output (panned, levelled) and its own         |--+
//    |   triangle LFO: stage 1 = Early Mod, stage n = Late Mod,           |
//    |   the stages between them = gentle copies of Late)                 |
//    |   the last stage feeds back to the input (Feedback, Feedback       |
//    |   Filter, soft limiter, DC blocker)                                |
//    +--------------------------------------------------------------------+
//   wet -> dual barberpole phaser (L travels up, R down) -> Mix -> + dry -> Level
//
// Our readings (the manual gives no number) are listed in docs/DESIGN.md.
// CPU: the network is mono (the pedal's taps are panned to stereo); linear-interpolated reads; control values are
// recomputed every 32 samples; no per-sample transcendentals.
#pragma once

#include "gc_memory.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace mw {

constexpr int kStages = 6;
constexpr int kBufLen = 1 << 18;          // 262144 samples per stage: 2.4 s at up to 96 kHz, with margin
constexpr int kBufMask = kBufLen - 1;
constexpr int kFlLen = 2048;              // flanger line (8 ms at up to 96 kHz, with margin)
constexpr int kSub = 32;                  // control-rate block

inline float clamp127(float v) { return std::min(127.0f, std::max(0.0f, v)); }
inline int iv(float v) { return (int)std::lround(clamp127(v)); }

// ---- knob maps (the pedal's own CC values: manual section 9 / 10) ------------------------------------------------
inline float levelGain(float v) { v = clamp127(v); return v <= 64.0f ? std::pow(v / 64.0f, 1.6f) : 1.0f + (v - 64.0f) / 63.0f; }
inline float timeMs(float v) { return std::max(10.0f, 1200.0f * clamp127(v) / 127.0f); }            // CC 80 = 756 ms (manual: 760)
inline float fbOf(float v) { return clamp127(v) / 127.0f; }                                          // CC 101 = 80 % (manual)
inline float dimOf(float v) { return clamp127(v) / 127.0f; }                                         // CC 105 = 83 % (manual)
inline float wetOfMix(float v) { return std::min(1.0f, clamp127(v) / 103.0f); }                      // CC 93 = 90 %, CC 111 = 100 %
inline int multiplyOf(float v) { const int i = iv(v); return i <= 7 ? 1 : i <= 32 ? 2 : i <= 62 ? 3 : i <= 87 ? 4 : i <= 115 ? 5 : 6; }
inline int sectionOf(float v) { return std::min(15, iv(v) >> 3); }                                   // the 16 sections of 8 CC values
inline int flangerMode(float v) { const int i = iv(v); return i <= 32 ? 0 : i <= 88 ? 1 : 2; }       // 0 env down, 1 env up, 2 LFO
inline float tiltOf(float v) { return (clamp127(v) - 63.0f) / 64.0f; }                               // -1 dark .. +1 bright
inline bool dynamicsOn(float v) { return iv(v) >= 2; }
// Delay Level: 0 = auto (scaled by Multiply), 1..127 = -12 .. 0 dB
inline bool delayLevelAuto(float v) { return iv(v) < 1; }
inline float delayLevelGain(float v) { return std::pow(10.0f, (-12.0f + 12.0f * (clamp127(v) - 1.0f) / 126.0f) / 20.0f); }
inline float flangerHz(float v) { return 0.05f * std::pow(120.0f, clamp127(v) / 127.0f); }           // LFO speed 0.05 .. 6 Hz
inline float flangerAttackMs(float v) { return 1.0f * std::pow(300.0f, 1.0f - clamp127(v) / 127.0f); } // fast .. 300 ms; CC 62 = ~17 ms
inline float phaserHz(int mode, float tq)                                                              // 0 off, 1 slow, 2 whole, 3 quarter
{
    if (mode == 1) return 0.1f;
    float per = mode == 2 ? 4.0f * tq : tq;
    while (per < 0.4f) per *= 2.0f;                      // a barberpole faster than 2.5 Hz is a buzz: use the octave below
    return 1.0f / per;
}

// one of the sixteen modulation sections
struct ModSec { int kind; float hz, ms, rd, ru; };       // kind 0 off, 1 triangle (hz, ms peak-to-peak), 2 pitch pair, 3 mute + up
inline const ModSec& modSec(int s)
{
    static const ModSec t[16] = {
        { 0, 0, 0, 1, 1 },
        { 1, 0.25f, 0.4f, 1, 1 }, { 1, 0.8f, 0.8f, 1, 1 }, { 1, 0.8f, 4.0f, 1, 1 }, { 1, 3.0f, 4.0f, 1, 1 }, { 1, 5.0f, 12.0f, 1, 1 },
        { 1, 24.0f, 0.5f, 1, 1 }, { 1, 48.0f, 0.5f, 1, 1 }, { 1, 96.0f, 0.5f, 1, 1 },
        { 2, 0, 0, 0.8909f, 1.1225f },    // major second down & up
        { 2, 0, 0, 0.5f, 1.1892f },       // octave down & minor third up
        { 2, 0, 0, 0.6674f, 1.3348f },    // fifth down & fourth up
        { 3, 0, 0, 0.0f, 1.3348f },       // tremolo mute + fourth up
        { 2, 0, 0, 0.5f, 1.4983f },       // octave down & fifth up
        { 2, 0, 0, 0.6674f, 2.0f },       // fifth down & octave up
        { 2, 0, 0, 0.5f, 2.0f },          // octave down & octave up
    };
    return t[std::min(15, std::max(0, s))];
}

struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

inline float softLoop(float x)       // cubic soft limit for the feedback path (unity small-signal gain, bound 0.444)
{
    x *= 1.5f;
    if (x > 1.0f) x = 1.0f; else if (x < -1.0f) x = -1.0f;
    return (x - x * x * x * (1.0f / 3.0f)) * (1.0f / 1.5f);
}

inline float flush(float x) { return std::fabs(x) < 1e-15f ? 0.0f : x; }

// the sections' asymmetric triangle: phase p in 0..1, rising for fraction `rise` of the cycle
struct Tri
{
    float ph = 0.0f, inc = 0.0f, rise = 0.5f, amp = 0.0f;
    bool mute = false;
    float gain = 1.0f;
    inline float tick()
    {
        ph += inc; if (ph >= 1.0f) ph -= 1.0f;
        const float t = ph < rise ? ph / rise : (1.0f - ph) / (1.0f - rise);
        return amp * (t - 0.5f);
    }
    inline float muteGain()
    {
        const float tgt = (mute && ph < rise) ? 0.0f : 1.0f;
        gain += (tgt - gain) * 0.02f;
        return gain;
    }
};

struct Settings
{
    float level = 64, time = 80, feedback = 101, mix = 93, multiply = 0, dimension = 0, dynamics = 0, early = 5, fbFilter = 63,
          delayLevel = 0, late = 4, flMode = 0, flSpeed = 62;
    bool engage = true, dotted = false, half = false, flFb = false, killDry = false, trails = true, glide = true;
    int phaser = 0;                    // 0 off, 1 slow 0.1 Hz, 2 sync whole note, 3 sync quarter note
    double quarterSec = 0.76;          // the tempo's quarter note in seconds (the plugin resolves Time / tap / MPC tempo)
    // BENT (all inert while bend is false)
    bool bend = false;
    float bWander = 0, bRot = 0, bStarve = 0, bLeak = 0, bHum = 0, bShred = 0;
    int bWord = 0;                     // 0 float (stock), 1 12 bit, 2 8 bit stored samples
};

class Engine
{
public:
    Engine()
    {
        for (auto& b : buf_) b.assign((size_t)kBufLen, 0.0f);
        for (auto& f : fl_) f.line.assign((size_t)kFlLen, 0.0f);
        reset();
    }

    void prepare(float fs) { fs_ = std::min(96000.0f, std::max(8000.0f, fs)); updateRates(); }

    void reset()
    {
        for (auto& b : buf_) b.clear();      // writing starts at 0 again, below
        for (auto& f : fl_) { std::fill(f.line.begin(), f.line.end(), 0.0f); f.w = 0; f.env = 0; f.fbk = 0; f.ph = 0; f.d = 20.0f; }
        w_ = 0;
        for (int k = 0; k < kStages; ++k) { tg_[k] = 0; fg_[k] = 0; lfo_[k] = Tri(); y_[k] = 0; stageOn_[k] = false; }
        late1_ = Tri();
        fl_[1].ph = 0.25f;
        fbDc_x_ = fbDc_y_ = fbLp_ = 0; fbOut_ = 0;
        Lcur_ = 0; started_ = false;
        engT_ = 0; wetG_ = 0; mixG_ = 1; flOn_ = 0; phMix_ = 0; killT_ = 1; levS_ = 1; levDryS_ = 1; levDryT_ = 1; fbS_ = 0; dimS_ = 0; dlS_ = 0;
        std::memset(pz_, 0, sizeof pz_); std::memset(pfb_, 0, sizeof pfb_);
        phase_ = 0; phWasOn_ = false; clearPending_ = false;
        humPh_ = 0; leakL_ = leakR_ = 0; wanderTgt_ = wanderCur_ = 0; wanderCnt_ = 0;
        bendRng_ = Rng(0x6C8E9CF5u);
        shredPh_[0] = 0.0f; shredPh_[1] = 0.33f; shredPh_[2] = 0.66f;
        nAct_ = 1;
    }

    void set(const Settings& s) { s_ = s; }

    // in / out may be the same buffers.
    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        for (auto& b : buf_) b.tend(n);
        int pos = 0;
        while (pos < n)
        {
            const int m = std::min(kSub, n - pos);
            control(m);
            for (int i = 0; i < m; ++i) sample(inL[pos + i], inR[pos + i], outL[pos + i], outR[pos + i]);
            pos += m;
        }
    }

    // measurement helpers for the tests
    float lastTimeSamples() const { return Lcur_ * (float)nAct_; }
    int stages() const { return nAct_; }
    float phaserRate() const { return phRate_; }
    float flangerMinMs() const { return flMin_ * 1000.0f / fs_; }
    float flangerMaxMs() const { return flMax_ * 1000.0f / fs_; }
    float effTime() const { return tEff_; }

private:
    struct Flanger { std::vector<float> line; int w = 0; float env = 0, fbk = 0, ph = 0, d = 20.0f; };

    void updateRates()
    {
        kSlewFast_ = 1.0f - std::exp(-1.0f / (0.015f * fs_));
        kSlewGlide_ = 1.0f - std::exp(-1.0f / (0.30f * fs_));
        kGain_ = 1.0f - std::exp(-1.0f / (0.006f * fs_));
        kDc_ = 1.0f - 2.0f * 3.14159265f * 20.0f / fs_;
    }

    void clearStage(int k) { buf_[k].clear((size_t)w_); y_[k] = 0; }

    // ---- control rate (every <= 32 samples) -------------------------------------------------------------------------
    void control(int m)
    {
        if (!started_) { updateRates(); }
        const Settings& s = s_;
        // time: the quarter note, dotted eighth, half speed
        double tq = std::min(1.2, std::max(0.01, s.quarterSec));
        if (s.dotted) tq *= 0.75;
        if (s.half) tq *= 2.0;
        tEff_ = (float)tq;
        const float Tsamp = std::min((float)(tq * fs_), (float)(kBufLen - 4096));
        const int nTarget = multiplyOf(s.multiply);
        const float Ltgt = std::max(4.0f, Tsamp / (float)nTarget);
        if (!started_) { Lcur_ = Ltgt; started_ = true; }
        // activation: a stage that is not running starts clean
        for (int k = 0; k < kStages; ++k)
        {
            const bool want = k < nTarget;
            if (want && !stageOn_[k]) { clearStage(k); stageOn_[k] = true; }
            if (!want) stageOn_[k] = false;
        }
        {   // taps: one stage alone sits in the middle; with more, they alternate left / right
            static const float pans[kStages] = { -0.6f, 0.6f, -0.85f, 0.85f, -0.3f, 0.3f };
            for (int k = 0; k < kStages; ++k)
            {
                const float p = nTarget == 1 ? 0.0f : pans[k];
                panL_[k] = std::cos((p + 1.0f) * 0.78539816f); panR_[k] = std::sin((p + 1.0f) * 0.78539816f);
            }
        }
        nAct_ = nTarget;
        // levels
        const float wetBase = wetOfMix(s.mix);
        mixT_ = (s.engage || (s.trails && !s.killDry)) ? wetBase : 0.0f;
        engIn_ = s.engage ? 1.0f : 0.0f;
        const float fb = fbOf(s.feedback);
        const float top = std::min(1.0f, std::max(0.0f, (fb - 0.9f) * 10.0f));
        fbT_ = fb + 0.06f * top * top * (3.0f - 2.0f * top);       // the last tenth of the knob tips the loop into self-oscillation
        dimT_ = dimOf(s.dimension) * 0.75f;
        dlT_ = delayLevelAuto(s.delayLevel) ? std::sqrt(1.0f - 0.9f * fb * fb) / std::sqrt((float)nTarget) : delayLevelGain(s.delayLevel);
        levT_ = levelGain(s.level);
        killT_ = s.killDry ? 0.0f : 1.0f;
        levDryT_ = s.engage ? levT_ : 1.0f;   // bypass is transparent: the dry skips Level when Engage is off
        // feedback filter: dark = a low-pass that closes, bright = a first-order high-frequency lift
        const float tilt = tiltOf(s.fbFilter);
        if (tilt < -0.02f) { fbDark_ = true; const float fc = 14000.0f * std::pow(0.045f, -tilt); fbK_ = 1.0f - std::exp(-2.0f * 3.14159265f * fc / fs_); fbAmt_ = 1.0f; }
        else if (tilt > 0.02f) { fbDark_ = false; fbK_ = 1.0f - std::exp(-2.0f * 3.14159265f * 1500.0f / fs_); fbAmt_ = tilt * 1.2f; }
        else { fbDark_ = true; fbK_ = 1.0f; fbAmt_ = 1.0f; }
        // smoothing of the stage length (glide on = tempo changes glide)
        const float kL = s.glide ? kSlewGlide_ : kSlewFast_;
        // wander (BENT)
        if (s.bend && s.bWander > 0.0f)
        {
            if (--wanderCnt_ <= 0) { wanderTgt_ = bendRng_.next(); wanderCnt_ = (int)(0.25f * fs_ / (float)m) + 1; }
            wanderCur_ += (wanderTgt_ - wanderCur_) * 0.02f;
        }
        else wanderCur_ = 0.0f;
        // LFOs
        {
            const float shred = (s.bend && s.bShred > 0.0f) ? s.bShred / 127.0f : 0.0f;
            const ModSec& e = modSec(sectionOf(s.early));
            const ModSec& l = modSec(sectionOf(s.late));
            const float Lnow = Lcur_;
            for (int k = 0; k < kStages; ++k) { lfo_[k].amp = 0.0f; lfo_[k].mute = false; }
            // early on stage 0, late on the last active stage, gentle copies on the stages between
            setLfo(lfo_[0], e, Lnow, 1.0f, 1.0f, shred, sectionOf(s.early));
            if (nTarget > 1) setLfo(lfo_[nTarget - 1], l, Lnow, 1.0f, 1.0f, shred, sectionOf(s.late));
            else { setLfo(late1_, l, Lnow, 1.0f, 1.0f, shred, sectionOf(s.late)); }
            static const float spd[4] = { 1.13f, 0.87f, 1.21f, 0.93f };
            for (int k = 1; k < nTarget - 1; ++k)
                if (l.kind == 1) setLfo(lfo_[k], l, Lnow, 0.30f, spd[(k - 1) & 3], shred, sectionOf(s.late));
            if (nTarget == 1 && l.kind == 0) late1_.amp = 0.0f;
            if (shred > 0.0f)
            {
                for (int k = 0; k < nTarget; ++k)
                {
                    shredPh_[k % 3] += (3.0f + 9.0f * shred) * (float)m / fs_ * (1.0f + 0.1f * (float)k);
                    if (shredPh_[k % 3] >= 1.0f) shredPh_[k % 3] -= 1.0f;
                }
            }
        }
        Lstep_ = kL;
        Ltgt_ = Ltgt;
        // flanger
        {
            const float dn = clamp127(s.dynamics) / 127.0f;
            flTarget_ = dynamicsOn(s.dynamics) ? 1.0f : 0.0f;
            flMode_ = flangerMode(s.flMode);
            const float dmax = (0.5f + 5.5f * dn) * 0.001f * fs_;
            const float dmin = 0.25f * 0.001f * fs_;
            flMin_ = dmin; flMax_ = std::min(dmax, (float)(kFlLen - 8));
            flEnvGain_ = 4.0f + 60.0f * dn * dn;
            flAtt_ = 1.0f - std::exp(-1.0f / (flangerAttackMs(s.flSpeed) * 0.001f * fs_));
            flRel_ = 1.0f - std::exp(-1.0f / (0.150f * fs_));
            flInc_ = flangerHz(s.flSpeed) / fs_;
            flFbk_ = s.flFb ? 0.6f : 0.0f;
            flKd_ = 1.0f - std::exp(-1.0f / (0.004f * fs_));
        }
        // phaser
        {
            phTarget_ = s.phaser > 0 ? 1.0f : 0.0f;
            if (s.phaser > 0)
            {
                const float rate = phaserHz(s.phaser, tEff_);
                phRate_ = rate;
                phase_ += rate * (float)m / fs_;
                phase_ -= std::floor(phase_);
                if (!phWasOn_) { std::memset(pz_, 0, sizeof pz_); std::memset(pfb_, 0, sizeof pfb_); }
                phWasOn_ = true;
            }
            else if (phMix_ < 1e-4f) phWasOn_ = false;
            if (phWasOn_)
            {
                for (int c = 0; c < 2; ++c)
                    for (int i = 0; i < 3; ++i)
                    {
                        float ph = c == 0 ? phase_ + (float)i / 3.0f : -phase_ + (float)i / 3.0f;
                        ph -= std::floor(ph);
                        pw_[c][i] = 0.5f - 0.5f * std::cos(6.28318531f * ph);
                        const float f = 180.0f * std::exp(2.9444f * ph);     // 180 Hz .. 3.4 kHz (ratio 19)
                        const float wt = std::tan(3.14159265f * std::min(f, 0.45f * fs_) / fs_);
                        pa_[c][i] = (1.0f - wt) / (1.0f + wt);
                    }
            }
        }
        // bypass without trails: once the wet has faded, clear the network once
        if (!s.engage && !s.trails && wetG_ < 1e-4f && !clearPending_) { clearPending_ = true; for (int k = 0; k < kStages; ++k) clearStage(k); for (auto& f : fl_) std::fill(f.line.begin(), f.line.end(), 0.0f); fbOut_ = 0; }
        if (s.engage || s.trails) clearPending_ = false;
    }

    void setLfo(Tri& t, const ModSec& sec, float L, float ampScale, float spdScale, float shred, int secIdx)
    {
        (void)secIdx;
        t.mute = false;
        if (sec.kind == 0) { t.amp = 0.0f; return; }
        if (sec.kind == 1)
        {
            t.rise = 0.5f;
            const float spd = 1.0f + 3.0f * shred;
            t.inc = sec.hz * spdScale * spd / fs_;
            t.amp = std::min(sec.ms * 0.001f * fs_ * ampScale * (1.0f + shred), 0.35f * L);
        }
        else
        {
            const float s1 = sec.kind == 3 ? 0.5f : 1.0f - sec.rd;     // delay grows while the pitch is down
            const float s2 = sec.ru - 1.0f;                            // delay shrinks while the pitch is up
            const float A = std::min(0.015f * fs_, 0.7f * L);
            const float P = A * (1.0f / s1 + 1.0f / s2);
            t.inc = 1.0f / std::max(8.0f, P);
            t.rise = std::min(0.98f, std::max(0.02f, s2 / (s1 + s2)));
            t.amp = A;
            t.mute = sec.kind == 3;
        }
    }

    // ---- per sample ---------------------------------------------------------------------------------------------------
    inline float readLine(const gc::Twin<float>& b, int w, float d) const
    {
        const int id = (int)d;
        const float fr = d - (float)id;
        const int r = (w - id) & kBufMask;
        return b[(size_t)r] * (1.0f - fr) + b[(size_t)((r - 1) & kBufMask)] * fr;
    }

    inline float readFl(const Flanger& f, float d) const
    {
        const int id = (int)d;
        const float fr = d - (float)id;
        const int r = (f.w - id) & (kFlLen - 1);
        return f.line[(size_t)r] * (1.0f - fr) + f.line[(size_t)((r - 1) & (kFlLen - 1))] * fr;
    }

    static inline float sinP(float ph)       // parabolic sine, ph 0..1
    {
        float x = ph * 2.0f - 1.0f;
        float y = 4.0f * x * (1.0f - std::fabs(x));
        return -y;
    }

    void sample(float xl, float xr, float& ol, float& orr)
    {
        const Settings& s = s_;
        // smoothed gains
        engT_ += (engIn_ - engT_) * kGain_;
        wetG_ += (mixT_ - wetG_) * kGain_;
        fbS_ += (fbT_ - fbS_) * kGain_;
        dimS_ += (dimT_ - dimS_) * kGain_;
        dlS_ += (dlT_ - dlS_) * kGain_;
        levS_ += (levT_ - levS_) * kGain_;
        levDryS_ += (levDryT_ - levDryS_) * kGain_;
        mixG_ += (killT_ - mixG_) * kGain_;
        flOn_ += (flTarget_ - flOn_) * kGain_;
        phMix_ += (phTarget_ - phMix_) * kGain_;
        Lcur_ += (Ltgt_ - Lcur_) * Lstep_;

        // ---- dynamic flangers ---------------------------------------------------------------------------------------
        float fx[2] = { xl, xr }, fy[2] = { 0.0f, 0.0f }, fo[2] = { xl, xr };
        if (flOn_ > 1e-4f)
        {
            for (int c = 0; c < 2; ++c)
            {
                Flanger& f = fl_[c];
                const float x = fx[c];
                float tgt;
                if (flMode_ == 2)
                {
                    f.ph += flInc_; if (f.ph >= 1.0f) f.ph -= 1.0f;
                    tgt = flMin_ + (flMax_ - flMin_) * (0.5f + 0.5f * sinP(f.ph));
                }
                else
                {
                    const float a = std::fabs(x);
                    f.env += (a > f.env ? flAtt_ : flRel_) * (a - f.env);
                    const float e = std::min(1.0f, f.env * flEnvGain_);
                    tgt = flMin_ + (flMax_ - flMin_) * (flMode_ == 0 ? 1.0f - e : e);
                }
                f.d += (tgt - f.d) * flKd_;
                const float y = readFl(f, std::max(1.0f, f.d));
                f.line[(size_t)f.w] = flush(x - flFbk_ * y) + 1e-18f;
                f.w = (f.w + 1) & (kFlLen - 1);
                fy[c] = y;
                fo[c] = x + (0.5f * (x + y) - x) * flOn_;
            }
        }
        // ---- the network input (mono) -----------------------------------------------------------------------------------
        float xin = 0.5f * (fo[0] + fo[1]);
        if (s.bend && s.bLeak > 0.0f) xin += 0.5f * (s.bLeak / 127.0f) * 0.5f * (leakL_ + leakR_);
        xin *= engT_;

        const int N = nAct_;
        // loop signal back from the stage that is last now
        float loop = 0.0f;
        for (int k = 0; k < kStages; ++k)
        {
            const float tg = (k == N - 1) ? 1.0f : 0.0f;
            fg_[k] += (tg - fg_[k]) * kGain_;
            if (fg_[k] > 1e-5f) loop += fg_[k] * y_[k];
        }
        // feedback filter, soft limit, DC block
        {
            float v = loop;
            if (s.bend && s.bStarve > 0.0f)
            {
                const float steps = std::pow(2.0f, 15.0f - 11.0f * s.bStarve / 127.0f);
                v = std::floor(v * steps + 0.5f) / steps;
            }
            fbLp_ += fbK_ * (v - fbLp_);
            fbLp_ = flush(fbLp_);
            float f;
            if (fbDark_) f = fbLp_ * (fbAmt_) + v * (1.0f - fbAmt_);
            else f = v + fbAmt_ * (v - fbLp_);
            f = softLoop(f);
            const float yy = f - fbDc_x_ + kDc_ * fbDc_y_;
            fbDc_x_ = f; fbDc_y_ = flush(yy);
            fbOut_ = fbDc_y_;
        }
        const float netIn = xin + fbS_ * fbOut_ + 1e-18f;

        float wl = 0.0f, wr = 0.0f;
        float prev = netIn;
        int nProc = N;
        for (int k = N; k < kStages; ++k) { tg_[k] += (0.0f - tg_[k]) * kGain_; if (tg_[k] > 1e-4f) nProc = k + 1; else tg_[k] = 0.0f; }
        const bool bendOn = s.bend;
        const float wander = bendOn ? wanderCur_ * s.bWander / 127.0f * 0.04f * Lcur_ : 0.0f;
        for (int k = 0; k < nProc; ++k)
        {
            float d = Lcur_ + wander;
            if (k < N)
            {
                tg_[k] += (1.0f - tg_[k]) * kGain_;
                float m = lfo_[k].amp != 0.0f ? lfo_[k].tick() : 0.0f;
                if (k == 0 && N == 1) m += late1_.amp != 0.0f ? late1_.tick() : 0.0f;
                d += m;
                if (bendOn && s.bShred > 0.0f)
                    d += 0.0015f * fs_ * (s.bShred / 127.0f) * sinP(shredPh_[k % 3]);
            }
            d = std::min((float)(kBufLen - 8), std::max(2.0f, d));
            float y = readLine(buf_[k], w_, d);
            if (k < N && lfo_[k].mute) y *= lfo_[k].muteGain();
            y = flush(y);
            y_[k] = y;
            float store = prev * (1.0f - dimS_) + y * dimS_;
            if (bendOn)
            {
                if (s.bWord == 1) store = std::floor(store * 2048.0f + 0.5f) * (1.0f / 2048.0f);
                else if (s.bWord == 2) store = std::floor(store * 128.0f + 0.5f) * (1.0f / 128.0f);
                if (s.bRot > 0.0f)
                {
                    const float p = (s.bRot / 127.0f);
                    if (bendRng_.uni() < p * p * 0.004f) store = -store;
                }
            }
            buf_[k][(size_t)w_] = store;
            // the tap
            const float g = tg_[k] * dlS_;
            wl += g * y * panL_[k];
            wr += g * y * panR_[k];
            prev = y;
        }
        w_ = (w_ + 1) & kBufMask;

        // direct flanger tap
        if (flOn_ > 1e-4f) { wl += 0.5f * fy[0] * flOn_; wr += 0.5f * fy[1] * flOn_; }
        // ---- phaser ------------------------------------------------------------------------------------------------------
        if (phWasOn_)
        {
            float in2[2] = { wl + 1e-18f, wr + 1e-18f }, out2[2];
            for (int c = 0; c < 2; ++c)
            {
                const float x = in2[c];
                const float fk = c == 0 ? 0.45f : -0.45f;
                float acc = 0.0f;
                for (int i = 0; i < 3; ++i)
                {
                    float t = x + fk * pfb_[c][i];
                    for (int j = 0; j < 4; ++j)
                    {
                        const float yv = pa_[c][i] * t + pz_[c][i][j];
                        pz_[c][i][j] = t - pa_[c][i] * yv;
                        t = yv;
                    }
                    pfb_[c][i] = t;
                    acc += pw_[c][i] * 0.5f * (x + t);
                }
                out2[c] = acc * (1.0f / 1.5f);
            }
            wl = wl + (out2[0] - wl) * phMix_;
            wr = wr + (out2[1] - wr) * phMix_;
        }
        // wet: BENT hum, safety limiter
        if (bendOn && s.bHum > 0.0f)
        {
            humPh_ += 50.0f / fs_; if (humPh_ >= 1.0f) humPh_ -= 1.0f;
            const float h = (s.bHum / 127.0f) * 0.06f * (sinP(humPh_) + 0.5f * sinP(humPh_ * 2.0f - std::floor(humPh_ * 2.0f)));
            wl += h; wr += h;
        }
        leakL_ = wl; leakR_ = wr;
        wl = limit(wl * wetG_);
        wr = limit(wr * wetG_);
        const float dry = mixG_;
        ol = xl * dry * levDryS_ + wl * levS_;
        orr = xr * dry * levDryS_ + wr * levS_;
    }

    static inline float limit(float x)
    {
        const float a = std::fabs(x);
        if (a < 0.8f) return x;
        const float o = 0.8f + 0.15f * std::tanh((a - 0.8f) * 6.6667f);
        return x < 0 ? -o : o;
    }

private:
    float panL_[kStages] = {}, panR_[kStages] = {};
    Settings s_;
    float fs_ = 48000.0f;
    gc::Twin<float> buf_[kStages];      // two copies: a preset pick swaps them, it wipes nothing
    Flanger fl_[2];
    int w_ = 0;
    bool started_ = false, clearPending_ = false;
    float Lcur_ = 0, Ltgt_ = 0, Lstep_ = 0.001f, tEff_ = 0.76f;
    int nAct_ = 1;
    bool stageOn_[kStages];
    float tg_[kStages], fg_[kStages], y_[kStages];
    Tri lfo_[kStages];
    Tri late1_;
    float kSlewFast_ = 0.001f, kSlewGlide_ = 0.0001f, kGain_ = 0.003f, kDc_ = 0.997f;
    float engT_ = 0, engIn_ = 1, wetG_ = 0, mixT_ = 0, mixG_ = 1, killT_ = 1, fbS_ = 0, fbT_ = 0, dimS_ = 0, dimT_ = 0, dlS_ = 0, dlT_ = 1,
          levS_ = 1, levT_ = 1, levDryS_ = 1, levDryT_ = 1, flOn_ = 0, flTarget_ = 0, phMix_ = 0, phTarget_ = 0;
    float fbDc_x_ = 0, fbDc_y_ = 0, fbLp_ = 0, fbOut_ = 0, fbK_ = 1, fbAmt_ = 1;
    bool fbDark_ = true;
    int flMode_ = 0;
    float flMin_ = 12, flMax_ = 100, flEnvGain_ = 10, flAtt_ = 0.01f, flRel_ = 0.001f, flInc_ = 0.0001f, flFbk_ = 0, flKd_ = 0.005f;
    float phase_ = 0, pw_[2][3] = {}, pa_[2][3] = {}, pz_[2][3][4] = {}, pfb_[2][3] = {};
    bool phWasOn_ = false;
    float phRate_ = 0.0f;
    float humPh_ = 0, leakL_ = 0, leakR_ = 0, wanderTgt_ = 0, wanderCur_ = 0;
    int wanderCnt_ = 0;
    float shredPh_[3] = { 0, 0.33f, 0.66f };
    Rng bendRng_;
};

}  // namespace mw
