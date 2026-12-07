# 0004. The MMS lyric timing model stays while the app is free

Date: 2026-12-07 · Status: accepted · Decided by: V

## Context
Precise lyric timing uses Meta's MMS forced-alignment model, licensed CC BY-NC (non-commercial). Kashimochi may have paid parts later (2.x).

## Options
1. Keep MMS while the app is free.
2. Replace it now with Whisper's own word timing (MIT, already in the app, rougher).
3. Train an aligner on free data (needs a rented graphics card).

## Decision
Option 1. Replacing it (option 2 or 3) is part of the road to any paid version.

## Consequences
- Nothing can be charged while MMS is in the app.
- THIRD_PARTY_NOTICES lists the licence.
