// moonwalkz_map.h - parameter defaults, plain values -> engine Settings and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.
#pragma once

#include "moonwalkz_engine.h"
#include "moonwalkz_params.h"

#include <cmath>
#include <initializer_list>

namespace mwp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1). Init = the manual's preset 1, toe up.
constexpr float kDef[kNumParams] = {
    58,                              // Level
    80, 101, 93,                     // Time (760 ms), Feedback (80 %), Mix (dry 100 / delay 90)
    0, 0, 0,                         // Multiply (1 tap), Dimension (none), Dynamics (flanger off)
    0, 1,                            // Tap, Engage
    5, 63, 0, 4, 0, 62,              // Early 5, Feedback Filter flat, Delay Level auto, Late 4, Flanger Mode env down, Speed 62
    0, 0, 0,                         // Dotted, Half, Flanger Feedback
    0,                               // Phaser off
    0, 1, 1, 0,                      // Kill Dry off, Trails on, Glide on, Sync MPC off
    0, 0, 0, 0, 0, 0, 0, 0,          // BENT
};

inline mw::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    mw::Settings s;
    s.level = v[kLevel]; s.time = v[kTime]; s.feedback = v[kFeedback]; s.mix = v[kMix]; s.multiply = v[kMultiply];
    s.dimension = v[kDimension]; s.dynamics = v[kDynamics]; s.early = v[kEarly]; s.fbFilter = v[kFbFilter];
    s.delayLevel = v[kDelayLevel]; s.late = v[kLate]; s.flMode = v[kFlMode]; s.flSpeed = v[kFlSpeed];
    s.engage = v[kEngage] >= 0.5f; s.dotted = v[kDotted] >= 0.5f; s.half = v[kHalf] >= 0.5f; s.flFb = v[kFlFb] >= 0.5f;
    s.killDry = v[kKillDry] >= 0.5f; s.trails = v[kTrails] >= 0.5f; s.glide = v[kGlide] >= 0.5f;
    s.phaser = std::min(3, std::max(0, i(kPhaser)));
    s.quarterSec = (double)mw::timeMs(v[kTime]) * 0.001;
    s.bend = v[kBend] >= 0.5f;
    s.bWander = v[kBWander]; s.bRot = v[kBRot]; s.bStarve = v[kBStarve]; s.bLeak = v[kBLeak]; s.bHum = v[kBHum]; s.bShred = v[kBShred];
    s.bWord = std::min(2, std::max(0, i(kBWord)));
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Sections (CC): 0 off, 8 slow, 16 medium, 24 wide, 32 fast, 40 extreme, 48 / 56 / 64 FM 24 / 48 / 96 Hz, 72 M2, 80 oct/m3,
// 88 5th/4th, 96 mute+4th, 104 oct/5th, 112 5th/oct, 120 oct/oct (the middle of each range is +4).
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Six Taps", { { kTime, 82 }, { kMultiply, 127 }, { kFeedback, 70 }, { kDimension, 40 }, { kEarly, 12 }, { kLate, 20 }, { kMix, 100 }, { kLevel, 60 } } },
        { "Slow Orbit", { { kTime, 100 }, { kMultiply, 70 }, { kDimension, 70 }, { kFeedback, 88 }, { kEarly, 28 }, { kLate, 20 }, { kPhaser, 1 }, { kMix, 100 }, { kLevel, 62 } } },
        { "Moon Dust", { { kTime, 44 }, { kMultiply, 100 }, { kDimension, 105 }, { kFeedback, 92 }, { kEarly, 20 }, { kLate, 12 }, { kFbFilter, 40 }, { kMix, 108 }, { kLevel, 62 } } },
        { "FM Shimmer", { { kTime, 30 }, { kMultiply, 80 }, { kFeedback, 80 }, { kEarly, 52 }, { kLate, 60 }, { kDimension, 50 }, { kMix, 103 }, { kLevel, 60 } } },
        { "Fifths Up", { { kTime, 76 }, { kMultiply, 20 }, { kFeedback, 82 }, { kEarly, 92 }, { kLate, 116 }, { kFbFilter, 50 }, { kMix, 100 }, { kLevel, 56 } } },
        { "Octave Fall", { { kTime, 64 }, { kMultiply, 50 }, { kFeedback, 84 }, { kEarly, 124 }, { kLate, 84 }, { kDimension, 30 }, { kMix, 104 }, { kLevel, 58 } } },
        { "Tremolo Tail", { { kTime, 56 }, { kMultiply, 40 }, { kFeedback, 78 }, { kEarly, 100 }, { kLate, 100 }, { kMix, 100 }, { kLevel, 58 } } },
        { "Barberpole Wash", { { kTime, 90 }, { kMultiply, 120 }, { kFeedback, 90 }, { kDimension, 95 }, { kPhaser, 3 }, { kEarly, 20 }, { kLate, 28 }, { kMix, 108 }, { kLevel, 64 } } },
        { "Flanger Swell", { { kTime, 60 }, { kMultiply, 10 }, { kFeedback, 60 }, { kDynamics, 70 }, { kFlMode, 70 }, { kFlSpeed, 40 }, { kFlFb, 1 }, { kMix, 100 }, { kLevel, 56 } } },
        { "Moon Lfo", { { kTime, 70 }, { kMultiply, 60 }, { kFeedback, 70 }, { kDynamics, 90 }, { kFlMode, 120 }, { kFlSpeed, 50 }, { kEarly, 16 }, { kMix, 100 }, { kLevel, 54 } } },
        { "Dotted Bounce", { { kTime, 84 }, { kMultiply, 92 }, { kDotted, 1 }, { kFeedback, 76 }, { kEarly, 10 }, { kLate, 10 }, { kMix, 104 }, { kLevel, 50 } } },
        { "Half Speed Haze", { { kTime, 60 }, { kHalf, 1 }, { kMultiply, 30 }, { kFeedback, 90 }, { kDimension, 80 }, { kFbFilter, 30 }, { kEarly, 20 }, { kMix, 108 }, { kLevel, 64 } } },
        { "Smear", { { kTime, 50 }, { kMultiply, 127 }, { kDimension, 127 }, { kFeedback, 60 }, { kMix, 110 }, { kLevel, 62 } } },
        { "Bent: Finger On The Crystal", { { kTime, 70 }, { kMultiply, 80 }, { kBend, 1 }, { kBWander, 100 }, { kEarly, 20 }, { kLevel, 52 } } },
        { "Bent: Bit Rot", { { kTime, 76 }, { kMultiply, 60 }, { kFeedback, 90 }, { kBend, 1 }, { kBRot, 90 }, { kBWord, 2 }, { kLevel, 58 } } },
        { "Bent: Starved Loop", { { kTime, 60 }, { kMultiply, 20 }, { kFeedback, 100 }, { kBend, 1 }, { kBStarve, 100 }, { kBHum, 50 }, { kLevel, 62 } } },
        { "Bent: Jammed Lfo", { { kTime, 90 }, { kMultiply, 100 }, { kBend, 1 }, { kBShred, 100 }, { kEarly, 28 }, { kLate, 28 }, { kLevel, 58 } } },
    };
    return p;
}

}  // namespace mwp
