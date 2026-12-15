# Functions register (F01–F46)

One row per function of report A (engine 0.72 vs 1.10.2). The mark is V's (function-marks, 15 Dec 2026). Status: `1.10` = the
app still does what 1.10.2 does (the fallback); `R1`… = the batch that brought it. Provenance says where the code came from:
`own` = written in this repo for 2.0 (no engine code copied, even where the mark allows it); `tobi-engine <ver>, <file> lines a–b`
= ported from V's engine under a "publish" mark, with the header the spec asks for (§6). A "skip" removes nothing.
Checked by `build/checks/provenance.py`.

| ID | Function | Mark | Status | Files | Tests | Provenance |
|---|---|---|---|---|---|---|
| F01 | Add songs from my own audio/video files: names, album and cover from tags; lyrics from a same-name .lrc/.txt/.srt or the tags; copy into the library or leave in place | publish | 1.10 | | | |
| F02 | Add a whole folder: size and free space shown first, progress, a hard Stop (keep or remove what was added), never adds the library's own files | publish | 1.10 | | | |
| F03 | Watched folders: new files added by themselves; a moved or renamed file is found again | publish | 1.10 | | | |
| F04 | Drop files on the window; "Open with" / a second launch hands files to the running app (Windows; Mac Apple Event) | publish | 1.10 | | | |
| F05 | Song names cleaned from file names (video ids, [4K], "Official MV", artist from folder names) | publish | 1.10 | | | |
| F06 | "Is this the same song?" asked when a new song sounds or is named like another; whole-library duplicate scan | publish | 1.10 | | | |
| F07 | Songs whose sound file is gone are listed and I'm asked, not reset and re-downloaded | publish | R1 | `app/features/library/api.py` (missing_songs, missing_fix), `app/web/parts/missing-songs.js` | `tests/test_missing.py` | own (written in this repo for 2.0; no engine code copied) |
| F08 | Files kept safe: deleting a song never deletes my own file; results written under a temp name then renamed; half-written files swept; an unreadable settings file kept aside; library format version checked | publish | R1, R3 (done) | `app/infra/fs.py` (partial, finish, writing, sweep, is_inside), `app/migrations/` (FORMAT, LibraryTooNew, numbered steps, copy first), `app/store.py` (settings.bad), `app/server.py` (sweep at start); results under .partial names: separation, transcript, clips, covers, frames, subtitles, video cuts, karaoke video, Studio imports/mixes/tracks, takes | `tests/test_files.py`, `tests/test_migrations.py` | own (written in this repo for 2.0; no engine code copied) |
| F09 | Stop really stops; no song stuck "working"; jobs retried when the library is busy; a song re-timed while timing is timed again | rewrite | R2 | `app/infra/jobs.py` (runner: slots, run numbers, stop, resume, busy re-queue), `app/infra/jobrows.py` (jobs table), `app/infra/jobsignals.py` (job events, ETAs, hooks), `app/infra/budget.py` (phone memory budget), `app/infra/workers.py`, `app/store.py` (busy retries), `app/features/processing/api.py` (steps registered; cancel → jobs.stop) | `tests/test_jobs.py`, `tests/test_jobs_db.py`, `tests/test_jobs_events.py`, `tests/test_api_jobs.py` | own: Written for 2.0 (F09 "rewrite"); no engine code (no engine file opened) |
| F10 | Heavy work can't crash the app: lyric timing, key changes, melody and OCR in their own processes | publish | R2 (part) | `app/infra/proc.py` (alive, watch_parent; is_ours, end_orphan), `app/plat/desktop.py` (start_worker, tree kill), `app/transcribe.py`, `app/separate.py`; transcription and separation only: timing, key changes, melody and OCR stay in threads until a later batch | `tests/test_workers.py`, `tests/test_procs.py` | tobi-engine 0.72.0, `tobi_engine/infra/proc.py` lines 1–48 (alive, watch_parent); the rest own |
| F11 | Key change with Signalsmith Stretch (MIT), clearer voice | publish | 1.10 | | | |
| F12 | A key picked before the karaoke version exists is kept and made first; next keys made ahead; play a key without saving it | publish | 1.10 | | | |
| F13 | Song language found from four parts of the song; asked when unsure; lyrics written down again in the language I pick | publish | 1.10 | | | |
| F14 | Song sections (intro, verse, chorus, outro) from the timed lyrics | publish | 1.10 | | | |
| F15 | Sharper lyric timing: one model per language (wav2vec2 ko/ja/zh/en), each line checked against where it was heard, English lines in ko/ja songs timed by the English model. Engine notes: 144 of 157 lines timed vs MMS's 71 (0.4.2); Korean 96 % vs MMS 88 % (0.41.0) | publish | 1.10 | | | |
| F16 | Kanji read as the singer sings them (運命 さだめ…), furigana follows | publish | 1.10 | | | |
| F17 | No lyrics shown where nobody sings (interludes, breaks) | publish | 1.10 | | | |
| F18 | Lyrics I paste are timed from what the transcription heard; only the rest goes to the aligner | publish | 1.10 | | | |
| F19 | Edit lyrics, one line a row: unchanged and reworded lines keep their time, [mm:ss] tags work, "Add a line at 0:42", lyrics for a song that has none; readings reset only on changed lines | publish | 1.10 | | | |
| F20 | Edit furigana (press a word, write its reading; kept after re-analysis) | publish | 1.10 | | | |
| F21 | Song details sheet: names in both scripts, language, tags, where lyrics came from, "Show the file" | publish | 1.10 | | | |
| F22 | Genre from Wikidata (CC0) | publish | 1.10 | | | |
| F23 | Faster karaoke fill timing on long songs | publish | 1.10 | | | |
| F24 | "Help improve lyric timing": corrections kept as training pairs | skip | 1.10 | | | |
| F25 | Save a karaoke video in 16:9, 9:16 or 1:1, a part of the song, background picture/clip/colour, end card, readings and translation lines, long lines split into phrases, quick preview | skip (asked) | 1.10 | | | |
| F26 | iPhone: video copy at most 1080p, made in the background with progress; the player opens at once | publish | 1.10 | | | |
| F27 | Drag the lyrics anywhere in the look editor; looks saved by name | publish | 1.10 | | | |
| F28 | Repeat after the singer: short pieces at 100/75/50 % and it checks the words I said | skip | 1.10 | | | |
| F29 | Duets: singer marks in lyrics, a colour per singer | skip | 1.10 | | | |
| F30 | No flicker when lists update; sheets stack with "Leave without saving?"; missed events caught up after a reconnect | publish | 1.10 | | | |
| F31 | Every error explained by its code, with a fix button | publish | 1.10 | | | |
| F32 | The app's language follows the computer's until one is picked; dates in the app's language | publish | 1.10 | | | |
| F33 | DeepL/Microsoft keys kept in the computer's credential store, not settings.json | publish | 1.10 | | | |
| F34 | Updates install only when the file's SHA-256 checks out | publish | R1 | `app/features/models/api.py` (_update_sha, _fetch_update, install_update) | `tests/test_downloads.py` | own (written in this repo for 2.0; no engine code copied) |
| F35 | Backup restore safer and of any size: only expected names, real path check, restore from where the file is | publish | R1, R3 (part) | `app/features/backup/api.py` (SHA-256 per file in the manifest, read back before named, restore refuses unverified or newer), `app/server.py` (apply_restore only after the checks); restoring straight from where the file is (pick token) is not done | `tests/test_security.py`, `tests/test_backup.py` | own (written in this repo for 2.0; no engine code copied) |
| F36 | Dictionaries installed with a checked manifest and a NOTICES.md beside them | rewrite | 1.10 | | | |
| F37 | Hear yourself with a choice of space (studio, room, hall, none); meter-only mode | skip | 1.10 | | | |
| F38 | Mic choice kept by name; delay measured with headphones (quiet clicks); takes report dropouts and clipping; callbacks without new arrays | publish | 1.10 | | | |
| F39 | A take never copies or deletes a file it wasn't given (save_take from uploads only) | publish | R1 | `app/features/sing/api.py`, `app/infra/routes.py` (check_args), `app/lyrics.py`, `app/features/lyrics/api.py`, `docs/security.md` (audit) | `tests/test_security.py`, `tests/test_routes.py` | own (written in this repo for 2.0; no engine code copied) |
| F40 | Loop recording: one take per round; an unfinished round kept | skip | 1.10 | | | |
| F41 | Cover mix (voice chain, rooms, LUFS) and tuning a take for a cover | skip | 1.10 | | | |
| F42 | Window server: only routes listed by features callable; media needs the token (cookie for tags); token compared safely; size caps; idle connections closed; media sub-folders checked | publish | R1 (part) | `app/httpd.py`, `app/infra/routes.py`, feature manifests; the token still stays in the window's address | `tests/test_security.py`, `tests/test_routes.py` | own (written in this repo for 2.0; no engine code copied) |
| F43 | Uploads written in 1 MB pieces, never whole in memory | publish | R1 | `app/infra/uploads.py`, `app/httpd.py` | `tests/test_security.py` | own (written in this repo for 2.0; no engine code copied) |
| F44 | Phones: each feature lists the routes a phone may call; secret settings hidden from phones; phone setting writes limited | publish | R1 | feature manifests (phone=, guest=), `app/features/settings/api.py`, `app/httpd.py` (LanHandler) | `tests/test_security.py`, `tests/test_routes.py` | own (written in this repo for 2.0; no engine code copied) |
| F45 | Checked downloads (resume, retries, SHA-256) for speech models, OCR models, fonts; Ollama a pinned, checked release | publish | R1, R3 (part) | `app/infra/net.py` (https only, caps, github_asset, hf_files), `app/ollama_engine.py`, `app/features/models/api.py`, `app/transcribe.py`, `app/ocr.py`, `app/features/processing/align.py`, `app/features/study/api.py`, `app/yomitan.py`, `app/media.py`; not pinned: Ollama (GitHub's latest), the GPU wheels (pip, wheels only), yt-dlp -U (its own checks); fonts and Wiktionary have no published checksum | `tests/test_downloads.py` | own (written in this repo for 2.0; no engine code copied) |
| F46 | One log format with areas | publish | R1 (part) | `app/infra/log.py`; server, phones, install, backup, library, sing lines so far | `tests/test_log.py` | own (written in this repo for 2.0; no engine code copied) |
