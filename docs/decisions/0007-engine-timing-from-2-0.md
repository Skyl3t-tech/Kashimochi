# 0007. Kashimochi leaves MMS when it moves onto the engine (2.0), not in 1.x

Date: 2026-12-10 · Status: accepted · Decided by: Claude, on V's "your call when" (2026-12-10) · Builds on 0004

## Context
0004 keeps Meta's MMS timing model (CC BY-NC) while Kashimochi is free. The Tobiume engine now has timing models trained on data that's clean for commercial use, built into the engine: English and Korean since engine 0.21.0, Japanese since 0.22.0 (Chinese: none clean yet, not a priority).
- On a synthetic test set they matched MMS (project doc apps/kashimochi-aligner-eval.md).
- On V's own songs (apps/kashimochi-aligner-realsongs.md): English at least as good as MMS, Korean as close but keeps fewer lines, Japanese about 65–125 ms later than MMS.
- V listened to the 8 lines where MMS and the engine disagree most: the engine was right 6 times, MMS 2 (en 2–1, ko 2–1, ja 2–0).

## Options
1. Switch Kashimochi 1.x now: copy the engine's models and timing code into 1.x, with their own downloads.
2. Switch when Kashimochi moves onto the engine (2.0, the study app): it gets the engine's models with everything else.

## Decision
Option 2. Kashimochi 1.x keeps MMS (0004 still holds for 1.x). Kashimochi 2.0 uses the engine's timing models for every language that has a clean one; Chinese keeps MMS until there's one.

## Consequences
- No second copy of the models and timing code for a version that's being replaced; 1.x users keep the timing they have.
- The Japanese gap (65–125 ms later than MMS) is checked again on the engine before 2.0 ships (the engine's −43 ms shift was set on the synthetic set).
- Before anything is sold, the training-data questions in foundations/business-setup.md §9 (Lawyer 8) still need answers, and Chinese needs a clean model or stays out of the paid apps.
