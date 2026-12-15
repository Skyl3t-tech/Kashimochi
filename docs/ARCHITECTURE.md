# Architecture

How Kashimochi is put together today, and where it's heading. It follows the App Framework that all of V's apps share. Phases A (this document and the guard rails) and B (design tokens, gallery, design notes in docs/DESIGN.md) and C (split by feature) are done. The later phases are listed at the end.

## Overview

```
Window (pywebview: WebView2 on Windows, WebKit on a Mac)          app/lyricards.pyw
  │  shows app/web/ (plain HTML, CSS, JS, no build step)
  │  POST /api/<method>  ·  GET /events (server-sent events)  ·  GET /media/…
  ▼
Local server (ThreadingHTTPServer on 127.0.0.1)                     app/httpd.py (+ app/server.py: Api, start-up)
  │  only the calls the feature manifests list, per caller (window, phone, guest): app/infra/routes.py, docs/security.md
  └─ Api: the feature mixins; 201 listed calls today
       ├─ Store (SQLite, data/library.db) and Settings (data/settings.json)    app/store.py
       ├─ Events: one queue per open window, sent over /events
       ├─ worker threads: downloads (1), transcriptions (3, "parallel" setting), alignment, keys, ad-hoc threads
       ├─ child processes: separate.py (voice/music), transcribe.py (Whisper), ffmpeg, the built-in Ollama
       └─ in-process modules: lang/*, lyrics, analysis, pitch, aligner (ONNX), ocr (ONNX), audio_engine (microphone)
```

The data folder (`paths.DATA`) holds `library.db`, `settings.json`, `log.txt`, audio, vocals, karaoke files, takes, covers, fonts, dictionaries and models. On a Mac it's `~/Library/Application Support/Lyricards/data/`.

## Code map

| Area | Where today | Notes |
|---|---|---|
| Start-up, window, crash/safe mode | `app/lyricards.pyw` | redirects output to `log.txt`; start-up failures are shown in an alert |
| Paths, tools, environment | `app/paths.py` | all data folders are named here |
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
| Voice separation | `app/separate.py` | own process |
| Transcription | `app/transcribe.py` | own process |
| Lyric timing | `app/aligner.py` | in-process thread |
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
| processing | retry_song, retranscribe, reanalyze_song, reanalyze, analyze, cancel, the download and transcription workers |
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
| P2 jobs | separation and transcription in child processes; downloads, alignment, keys, translation and meanings in threads | one job runner with slots per resource, cancel and progress events |
| P3 maintenance | resume karaoke after start, update check | after the first screen, skipped while singing |

## Events

`Events.emit(kind, **data)` sends JSON to every open window over `/events`. 26 kinds today, most used: `songs`, `song`, `decks`, `timing`, `llm`, `source`. They aren't named after a feature yet; the list goes into each feature's manifest in phase C.

## Settings

- `Settings.DEFAULTS` in `app/store.py` is the single list of settings and defaults. `settings.get("key")` takes the key only (checked).
- Known gaps: keys have no feature prefix; API keys (`deepl_key`, `ms_key`) are kept in `settings.json`. The framework keeps secrets in the OS credential store, which is a later change with a migration.

## Files and safe operations

- `app/infra/fs.py` is the only code that deletes, moves or renames files (the ratchet allows none elsewhere):
  - `atomic_write` / `atomic_write_json`: a temp file in the same folder, then one replace;
  - `move`: retried while Windows holds the file; across drives, copy then delete;
  - `delete`: files or folders, retried for ~3 s, then queued in `data/pending-deletes.json` and tried at the next start (never raises);
  - `delete_soon`: for files the window may still hold (a song's video): retried in the background for ~20 s, then queued.
  - The queue keeps each file's modification time: a file made again since (same name) is left alone.
- `app/infra/ops.py` journals operations that must not stay half-done (`data/ops/`): deleting a song, starting a song over, deleting a deck. A stop midway is finished at the next start (`ops.resume()` in `Api.__init__`); after three failed starts an entry goes to `data/ops/failed/`. Handlers are safe to run twice.
- Start-up order: `fs.init` (pending deletes) → `ops.init` → backup restore → `Api` (registers the handlers, `ops.resume()`) → job queues.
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
