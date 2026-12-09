# Moonwalkz design notes

Sources: the manual and photos in briefs/Moonwalkz-ref (photo_front.jpg used for the face).

Our reading of the manual: 6 series taps (Multiply 1..6), Dimension as a comb-style tap blend, Dynamics = envelope flanger mode, 16 modulation sections (pitch pairs, FM, tremolo mute), barberpole phaser at 0.1 Hz slow or a quarter-note-of-delay-time sync.

Photo vs ours (before drawing): real face has a brushed light-grey slab seen in perspective, tall chrome toggle-style footswitches, a crescent-moon wordmark and maker logo. Ours is a flat front view, hex round-collar footswitches, a stacked MOON / WALKZ wordmark (so no Q-Link frame crosses it), three stippled records in orbit, and our crate mark. Not matched: perspective, real footswitch caps, the half-moon glyphs, light bloom on the lamps.

Q-Link design (0.2.0, 2026-12-09: the ALT layer on the front, on the right, darker, laid out like the Chase Bliss-style pedals): PEDAL and ALT are the same screen, the face on the left and the ALT layer on a graphite panel on the right, each alt knob where its twin stands; the PEDAL key maps the face's columns A, B, C, the ALT key the panel's three (Vinylz's PEDAL / HIDDEN pattern). Our own controls moved to a GLOBAL tab (violet box, two columns: Level, Kill Dry, Trails / Sync MPC, Glide) because the BENT board has no room for five more controls; the user allowed "on bent page behind or whatever". The phaser button is one 4-row choice because two bools would not fit the slots. 0.1.0 had ALT as a second copy of the face with alt legends and OURS on a violet side box.

Measured: tap-time error <= 0.02 ms, delay level span 12.00 dB, feedback bounded over 60 s, phaser 0.100 / 0.331 / 1.323 Hz.
