# 0003. Other keys keep the singer's own voice, pitch-shifted

Date: 2026-12-07 · Status: accepted · Decided by: V

## Context
- 1.7 tried a natural guide voice (YIN pitch + OpenVPI vocoder); it sounded robotic with octave jumps and was hidden, then removed in 1.8.0.
- The 1.8 plan tested a voice-conversion guide voice (Seed-VC singing model). Measured speed: about 500 s of a 4-core CPU per 15 s of singing, so it needed the graphics card or a lighter model.

## Options
1. Voice-conversion guide voice.
2. The singer's own voice, pitch-shifted with ffmpeg rubberband (formants kept), as before.

## Decision
Option 2. The guide voice is dropped.

## Consequences
- Key changes stay instant and need no graphics card.
- The guide-voice plan is closed; only its "guide-voice-demo" release with the listening samples is left.
