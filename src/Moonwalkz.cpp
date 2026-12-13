// Moonwalkz.cpp - Moonwalkz: a six-tap series delay network with dual dynamic flangers and a dual barberpole phaser,
// an insert effect for standalone MPCs, modelled on the Meris Polymoon. Every knob holds the pedal's own MIDI CC value.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/moonwalkz_engine.h, the parameter list and CC map in src/moonwalkz_params.h, the defaults /
// settings map / factory programs in src/moonwalkz_map.h (all shared with the tests). This file resolves the tempo
// (the MPC's while it plays and Sync MPC is on, else the tapped one, else the Time knob), feeds the engine and
// formats the values.
//
// Threads: built the MoodRing 0.1.3 way. Moonwalkz never calls the host, never writes its own parameters and starts
// no threads. prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise
// a flag and the engine is reset at the start of the next block, on the audio thread. TAP acts on any change of its
// parameter (each touch flips it), so nothing has to reset it.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output, so there is no MIDI code. The parameter values are
// the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "moonwalkz_engine.h"
#include "moonwalkz_map.h"
#include "moonwalkz_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace mwp;

class Moonwalkz : public mpc::Plugin
{
public:
    Moonwalkz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // pedal face
        knob("time", "Time", kTime);
        knob("feedback", "Feedback", kFeedback);
        knob("mix", "Mix", kMix);
        knob("multiply", "Multiply", kMultiply);
        knob("dimension", "Dimension", kDimension);
        knob("dynamics", "Dynamics", kDynamics);
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }
        sw("engage", "Engage", kEngage);
        // the ALT layer
        knob("early", "Early Mod", kEarly);
        knob("fbfilter", "Fb Filter", kFbFilter);
        knob("delaylevel", "Delay Level", kDelayLevel);
        knob("late", "Late Mod", kLate);
        knob("flmode", "Flanger Mode", kFlMode);
        knob("flspeed", "Flanger Speed", kFlSpeed);
        sw("dotted", "Dotted 8th", kDotted);
        sw("half", "Half Speed", kHalf);
        sw("flfb", "Flanger Fb", kFlFb);
        addParam(choiceParam("phaser", "Phaser", { "Off", "Slow", "Sync 1/1", "Sync 1/4" }, (int)kDef[kPhaser]));
        // globals, ours
        sw("killdry", "Kill Dry", kKillDry);
        sw("trails", "Trails", kTrails);
        sw("glide", "Glide", kGlide);
        sw("sync", "Sync MPC", kSync);
        // BENT page: circuit bends on the converter / DRAM board. Plugin-only (no pedal CC); inert while Bend is down.
        knob("b_wander", "Wander", kBWander);       // finger on the clock crystal: the delay time wanders
        knob("b_rot", "Bit Rot", kBRot);            // stray bits on a RAM data line: stored samples flip sign
        knob("b_starve", "Starve", kBStarve);       // starved supply: the loop loses bits
        knob("b_leak", "Leak", kBLeak);             // output bodged back to the input
        knob("b_hum", "Hum", kBHum);                // body contact: mains hum
        knob("b_shred", "Shred", kBShred);          // the LFO pot jammed: every stage wobbles fast
        addParam(choiceParam("b_word", "Word", { "Float", "12 bit", "8 bit" }, 0));   // word size of the delay RAM
        addParam(boolParam("b_bend", "Bend", false));                                  // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Moonwalkz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();

        const int n = ctx.numFrames;
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        mw::Settings s = toSettings(v);

        // TAP: each touch flips the parameter; two taps within 1.2 s set the quarter note
        tapAge_ += (double)n / fs_;
        const float t = getNormalised(kTap);
        if (t != lastTap_)
        {
            lastTap_ = t;
            if (tapAge_ > 0.05 && tapAge_ <= 1.2) tapSec_ = tapAge_;
            tapAge_ = 0.0;
        }
        const float timeV = v[kTime];
        if (timeV != lastTime_) { lastTime_ = timeV; tapSec_ = 0.0; }   // moving the Time knob wins over an old tap

        double q = s.quarterSec;
        if (tapSec_ > 0.0) q = tapSec_;
        if (v[kSync] >= 0.5f && ctx.transport.playing && ctx.transport.tempoValid)
        {
            q = 60.0 / std::clamp(ctx.transport.bpm, 20.0, 400.0);
            while (q > 1.2) q *= 0.5;
            while (q < 0.15) q *= 2.0;
        }
        s.quarterSec = q;
        lastQ_.store((float)q, std::memory_order_relaxed);

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        switch (index)
        {
            case kLevel:
            {
                const float g = mw::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kTime:
                std::snprintf(buf, sizeof buf, "%.0f ms", (double)mw::timeMs(v)); out = buf; return true;
            case kFeedback: case kDimension:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; return true;
            case kMix:
                std::snprintf(buf, sizeof buf, "wet %d %%", (int)std::lround(mw::wetOfMix(v) * 100.0f)); out = buf; return true;
            case kMultiply:
                std::snprintf(buf, sizeof buf, "%d tap%s", mw::multiplyOf(v), mw::multiplyOf(v) == 1 ? "" : "s"); out = buf; return true;
            case kDynamics:
                if (!mw::dynamicsOn(v)) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; return true;
            case kEarly: case kLate:
            {
                static const char* names[16] = { "Off", "Slow", "Medium", "Wide", "Fast", "Extreme", "FM 24 Hz", "FM 48 Hz", "FM 96 Hz", "-M2 +M2",
                                                 "-8ve +m3", "-5th +4th", "Mute +4th", "-8ve +5th", "-5th +8ve", "-8ve +8ve" };
                out = names[mw::sectionOf(v)]; return true;
            }
            case kFbFilter:
            {
                const float t = mw::tiltOf(v);
                if (std::fabs(t) < 0.02f) { out = "Flat"; return true; }
                std::snprintf(buf, sizeof buf, "%s %d %%", t < 0 ? "Dark" : "Bright", (int)std::lround(std::fabs(t) * 100.0f)); out = buf; return true;
            }
            case kDelayLevel:
            {
                if (mw::delayLevelAuto(v)) { out = "Auto"; return true; }
                std::snprintf(buf, sizeof buf, "%.1f dB", 20.0 * std::log10((double)mw::delayLevelGain(v))); out = buf; return true;
            }
            case kFlMode:
            {
                static const char* m[3] = { "Env Down", "Env Up", "LFO" };
                out = m[mw::flangerMode(v)]; return true;
            }
            case kFlSpeed:
            {
                if (mw::flangerMode(get(kFlMode)) == 2) std::snprintf(buf, sizeof buf, "%.2f Hz", (double)mw::flangerHz(v));
                else std::snprintf(buf, sizeof buf, "%.0f ms", (double)mw::flangerAttackMs(v));
                out = buf; return true;
            }
            case kBWander: case kBRot: case kBStarve: case kBLeak: case kBHum: case kBShred:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; return true;
            case kTap: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Moonwalkz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('M', 'n', 'w', 'z');   // == "uid" in plugin.json
        i.version = 2020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void audioReset()
    {
        engine_.reset();
        tapSec_ = 0.0; tapAge_ = 1e9;
        lastTap_ = getNormalised(kTap);
        lastTime_ = -1.0f;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    mw::Engine engine_;
    double fs_ = 48000.0;
    double tapSec_ = 0.0, tapAge_ = 1e9;
    float lastTap_ = 0.0f, lastTime_ = -1.0f;
    std::atomic<float> lastQ_{ 0.76f };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Moonwalkz)
