// dsp_test.cpp - Moonwalkz engine tests and measurements (no framework). Exit code 0 = all pass.
#include "moonwalkz_engine.h"
#include "moonwalkz_map.h"

#include <chrono>
#include <cstdio>
#include <vector>

using namespace mwp;
static int fails = 0;
static mw::Settings cur_;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)
static const float FS = 48000.0f;

static mw::Settings init() { float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i]; return toSettings(v); }

// "wet only, nothing modulated": a delay network by itself
static mw::Settings wetOnly()
{
    mw::Settings s = init();
    s.killDry = true; s.mix = 127; s.early = 0; s.late = 0; s.feedback = 0; s.dimension = 0; s.dynamics = 0; s.delayLevel = 127; s.level = 64;
    s.phaser = 0; s.glide = false;
    return s;
}

struct Stereo { std::vector<float> l, r; };
static Stereo run(mw::Engine& e, const mw::Settings& s, const std::vector<float>& in, int blk = 128)
{
    Stereo o; o.l.resize(in.size()); o.r.resize(in.size());
    for (size_t p = 0; p < in.size(); p += (size_t)blk)
    {
        const int n = (int)std::min((size_t)blk, in.size() - p);
        e.set(s);
        e.process(&in[p], &in[p], &o.l[p], &o.r[p], n);
    }
    return o;
}
static std::vector<float> sine(double f, double sec, float a = 0.5f)
{
    std::vector<float> v((size_t)(sec * FS));
    for (size_t i = 0; i < v.size(); ++i) v[i] = a * (float)std::sin(2.0 * 3.14159265358979 * f * (double)i / FS);
    return v;
}
static double rms(const std::vector<float>& v, size_t a, size_t b)
{
    double s = 0; for (size_t i = a; i < b; ++i) s += (double)v[i] * v[i];
    return std::sqrt(s / (double)(b - a));
}
static bool finite(const std::vector<float>& v, float lim = 1.0001f)
{
    for (float x : v) if (!std::isfinite(x) || std::fabs(x) > lim) return false;
    return true;
}
static std::vector<float> noise(double sec, float a = 0.4f)
{
    mw::Rng r(77); std::vector<float> v((size_t)(sec * FS)); for (auto& x : v) x = a * r.next(); return v;
}
static std::vector<float> saw(double f, double sec, float a = 0.4f)
{
    std::vector<float> v((size_t)(sec * FS));
    double ph = 0;
    for (size_t i = 0; i < v.size(); ++i)
    {
        const double env = std::exp(-(double)i / FS * 1.5);
        v[i] = a * (float)env * (float)(2.0 * ph - 1.0); ph += f / FS; if (ph >= 1.0) ph -= 1.0;
    }
    return v;
}
static std::vector<float> sum(const Stereo& o) { std::vector<float> v(o.l.size()); for (size_t i = 0; i < v.size(); ++i) v[i] = o.l[i] + o.r[i]; return v; }
static double goertzel(const std::vector<float>& x, size_t a, size_t b, double f)
{
    double re = 0, im = 0;
    for (size_t i = a; i < b; ++i) { const double w = 2.0 * 3.14159265358979 * f * (double)i / FS; re += x[i] * std::cos(w); im -= x[i] * std::sin(w); }
    return std::sqrt(re * re + im * im) / (double)(b - a) * 2.0;
}
static double db(double x) { return 20.0 * std::log10(std::max(1e-12, x)); }

int main()
{
    // ---- knob maps against the manual ---------------------------------------------------------------------------
    CHECK(std::fabs(mw::timeMs(80) - 760.0f) < 8.0f && mw::timeMs(127) == 1200.0f, "time map %.1f", mw::timeMs(80));
    CHECK(std::fabs(mw::fbOf(101) - 0.80f) < 0.02f && std::fabs(mw::fbOf(97) - 0.76f) < 0.02f, "feedback map");
    CHECK(std::fabs(mw::dimOf(105) - 0.83f) < 0.02f, "dimension map");
    CHECK(std::fabs(mw::wetOfMix(93) - 0.90f) < 0.01f && mw::wetOfMix(111) == 1.0f && mw::wetOfMix(0) == 0.0f, "mix map");
    CHECK(mw::multiplyOf(0) == 1 && mw::multiplyOf(7) == 1 && mw::multiplyOf(8) == 2 && mw::multiplyOf(32) == 2 && mw::multiplyOf(33) == 3 &&
          mw::multiplyOf(62) == 3 && mw::multiplyOf(63) == 4 && mw::multiplyOf(87) == 4 && mw::multiplyOf(88) == 5 && mw::multiplyOf(115) == 5 &&
          mw::multiplyOf(116) == 6 && mw::multiplyOf(127) == 6 && mw::multiplyOf(79) == 4, "multiply ranges");
    CHECK(mw::sectionOf(0) == 0 && mw::sectionOf(7) == 0 && mw::sectionOf(8) == 1 && mw::sectionOf(5) == 0 && mw::sectionOf(4) == 0 &&
          mw::sectionOf(18) == 2 && mw::sectionOf(120) == 15 && mw::sectionOf(127) == 15 && mw::sectionOf(95) == 11, "section ranges");
    CHECK(mw::flangerMode(0) == 0 && mw::flangerMode(32) == 0 && mw::flangerMode(33) == 1 && mw::flangerMode(88) == 1 && mw::flangerMode(89) == 2, "flanger mode ranges");
    CHECK(mw::delayLevelAuto(0) && !mw::delayLevelAuto(1) && std::fabs(20.0f * std::log10(mw::delayLevelGain(1)) + 12.0f) < 0.01f &&
          std::fabs(mw::delayLevelGain(127) - 1.0f) < 1e-5f, "delay level");
    CHECK(mw::tiltOf(63) == 0.0f, "feedback filter flat at 63");

    // ---- tap times against Time and Multiply ---------------------------------------------------------------------
    for (float mult : { 0.0f, 20.0f, 50.0f, 70.0f, 100.0f, 127.0f })
    {
        mw::Engine e; mw::Settings s = wetOnly(); s.time = 80; s.multiply = mult;
        std::vector<float> in((size_t)(2.0 * FS), 0.0f); in[100] = 0.5f;
        const auto o = sum(run(e, s, in));
        const int n = mw::multiplyOf(mult);
        const double T = mw::timeMs(80) * 0.001;
        std::vector<double> peaks;
        for (size_t i = 200; i + 1 < o.size(); ++i)
            if (std::fabs(o[i]) > 0.05f && std::fabs(o[i]) >= std::fabs(o[i - 1]) && std::fabs(o[i]) > std::fabs(o[i + 1]) && (peaks.empty() || ((double)i / FS - peaks.back()) > 0.01)) peaks.push_back((double)i / FS - 100.0 / FS);
        bool ok = (int)peaks.size() == n;
        double worst = 0;
        for (int k = 0; k < n && ok; ++k) worst = std::max(worst, std::fabs(peaks[(size_t)k] - T * (k + 1) / n));
        std::printf("MEASURE multiply %d: %zu taps, worst tap-time error %.2f ms (Time %.0f ms)\n", n, peaks.size(), worst * 1000.0, T * 1000.0);
        CHECK(ok && worst < 0.0015, "taps %zu (want %d) error %.4f", peaks.size(), n, worst);
    }
    // ---- tap tempo: dotted eighth and half speed ------------------------------------------------------------------
    {
        const double T0 = 0.5;
        for (int mode = 0; mode < 3; ++mode)
        {
            mw::Engine e; mw::Settings s = wetOnly(); s.multiply = 0; s.quarterSec = T0; s.dotted = mode == 1; s.half = mode == 2;
            std::vector<float> in((size_t)(2.0 * FS), 0.0f); in[100] = 0.5f;
            const auto o = sum(run(e, s, in));
            size_t best = 200; for (size_t i = 200; i < o.size(); ++i) if (std::fabs(o[i]) > std::fabs(o[best])) best = i;
            const double want = T0 * (mode == 1 ? 0.75 : mode == 2 ? 2.0 : 1.0);
            std::printf("MEASURE %s: delay %.1f ms (want %.1f)\n", mode == 0 ? "quarter" : mode == 1 ? "dotted 8th" : "half speed", ((double)best - 100.0) / FS * 1000.0, want * 1000.0);
            CHECK(std::fabs(((double)best - 100.0) / FS - want) < 0.002, "tempo mode %d", mode);
        }
    }
    // ---- delay level -12 dB, Mix 0 dry bit-exact ---------------------------------------------------------------------
    {
        mw::Settings a = wetOnly(), b = wetOnly(); a.multiply = 0; b.multiply = 0; a.delayLevel = 127; b.delayLevel = 1; a.time = b.time = 20;
        mw::Engine e1, e2; const auto in = sine(440, 1.0, 0.4f);
        const auto o1 = run(e1, a, in), o2 = run(e2, b, in);
        const double d = db(rms(o1.l, 24000, 48000)) - db(rms(o2.l, 24000, 48000));
        std::printf("MEASURE delay level 127 vs 1: %.2f dB\n", d);
        CHECK(std::fabs(d - 12.0) < 0.3, "delay level span %.2f", d);
    }
    {
        mw::Engine e; mw::Settings s = init(); s.mix = 0; s.level = 64; const auto in = saw(220, 1.0);
        const auto o = run(e, s, in);
        bool same = true; for (size_t i = 0; i < in.size(); ++i) if (o.l[i] != in[i] || o.r[i] != in[i]) { same = false; break; }
        CHECK(same, "Mix 0 is not bit-exact dry");
        mw::Engine e2; s.phaser = 3; s.dynamics = 100; s.multiply = 127; const auto o2 = run(e2, s, in);
        same = true; for (size_t i = 0; i < in.size(); ++i) if (o2.l[i] != in[i]) { same = false; break; }
        CHECK(same, "Mix 0 with everything on is not bit-exact dry");
    }
    // ---- modulation sections: FM sidebands and pitch intervals ------------------------------------------------------
    for (int sec : { 0, 6, 7, 8 })
    {
        mw::Engine e; mw::Settings s = wetOnly(); s.multiply = 0; s.time = 20; s.early = (float)(sec * 8 + 4);
        const auto o = run(e, s, sine(1000.0, 2.0, 0.4f));
        const double hz = sec == 6 ? 24.0 : sec == 7 ? 48.0 : 96.0;
        const double car = goertzel(o.l, 24000, 96000, 1000.0);
        const double sb = sec == 0 ? goertzel(o.l, 24000, 96000, 1024.0) : goertzel(o.l, 24000, 96000, 1000.0 + hz);
        std::printf("MEASURE section %d: sideband %+.0f Hz = %.1f dB below carrier\n", sec, hz, db(car) - db(sb));
        if (sec == 0) CHECK(db(car) - db(sb) > 35.0, "section 0 must not modulate");
        else CHECK(db(car) - db(sb) < 24.0, "FM sideband missing for section %d (%.1f dB)", sec, db(car) - db(sb));
    }
    {
        static const struct { int sec; double down, up; const char* name; } iv[] = {
            { 9, -200, 200, "M2" }, { 10, -1200, 300, "oct / m3" }, { 11, -700, 500, "5th / 4th" }, { 13, -1200, 700, "oct / 5th" },
            { 14, -700, 1200, "5th / oct" }, { 15, -1200, 1200, "oct / oct" } };
        for (const auto& t : iv)
        {
            mw::Engine e; mw::Settings s = wetOnly(); s.multiply = 0; s.time = 60; s.early = (float)(t.sec * 8 + 4);
            const double f0 = 1000.0;
            const auto o = run(e, s, sine(f0, 3.0, 0.4f));
            // local frequency from upward zero-crossing intervals
            std::vector<double> lo, hi; double last = -1;
            for (size_t i = 48000; i + 1 < o.l.size(); ++i)
                if (o.l[i] <= 0.0f && o.l[i + 1] > 0.0f)
                {
                    const double x = (double)i + (double)(-o.l[i]) / (double)(o.l[i + 1] - o.l[i]);
                    if (last > 0) { const double f = FS / (x - last); (f < f0 ? lo : hi).push_back(f); }
                    last = x;
                }
            auto med = [](std::vector<double> v) { if (v.empty()) return 0.0; std::sort(v.begin(), v.end()); return v[v.size() / 2]; };
            const double cd = 1200.0 * std::log2(med(lo) / f0), cu = 1200.0 * std::log2(med(hi) / f0);
            std::printf("MEASURE interval %s: down %+.0f cents (want %+.0f), up %+.0f cents (want %+.0f)\n", t.name, cd, t.down, cu, t.up);
            CHECK(std::fabs(cd - t.down) < 40.0 && std::fabs(cu - t.up) < 40.0, "interval %s", t.name);
        }
        // tremolo mute + 4th up: half of the time silent, the rest +500 cents
        mw::Engine e; mw::Settings s = wetOnly(); s.multiply = 0; s.time = 60; s.early = 12 * 8 + 4;
        const auto o = run(e, s, sine(1000.0, 3.0, 0.4f));
        size_t quiet = 0, tot = 0; for (size_t i = 48000; i + 96 < o.l.size(); i += 96) { double r = 0; for (int k = 0; k < 96; ++k) r += (double)o.l[i + k] * o.l[i + k]; if (std::sqrt(r / 96.0) < 0.02) ++quiet; ++tot; }
        std::printf("MEASURE tremolo mute: %.0f %% of the time muted\n", 100.0 * (double)quiet / (double)tot);
        CHECK(quiet > tot / 8 && quiet < tot, "mute section does not mute");
    }
    // ---- feedback bounded, silence stays silent, long run -------------------------------------------------------------
    {
        mw::Engine e; mw::Settings s = init(); s.killDry = true; s.feedback = 127; s.multiply = 127; s.dimension = 127; s.mix = 127; s.early = 120; s.late = 124; s.phaser = 3; s.dynamics = 120; s.flMode = 120; s.flFb = true; s.fbFilter = 127;
        auto in = noise(2.0, 0.6f); in.resize((size_t)(60.0 * FS), 0.0f);
        const auto o = run(e, s, in);
        float pk = 0; for (size_t i = 0; i < o.l.size(); ++i) { pk = std::max(pk, std::max(std::fabs(o.l[i]), std::fabs(o.r[i]))); if (!std::isfinite(o.l[i])) { pk = 99; break; } }
        std::printf("MEASURE feedback at max, 60 s: peak %.3f, tail rms %.4f\n", pk, rms(o.l, o.l.size() - 48000, o.l.size()));
        CHECK(pk < 0.95f, "feedback runaway %.3f", pk);
        mw::Engine e2; const auto z = run(e2, init(), std::vector<float>((size_t)(3 * FS), 0.0f));
        CHECK(rms(z.l, 48000, z.l.size()) < 1e-9, "silent input leaves %.2e", rms(z.l, 48000, z.l.size()));
    }
    // ---- feedback filter: darker / brighter repeats -----------------------------------------------------------------------
    {
        double lvl[3];
        int i = 0;
        for (float ff : { 0.0f, 63.0f, 127.0f })
        {
            mw::Engine e; mw::Settings s = wetOnly(); s.quarterSec = 0.02; s.multiply = 0; s.feedback = 110; s.fbFilter = ff;
            auto nz = noise(1.0, 0.3f); nz.resize((size_t)(3.0 * FS), 0.0f);
            const auto o = run(e, s, nz);
            // high-frequency content of the repeats: rms of the first difference
            std::vector<float> d(o.l.size()); for (size_t k = 1; k < d.size(); ++k) d[k] = o.l[k] - o.l[k - 1];
            lvl[i++] = db(rms(d, 60000, 100000)) - db(rms(o.l, 60000, 100000));
        }
        std::printf("MEASURE feedback filter 0 / 63 / 127: HF ratio %.1f / %.1f / %.1f dB\n", lvl[0], lvl[1], lvl[2]);
        CHECK(lvl[0] < lvl[1] - 1.0 && lvl[2] > lvl[1] + 0.5, "filter direction");
    }
    // ---- flanger and phaser numbers ---------------------------------------------------------------------------------------
    {
        mw::Engine e; mw::Settings s = init(); s.dynamics = 127; e.set(s); std::vector<float> z(64, 0.0f), z2(64), z3(64); e.process(z.data(), z.data(), z2.data(), z3.data(), 64);
        std::printf("MEASURE flanger delay range at Dynamics max: %.2f .. %.2f ms\n", e.flangerMinMs(), e.flangerMaxMs());
        CHECK(std::fabs(e.flangerMinMs() - 0.25f) < 0.01f && e.flangerMaxMs() > 5.5f && e.flangerMaxMs() < 6.6f, "flanger range");
        // off at minimum: bit identical wet path to Dynamics 0
        mw::Settings s2 = init(); s2.dynamics = 1; mw::Engine a, b; const auto in = saw(220, 1.0);
        const auto oa = run(a, s2, in); s2.dynamics = 0; const auto ob = run(b, s2, in);
        bool same = true; for (size_t i = 0; i < in.size(); ++i) if (oa.l[i] != ob.l[i]) same = false;
        CHECK(same, "Dynamics at 1 must still be off");
    }
    {
        for (int mode = 1; mode <= 3; ++mode)
        {
            mw::Engine e; mw::Settings s = init(); s.phaser = mode; s.time = 80; e.set(s);
            std::vector<float> z(64, 0.0f), z2(64), z3(64); e.process(z.data(), z.data(), z2.data(), z3.data(), 64);
            const double tq = (double)e.effTime();
            double want = mode == 1 ? 0.1 : (mode == 2 ? 1.0 / (4.0 * tq) : 1.0 / tq);
            while (mode > 1 && 1.0 / want < 0.4) want *= 0.5;
            std::printf("MEASURE phaser mode %d: %.3f Hz (quarter note %.0f ms)\n", mode, (double)e.phaserRate(), tq * 1000.0);
            CHECK(std::fabs(e.phaserRate() - want) < 0.002, "phaser rate");
        }
        // L and R travel in opposite directions: their outputs are decorrelated
        mw::Engine e; mw::Settings s = wetOnly(); s.phaser = 3; s.multiply = 0; s.time = 4; s.feedback = 0; s.quarterSec = 0.4;
        const auto o = run(e, s, noise(6.0, 0.3f));
        double lr = 0, ll = 0, rr = 0; for (size_t i = 48000; i < o.l.size(); ++i) { lr += (double)o.l[i] * o.r[i]; ll += (double)o.l[i] * o.l[i]; rr += (double)o.r[i] * o.r[i]; }
        std::printf("MEASURE phaser L/R correlation: %.3f\n", lr / std::sqrt(ll * rr));
        CHECK(std::fabs(lr / std::sqrt(ll * rr)) < 0.97, "phaser L / R should differ");
    }
    // ---- Init level against bypass -------------------------------------------------------------------------------------------
    {
        mw::Engine e; const auto in = saw(196, 6.0, 0.5f);
        const auto o = run(e, init(), in);
        const double d = db(rms(o.l, 0, in.size())) - db(rms(in, 0, in.size()));
        std::printf("MEASURE Init level against bypass on a plucked saw: %+.2f dB\n", d);
        CHECK(std::fabs(d) < 2.0, "Init level %+.2f dB", d);
    }
    // ---- BENT: Bend off is bit-identical ------------------------------------------------------------------------------
    {
        mw::Settings a = init(), b = init(); a.multiply = b.multiply = 100; a.early = b.early = 60;
        b.bWander = 100; b.bRot = 100; b.bStarve = 100; b.bLeak = 100; b.bHum = 100; b.bShred = 100; b.bWord = 2; b.bend = false;
        mw::Engine e1, e2; const auto in = saw(220, 3.0);
        const auto o1 = run(e1, a, in), o2 = run(e2, b, in);
        bool same = true; for (size_t i = 0; i < in.size(); ++i) if (o1.l[i] != o2.l[i] || o1.r[i] != o2.r[i]) same = false;
        CHECK(same, "Bend off must be bit-identical to the stock engine");
        b.bend = true; mw::Engine e3; const auto o3 = run(e3, b, in);
        bool diff = false; for (size_t i = 0; i < in.size(); ++i) if (o3.l[i] != o1.l[i]) diff = true;
        CHECK(diff && finite(o3.l) && finite(o3.r), "Bend on must change the sound and stay finite");
    }
    // ---- every program ----------------------------------------------------------------------------------------------------
    {
        int idx = 0;
        for (const ProgDef& pd : programs())
        {
            float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
            for (const KV& x : pd.kv) v[x.p] = x.v;
            mw::Engine e; const mw::Settings s = toSettings(v);
            const auto in = saw(196, 8.0, 0.5f);
            const auto o = run(e, s, in);
            const double r = rms(o.l, 0, in.size());
            float pk = 0; for (float x : o.l) pk = std::max(pk, std::fabs(x));
            const double d = db(r) - db(rms(in, 0, in.size()));
            std::printf("MEASURE program %2d %-30s level %+5.1f dB  peak %.2f\n", idx, pd.name, d, pk);
            CHECK(finite(o.l) && finite(o.r), "program %s not finite / over full scale", pd.name);
            CHECK(r > 1e-3, "program %s is silent", pd.name);
            ++idx;
        }
    }
    // ---- random-parameter stress ----------------------------------------------------------------------------------------------
    for (int run_ = 0; run_ < 4; ++run_)
    {
        mw::Engine e; mw::Rng rng(1000 + (uint32_t)run_ * 77);
        const auto in = noise(25.0, 0.5f);
        bool ok = true; float pk = 0;
        std::vector<float> ol(128), orr(128);
        for (size_t p = 0; p + 128 <= in.size(); p += 128)
        {
            if ((p / 128) % 96 == 0)
            {
                float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
                for (int i : { kTime, kFeedback, kMix, kMultiply, kDimension, kDynamics, kEarly, kFbFilter, kDelayLevel, kLate, kFlMode, kFlSpeed, kLevel })
                    v[i] = rng.uni() * 127.0f;
                v[kPhaser] = (float)(int)(rng.uni() * 3.99f); v[kDotted] = rng.uni() > 0.5f; v[kHalf] = rng.uni() > 0.5f; v[kFlFb] = rng.uni() > 0.5f;
                v[kEngage] = rng.uni() > 0.2f; v[kTrails] = rng.uni() > 0.5f; v[kGlide] = rng.uni() > 0.5f; v[kKillDry] = rng.uni() > 0.8f;
                v[kBend] = run_ >= 2;
                for (int i : { kBWander, kBRot, kBStarve, kBLeak, kBHum, kBShred }) v[i] = rng.uni() * 127.0f;
                v[kBWord] = (float)(int)(rng.uni() * 2.99f);
                v[kLevel] = 64.0f;
                mw::Settings s = toSettings(v);
                if (rng.uni() > 0.5f) s.quarterSec = 0.05 + 1.1 * (double)rng.uni();
                e.set(s);
                cur_ = s;
            }
            e.set(cur_);
            e.process(&in[p], &in[p], ol.data(), orr.data(), 128);
            for (int i = 0; i < 128; ++i) { if (!std::isfinite(ol[(size_t)i]) || !std::isfinite(orr[(size_t)i])) ok = false; pk = std::max(pk, std::max(std::fabs(ol[(size_t)i]), std::fabs(orr[(size_t)i]))); }
        }
        std::printf("MEASURE stress %d (bend %s): peak %.2f\n", run_, run_ >= 2 ? "on" : "off", pk);
        CHECK(ok && pk < 4.0f, "stress run %d unstable (peak %.2f)", run_, pk);
    }
    // ---- CPU ------------------------------------------------------------------------------------------------------------------
    {
        mw::Engine e; mw::Settings s = init(); s.multiply = 127; s.early = 90; s.late = 116; s.dimension = 80; s.dynamics = 90; s.flMode = 120; s.phaser = 3; s.feedback = 90; s.flFb = true;
        const auto in = noise(10.0, 0.3f);
        const auto t0 = std::chrono::steady_clock::now();
        const auto o = run(e, s, in, 128);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("MEASURE CPU, everything on (six taps, pitch pairs, flanger LFO, phaser): %.2f %% of one PC core\n", 100.0 * sec / 10.0);
        CHECK(finite(o.l, 4.0f), "cpu run");
    }
    {
        mw::Engine e; const auto in = noise(10.0, 0.3f);
        const auto t0 = std::chrono::steady_clock::now();
        const auto o = run(e, init(), in, 128);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("MEASURE CPU, Init: %.2f %% of one PC core\n", 100.0 * sec / 10.0);
        CHECK(finite(o.l), "cpu run init");
    }
    std::printf(fails ? "\n%d FAILED\n" : "\nall tests passed\n", fails);
    return fails ? 1 : 0;
}
