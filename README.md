# Moonwalkz

![Moonwalkz](docs/screenshots/moonwalkz.png)

A six-tap series delay with a dynamic flanger and a dual barberpole phaser, for Akai MPC standalone, by GreasyCratez.
An effect: it also runs on the MPC Sample as Knob FX. Original code, a recreation in spirit of a well-known multi-tap pedal; no maker name or logo is used.

## Controls

PEDAL and ALT are one screen: the pedal on the left, its ALT layer (hold ALT on the real pedal) laid open on a darker panel on the right, each alt knob where its twin stands on the face.
Pedal: Time (tap or knob), Feedback, Mix, Multiply (1..6 taps), Dimension, Dynamics, Tap, Engage (bypass), Half Speed, Phaser (Sync phase / Slow / Sync + slow / Off).
ALT panel: Early Mod, Fb Filter, Delay Level, Late Mod, Flanger Mode, Flanger Speed, Dotted 8th, Flanger Fb.
GLOBAL tab: Level, Kill Dry, Trails (repeats ring out in bypass), Sync MPC (follow MPC tempo), Glide, and the table of the 16 modulation sections.
BENT tab: Wander, Bit Rot, Starve, Leak, Hum, Shred, Word, Bend (BENT GC-54).

Q-Link columns: the PEDAL key gives (Time, Multiply, Half Speed, Tap), (Feedback, Dimension), (Mix, Dynamics, Phaser, Engage); the ALT key gives (Early Mod, Late Mod, Dotted 8th), (Fb Filter, Flanger Mode), (Delay Level, Flanger Speed, Flanger Fb); GLOBAL gives (Level, Kill Dry, Trails), (Sync MPC, Glide).

## Knob FX (MPC Sample)

Knobs: Time, Feedback, Mix. Shift knobs: Multiply, Dimens, Dynamics. Level and BENT are not mappable. Init (program 0) is the pedal's first preset, toe up: Time 760 ms, Feedback 80 %, Mix 90 %, Multiply 1 tap, Dimension 0, Dynamics off, so it plays with only the six knobs; the other parameters keep their defaults (Trails and Glide on, Engage on).

## Programs

18: Init, Six Taps, Slow Orbit, Moon Dust, FM Shimmer, Fifths Up, Octave Fall, Tremolo Tail, Barberpole Wash, Flanger Swell, Moon Lfo, Dotted Bounce, Half Speed Haze, Smear, and four Bent programs.

## CPU and memory

Measured offline on a PC: everything on (six taps, pitch pairs, flanger, phaser) 0.55-0.58 % of one core; Init about 0.21 %; host_sim average 0.37 % of a 128-frame block. About 6.5 MB of memory per instance. The MPC's ARM core will be several times slower: not measured there.

## Not implemented

Expression morphing, factory presets beyond the 18 programs, MIDI. Pitch intervals and the 16 modulation sections follow the manual's tables by our reading; nothing was compared against a real pedal.

## Status

0.3.2 (2026-12-28): switching presets quickly is much lighter on the MPC. Sound, parameters and presets unchanged. Tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-28.

0.3.1 (2026-12-16): bypass is transparent: with Engage off the dry no longer goes through Level (-1.4 dB at defaults); the trails keep Level. Tested on the MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-17.

0.3.0 (2026-12-14): skin only, same sound, parameters and Q-Link order as 0.2.2. The pedal, its ALT panel and the GLOBAL box are now a 3D scene (the house route of Howlz / Junkz): real knurled knobs, chrome footswitches and joiner plates on a warm wooden table, with the Greasy.wtf mark on the face. Built and tested offline, not yet seen on an MPC.

0.2.2 (2026-12-12): preset-pick fix only (the knobs follow a preset picked in the PRESET menu); built and tested offline, not yet tried on an MPC.

0.2.1 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.2.0 (2026-12-09): skin only, same sound and parameters as 0.1.0. The ALT layer moved onto the front beside the pedal; Level, Sync MPC, Kill Dry, Trails and Glide moved to a GLOBAL tab. Built and tested offline (host_sim 20/20, desktop build); 0.2.0 installed on the Key 61 2026-12-09 (MPC app not restarted then).

## Requirements

MPC OS 3.10.1 or later, with External plugins enabled (Preferences > Enhancements (Beta) > Enable
Enhancements and External Plugin Support). It also runs on the MPC Sample as Knob FX (firmware 1.4.0 or
later; MIDI Config > Dev Enhancements (Beta) > Custom Plug-In Support; install through the microSD card in
SD Card Access mode).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Jura, Barlow Semi Condensed and Sedgwick Ave (OFL)
are used for the skin art (licences in tools/fonts).

## Changes

* **0.3.2** (2026-12-28): switching presets quickly is much lighter on the MPC. A pick no longer clears the long sound memories in one go, and only the knobs that changed are sent to the screen, once you stop on a preset. The sound, the parameters and the presets are the same. Tested on the MPC Key 61 (MPC OS 3.11.0.12).
* **0.3.1** (2026-12-16): bypass is transparent: with Engage off the dry signal no longer goes through Level; the trails keep Level.
* **0.3.0** (2026-12-14): a new 3D skin for the PEDAL, ALT and GLOBAL tabs (rendered pedal and ALT panel on a wooden table, Greasy.wtf mark). Sound, parameters and Q-Links unchanged.
* **0.2.2** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.2.1** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.2.0** (2026-12-09): First release: pedal face with its ALT layer beside it, GLOBAL page, MPC tempo sync, BENT page, 18 programs.
