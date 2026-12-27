# Architecture

How Kashimochi is put together today, and where it's heading. It follows the App Framework that all of V's apps share. Phases A (this document and the guard rails) and B (design tokens, gallery, design notes in docs/DESIGN.md) and C (split by feature) are done. The later phases are listed at the end.

## Overview

```
Window (pywebview: WebView2 on Windows, WebKit on a Mac)          app/lyricards.pyw
  (on Android: a WebView in the shell in android/, started by app/main_android.py)
  │  shows app/web/ (plain HTML, CSS, JS, no build step)
  │  POST /api/<method>  ·  GET /events (server-sent events)  ·  GET /media/…
  ▼
Local server (ThreadingHTTPServer on 127.0.0.1)                     app/httpd.py (+ app/server.py: Api, start-up)
  │  only the calls the feature manifests list, per caller (window, phone, guest): app/infra/routes.py, docs/security.md
  └─ Api: the feature mixins; 250 listed calls today
       ├─ Store (SQLite, data/library.db) and Settings (data/settings.json)    app/store.py
       ├─ Events: one queue per open window, sent over /events
       ├─ the job runner (below), and ad-hoc threads
       ├─ child processes: separate.py (voice/music), transcribe.py (Whisper), align_run.py, keyshift.py, ffmpeg, llama-server (built-in translator), the built-in Ollama
       └─ in-process modules: lang/*, lyrics, analysis, pitch, aligner (ONNX), ocr (ONNX), audio_engine (microphone)
```

The data folder (`paths.DATA`) holds `library.db`, `settings.json`, `log.txt`, audio, vocals, karaoke files, takes, covers, fonts, dictionaries and models. On Windows it's `%LOCALAPPDATA%\Kashimochi\data\`, on a Mac `~/Library/Application Support/Kashimochi/data/` (1.10's library, in `…/Lyricards/`, is only read).

## Code map

| Area | Where today | Notes |
|---|---|---|
| Start-up, window, crash/safe mode | `app/lyricards.pyw` | redirects output to `log.txt`; start-up failures are shown in an alert |
| Platform layer | `app/plat/` | `base.py` interfaces (Paths, Tools, Procs/Handle, ML: Transcriber, OnnxSession; Mic, Facts, Hooks), `desktop.py` + `desktop_ml.py` (Windows/Mac), `android.py` + `android_ml.py` + `inproc.py` (the phone app), `fake.py` (tests); picked once at import (`KM_PLATFORM` for tests), used as `from plat import P`. Called `plat` because `app/platform/` would hide Python's own `platform` |
| Paths, tools, environment | `app/paths.py` | the names the code has always used, read from `P.paths` / `P.tools` |
| Job runner | `app/infra/jobs.py` (+ `jobrows.py`, `jobsignals.py`, `budget.py`, `workers.py`, `proc.py`) | every song step that downloads or listens runs here (below) |
| Version, GitHub repo | `app/version.py` | read by the Mac build too |
| Events, user errors, routes, uploads, downloads, log | `app/infra/` | no knowledge of features: `routes.py` (who may call what), `uploads.py` (files sent in pieces), `net.py` (checked downloads), `log.py` (one log format) |
| The app's name and ids | `app/appname.py` | the one place (rebuild §8) |
| Features moved out of the server | `app/features/<name>/` | `__init__.py` = manifest (`FEATURE`), `api.py` = API methods mixed into `server.Api`; so far: settings, backup, storage, support, library, decks, anki, review, study, karaoke, sing, studio, lyrics, video, translation, models, dictionaries, processing (with `processing/align.py`) |
| Shared logic for several features | `app/core/` | `timing.py`: line, word and character timings; `cards.py`: card helpers; `fmt.py`: times for people; `midi.py`: the melody as MIDI; `tune.py`: pitch correction of a take (TD-PSOLA) |
| Server: start-up, window helpers | `app/server.py` | `Api` = the feature mixins + shared state |
| HTTP: the window's and the phones' servers, events stream, media | `app/httpd.py` | token on every route; phones and party guests by allow-list |
| Library data, settings | `app/store.py` | `Settings.DEFAULTS` is the one place for defaults |
| Languages | `app/lang/{ko,ja,zh,en}.py`, `base.py`, `kana.py`, `pinyin.py` | one module per language |
| Lyrics search, sites | `app/lyrics.py` | |
| Song analysis, review | `app/analysis.py`, `app/scoring.py` | |
| Spaced repetition | `app/srs.py` | |
| Anki files and AnkiConnect | `app/ankifiles.py` | named so it doesn't shadow the `anki` package |
| Translation services, local AI | `app/translators.py`, `app/deepl.py`, `app/ollama_engine.py` | |
| Learn-from language | `app/bases.py` | |
| Media helpers, video | `app/media.py`, `app/video.py` | |
| Voice separation | `app/separate.py` | own process (`P.procs.start_worker("separate")`), model through `P.ml.onnx` |
| Transcription | `app/transcribe.py` | own process (`start_worker("transcribe")`), faster-whisper through `P.ml.transcriber` |
| Lyric timing | `app/aligner.py` | in-process thread; model through `P.ml.onnx` |
| Pitch, melody | `app/pitch.py` | |
| OCR of burnt-in lyrics | `app/ocr.py` | |
| Microphone | `app/audio_engine.py` | PortAudio via sounddevice, ~5 ms blocks |
| Interface | `app/web/app.js` (core: state, API calls, helpers, theme, navigation, events), `pages/` (one or more files per page: song, sing, studio, video…), `parts/` (pieces used by several pages), `start.js` (loaded last); styles in `app.css`, `css/pages.css`, `css/touches.css`; design tokens in `app/web/tokens/` (docs/DESIGN.md) | pages via `go(page, params)`; `index.html` loads the scripts in order, one global scope |
| Interface text | `app/web/i18n/<lang>.json`, `i18n.js` | key = the English text |
| Build, dictionaries, models | `build/`, `.github/workflows/` | see README |

## API groups

The `Api` methods fall into these groups. They're the planned feature modules for phase C.

| Feature | Methods (examples) |
|---|---|
| app | boot, settings_update, storage, cleanup, export_backup, restore_backup, quit_now, shutdown, problem_report, notices, open_logs |
| library | songs, add_song, add_batch, check_links, set_tags, tags, rename_tag, delete_song, reset_song, song, update_song, playlists… |
| processing | retry_song, retranscribe, reanalyze_song, reanalyze, analyze, cancel, the steps registered with the job runner |
| lyrics | lrclib, search_lrclib, page_lyrics, lyric_sites, site_lyrics, use_lyrics, edit_line, export_srt, set_line_times, set_word_times |
| study | pick_words, word, set_word_status, known_words, meanings_get, meanings_status, song_review, song_meaning |
| decks and review | decks, create_deck, copy_decks_to_base, delete_deck, add_cards, deck_notes, review_next, answer, undo_answer, stats, forecast |
| anki | anki_status, anki_sync, anki_import, anki_deck_fields, export_deck, import_preview, import_commit |
| karaoke and sing | make_karaoke, set_key, set_sync, export_instrumental, export_karaoke_video, mic_*, save_take, takes, song_sung |
| studio | studio, studio_save, studio_layer, studio_export, studio_projects, notes_of, notes_save, pitch, redetect_melody |
| video and clips | add_video, stop_video, source_open, make_clips, line_frame, read_video_text |
| translation and local AI | translate_song, set_translation, deepl_usage, ms_test, llm_status, llm_install, llm_pull, llm_remove |
| models and updates | gpu_status, install_gpu, download_vocal_model, download_model, check_update, download_update, install_update, ytdlp_* |

## Processes and priorities

| Tier | In Kashimochi today | Target |
|---|---|---|
| P0 real-time | microphone and monitoring: the callback in its own process (`audio_worker.py`, higher priority, buffers made once), voice shared through memory rings; `audio_engine.py` reads them for the meter, pitch and takes. Delays and lost blocks in the log (`audio: …`), "Measure the delay" for the real round trip | target: hearing yourself under 25 ms (decision 0006), to confirm on V's PC |
| P1 interactive | HTTP handlers. Calls over 0.5 s are logged as `slow: <api> <s>` | slow calls become jobs |
| P2 jobs | the job runner (`infra/jobs.py`, below): downloads, transcription and timing as jobs; separation and transcription in child processes; alignment, keys, melody, OCR, translation and meanings still in threads | those move into the runner and their own processes in later batches |
| P3 maintenance | resume karaoke after start, update check | after the first screen, skipped while singing |

## Jobs (infra/jobs.py, F09; R2)

- **Steps** are registered by the features (`processing/api.py` `_register_jobs`): `song`, `clip`, `source`, `proxy` (net), `transcribe`, `timing`, `retime`, `relisten` (heavy). `jobs.submit(song, step, args)` queues one; `jobs.stop(song)` is the Stop button (`cancel`).
- **Slots**: heavy = the "parallel" setting (1–3), sep 1 (also used by the karaoke version's separation through `jobs.hold("sep")`), net 1, light 2; on Android heavy is 1 in total and a separation takes it too. A song never has two jobs running at once; jobs start in the order they came.
- **Run numbers**: raised by every submit and stop; a job older than the song's last Stop is stale: `ctx.check()` raises `Cancelled`, its progress isn't shown, its final write is dropped, its temp files go. A step submitted while the same step runs for that song runs once more afterwards.
- **One way out**: every job ends in done, failed or stopped (one `finally`); a silent step is ended by the watchdog (`silence`); a busy library is retried in the store (6 tries), then the job is queued again 10 s later (3 times), then failed.
- **Restart**: rows live in the `jobs` table (library.db). At start `resume()` puts "queued" rows back in line, gives "running" ones (cut off by a crash) one more attempt (`attempt + 1`, failed with a plain message at the second cut-off), and ends a worker the crash left running, only if it is still one of the app's scripts (`proc.is_ours`). A clean quit (`shutdown`) puts running rows back to "queued" without counting an attempt. Songs left "working" without a row (a 1.10 library) are queued as 1.10 did.
- **Own processes** (F10): `P.procs.start_worker("transcribe" | "separate")` runs 1.10's scripts with the same command lines; `infra/workers.run_worker` reads `@@` progress and `!!` errors; Stop ends the whole tree (Windows `taskkill /T /F`, elsewhere the process group), within 3 s; children end themselves when the app is gone (`proc.watch_parent`).
- **Events**: `job` `{id, song, step, state, progress, eta_s, tier, run}` (at most 4 a second per job) beside 1.10's `song` events, which the window still uses unchanged. ETAs from each step's usual length (`job_rates` setting). On a phone, `infra/budget.py` checks free memory against the step's peak before it starts.

## Events

`Events.emit(kind, **data)` sends JSON to every open window over `/events`. 26 kinds today, most used: `songs`, `song`, `decks`, `timing`, `llm`, `source`. They aren't named after a feature yet; the list goes into each feature's manifest in phase C.

## Settings

- `Settings.DEFAULTS` in `app/store.py` is the single list of settings and defaults. `settings.get("key")` takes the key only (checked).
- Known gaps: keys have no feature prefix. API keys (`deepl_key`, `ms_key`) are kept in the computer's credential store since 2.0 (`app/keystore.py`, F33: Windows Credential Manager, a Mac's keychain, elsewhere `secrets.json` readable by the user alone); `settings.json` holds "" for them and the window gets a mask.

## Files and safe operations

- `app/infra/fs.py` (App basics' `app/app_basics/fs.py`: the library is taken in unchanged, `tests/test_app_basics.py`) is the only code that deletes, moves or renames files (the ratchet allows none elsewhere):
  - `atomic_write` / `atomic_write_json`: a temp file in the same folder, then one replace;
  - `move`: retried while Windows holds the file; across drives, copy then delete;
  - `delete`: files or folders, retried for ~3 s, then queued in `data/pending-deletes.json` and tried at the next start (never raises);
  - `delete_soon`: for files the window may still hold (a song's video): retried in the background for ~20 s, then queued.
  - The queue keeps each file's modification time: a file made again since (same name) is left alone.
- `app/infra/ops.py` journals operations that must not stay half-done (`data/ops/`): deleting a song, starting a song over, deleting a deck. A stop midway is finished at the next start (`ops.resume()` in `Api.__init__`); after three failed starts an entry goes to `data/ops/failed/`. Handlers are safe to run twice.
  - `writing(dest)`: a step's result is written under its `.partial` name and renamed when complete (F08); `sweep` removes leftovers at start.
- Start-up order: a checked 1.10 copy put in place (`libmove.apply_pending`, before the log opens) → `fs.init` (pending deletes) → `ops.init` → backup restore (only a verified one) → `Api` (the library opens: format check, copy to `data/backups/`, migrations) → job queues.

## Library format and data folders (R3)

- `PRAGMA user_version` is the library's format; `app/migrations/NNNN_*.py` are the steps (`up(db, ctx)`), each in one transaction with its version. A newer library is refused (`LibraryTooNew`, a plain message); an older one is copied first (SQLite backup call, integrity and rows checked; last 3 kept in `data/backups/`). Tests start from `tests/fixtures/library-1.10.2.sql`, made by 1.10.2's own store.py.
- Folders: with no `LYRICARDS_*` folder named and no `data/` in the install folder, data and models live in `home_folder()` (`%LOCALAPPDATA%\<DATA_ID>`, `~/Library/Application Support/<MAC_DATA_FOLDER>`, `$XDG_DATA_HOME/<DATA_ID>`); otherwise 1.10's layout.
- `app/libmove.py`: a 1.10 library is copied into `<data>.incoming` (library.db and -wal as bytes, then SQLite's backup call from that copy), checked (sizes, SHA-256 for the database, settings and takes, integrity, rows per table), and put in place at the next start. The old folder is only read. Any difference: the copy is removed and the move refused with the reason.
- Backups carry a SHA-256 per file and the format; they're read back before they get their name. Restore refuses a backup it can't verify or a newer one; `apply_restore` needs the `.verified` mark.
- The window releases a song's player before deleting or resetting it (`releaseSong`).
- Tests: `build/checks/test_infra.py` (run by `run.sh`); `tests/` (`python tests/run.py`): security, routes, files, downloads.

## Guard rails (build/checks/)

`run.sh` runs on every push:
- pyflakes
- eslint on the joined window scripts
- translation placeholders
- the `settings.get` default rule
- `ratchet.py`: no file over 600 lines; no direct file operations outside `app/infra/`; no new raw colours in the CSS or colours set from JS
- `imports.py`: every import of the app's own modules points to a file
- `test_infra.py`: safe file operations and the journal

After a cleanup, `python build/checks/ratchet.py --update` locks in the lower numbers.

## Roadmap of the restructuring

| Phase | Work | Status |
|---|---|---|
| A | guard rails, this document, decision records, changelog section for unreleased changes | done |
| B | palettes and sizes in one tokens file (`app/web/tokens/tokens.json` → `build/tokens.py`), product rules check, component gallery with CI screenshots, list of pages (`docs/DESIGN.md`) | done |
| C | split `server.py` into `app/features/<name>/` by the groups above; split the window scripts into modules per page | done: no file over 600 lines; features are mixins on `Api` (no `service.py` yet), scripts are classic scripts in one global scope (not ES modules yet) |
| D | `app/infra/fs.py` and an operation journal (`app/infra/ops.py`) in place of direct file operations | done |
| E | dead code and unused translation keys removed | done: vulture (60 %) reports only dynamic uses (API methods called by name, attributes set for libraries); `build/checks/i18n_unused.py` lists 108 keys built at run time (plurals, numbers, joined strings), kept |
| F | microphone on its own real-time tier | done in code (decision 0006); the 25 ms target is checked on V's PC |

## Decisions

See `docs/decisions/`.
