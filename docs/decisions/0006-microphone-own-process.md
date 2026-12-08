# 0006. The microphone runs in its own process

Date: 2026-12-07 · Status: accepted (ASIO 27 ms on V's PC, see the end) · Decided by: V (phase F of the App Framework)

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

## Measured on V's PC (2026-12-07)
- Scarlett 2i2 4th Gen, ASIO: hearing yourself 27.2 ms (sound card reports 12.5 + 14.5 ms); callback at most 0.35 ms, no lost blocks.
- Scarlett through Windows (WASAPI shared): 84.9 ms. Razer Seiren Mini (USB, shared): about 180 ms.
- Takes sit on the music with the window-click measure (160 ms Scarlett ASIO, 195 ms Razer, plus Studio's 50 ms lead).
- Still open: hearing yourself through a USB microphone (exclusive mode not confirmed yet; next idea: microphone and speakers in separate streams, each at its own rate), and the 25 ms target on ASIO (a smaller ASIO buffer in Focusrite Control 2).

## Separate streams on Windows (2026-12-08)
- Through WASAPI, the microphone and the speakers now run in two streams, each at its own rate; the input's callback
  passes the voice to the output's through a small ring (one block of each plus 48 samples), resampled with a rate
  nudged by at most 0.5% to follow the two clocks' drift. The microphone can be exclusive at its own rate.
- Simulated with 48/44.1 kHz and ±0.3% drift: a continuous sound, one empty block at start. To measure on V's PC
  (Razer Seiren Mini, Scarlett through Windows). Off switch: microphone menu › Microphone and speakers apart.

## Measured on V's PC (2026-12-08), Razer Seiren Mini as the microphone (alone, two streams)
Hearing yourself (round trip) by output, and the take offset measured with the window's beeps:
- Focusrite USB ASIO: 45 ms (12 ms of it between the two streams), takes 221 ms
- ASUS VG289 (NVIDIA HDMI/DP): 75 ms, takes 123 ms · Pebble V3: 81 ms, takes 127 ms
- Odyssey G85SD (NVIDIA): 125 ms, takes 175 ms · Focusrite through Windows: 173 ms, takes 214 ms
- One stream vs two vs microphone alone made no reliable difference (run-to-run spread 20-50 ms): the output decides.
- Scarlett input + output on ASIO: 27 ms, takes 200 ms, no lost blocks.
The window's sound (music, Studio, beeps) follows the chosen output (an ASIO choice: the same box's Windows output).
