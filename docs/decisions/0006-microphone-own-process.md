# 0006. The microphone runs in its own process

Date: 2026-12-07 · Status: accepted (target to confirm on V's PC) · Decided by: V (phase F of the App Framework)

## Context
The app's own microphone (hearing yourself, takes, the pitch lane) used a sound card callback inside the main
process. Python runs one thread at a time there, so the web server, the jobs and the translation threads could
make the callback late: crackles, and more delay when hearing yourself. Singing on a phone (2.0, 3.0) needs the
same discipline.

## Options
1. Keep the callback in the main process and make it lighter.
2. A separate process for the callback only, sharing the voice through shared memory.
3. A native audio callback (C/Rust extension).

## Decision
Option 2 (`app/audio_worker.py`), started by `audio_engine.Engine`: nothing else runs in it, it asks the system for a
higher priority (Windows: high priority class and the "Pro Audio" thread class), its buffers are made before the
stream starts, and it writes the voice into two rings in shared memory. The main process reads them for the meter, the
pitch and the takes. Option 3 stays possible later if this isn't enough on a phone.

Target: hearing yourself under 25 ms (sound card in + out, `audio_engine.TARGET_MS`). The log has the reported delays,
the callback's slowest time and lost blocks; "Measure the delay" in the microphone menu measures the real round trip
(a click out, heard back by the microphone).

## Consequences
- One more process while the app's microphone is on (it stays idle until the app quits).
- Takes are read from the ring every 20 ms instead of a queue; the ring holds 8 s.
- Done when V's PC shows the target met (log line `audio: ... = N ms (target 25 ms)` and a measured round trip).
