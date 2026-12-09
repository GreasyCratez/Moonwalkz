// moonwalkz_params.h - Moonwalkz parameter list and its map onto the Polymoon's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN (saved projects, the skin, the Knob FX mapping and Q-Links depend on it). Only append.
// Every knob holds the pedal's own CC value 0..127 (manual v4, section 9), so a plugin value is the value the real
// pedal wants. kCC is that map (printed in docs/CC-MAP.md).
#pragma once

namespace mwp {

enum P
{
    kLevel,                                             // ours: master level (parameter 0 is nudged by the host on load)
    // --- the face, strip by strip, top to bottom --------------------------------------------------------------------
    kTime, kFeedback, kMix,                             // top row
    kMultiply, kDimension, kDynamics,                   // second row
    kTap, kEngage,                                      // the two footswitches
    // --- the ALT layer (under the knobs: Early Mod, Feedback Filter, Delay Level / Late Mod, Flanger Mode, Flanger Speed)
    kEarly, kFbFilter, kDelayLevel, kLate, kFlMode, kFlSpeed,
    kDotted, kHalf, kFlFb,                              // alt of Tap (dotted 8th), hold Tap (half speed), alt of Bypass
    kPhaser,                                            // the phaser button: Off / Slow / Sync whole / Sync quarter
    // --- globals (the pedal's global settings) and ours ---------------------------------------------------------------
    kKillDry, kTrails, kGlide, kSync,
    // --- BENT page (appended): circuit bends on the converter / DRAM board, all inert while Bend is down --------------
    kBWander, kBRot, kBStarve, kBLeak, kBHum, kBShred, kBWord, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    -1,
    16, 17, 18,
    19, 20, 21,
    28, 14,
    22, 23, 24, 25, 26, 27,
    9, 31, 30,
    29,
    -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace mwp
