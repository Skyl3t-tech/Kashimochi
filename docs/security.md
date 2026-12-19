# Security model and the path-parameter audit

How the app's two servers decide who may do what (spec-rebuild §5), and the audit of every API method that takes
something that could name a file (F39). Batch R1 of the rebuild, December 2026.

## Who may call what

| Caller | How it proves itself | What it reaches |
|---|---|---|
| window | the per-launch token: `X-Token` header, `?t=` (media, events), or the `km_t` cookie (HttpOnly, SameSite=Strict) set when the window opens; compared in constant time | the calls the manifests list in `routes` (201 today) |
| phone | its own key from pairing (stored hashed), same ways, cookie `km_key` | only the calls listed in `phone=[...]` (138 today) |
| guest | the party key (`X-Party` or cookie `km_party`), until the party ends | the 16 calls of `guest=[...]` through `/party/api/<call>`, and covers |
| none | – | the window's own files (`app/web/`, open source) and, on the phones' server, pairing and joining a party |

- The route table (`app/infra/routes.py`) is built from the feature manifests (`app/features/<name>/__init__.py`) plus
  the server's own four calls. A public method that no manifest lists is not callable (today: `lang`, `shutdown`,
  `party_call`, `fill_missed_singing`). Default is window only.
- `/media/…`, `/events` and `/upload` need the token or a key, like the calls. Media names are single file names that
  must resolve inside their folder.
- The window's server answers only to `Host: 127.0.0.1:<port>` or `localhost:<port>`; the phones' server only to an IP
  address (a web page using DNS rebinding sends its own name). A POST with an `Origin` of another site is refused.
- Bodies of calls are capped at 64 MB; uploads have a cap per kind (`infra/uploads.py`); idle connections close after
  120 s.
- Arguments named like ids (`id`, `sid`, `song_id`, `deck_id`, `card_id`, `source_id`, `song`, `pl`, `lang`, and the
  lists `ids`, `songs`, `note_ids`, `langs`) must be numbers or `[A-Za-z0-9_-]` words; `take` must be a take name. Checked
  before every call (109 listed calls take one of these).
- Phones never receive `deepl_key`, `ms_key`, `phone_devices` or `pull_from` (emptied in `boot` and `settings_update`), and can't
  change the settings in `phone_no_write` (keys, export folder, service addresses, the computer's microphone, updates,
  phones). Declared in `app/features/settings/__init__.py`.
- Uploads (`POST /upload`) are written in 1 MB pieces into `data/incoming/`; the token is good once, for one hour, and
  only for the caller that sent the file. Left-over files are removed at the next start.

Tests: `tests/test_security.py` (each attack below; they fail on 1.10.2) and `tests/test_routes.py` (every `api()` call
of the window's pages, of the pages a phone opens, and of the party page, against the lists).

## Audit: API methods whose parameters could name a file (F39)

Method: every public method of `server.Api` (205), read for parameters that are a path, a URL the computer fetches, a
name or id that becomes part of a file name, or an upload token. **36 methods (and the `/media` route) found; all closed** (rows 8 and 32 hold several methods; the table says which needed
a change and which were already safe). "Closed" means
no caller can make the app read, write, copy, open or delete a file of the caller's choosing through it.

| # | Method (parameter) | What it could do in 1.10.2 | How it is closed |
|---|---|---|---|
| 1 | `save_take(src_path)` | a paired phone made the computer copy, then delete, any file | parameter removed: upload token only, and only a file in `data/incoming/` is removed; the app's own recording goes through `_save_take` (not a route) |
| 2 | `show_in_folder(path)` | open the file manager at any path | window only; only existing files inside the data folder, the export folder or Downloads |
| 3 | `export_deck(folder)` | write the deck file into any folder | parameter removed: the export folder set on the computer |
| 4 | `source_open(kind="file", ref)` | open any file as a video source (the window's "paste its full path") | window only (not on the phone list): the window's user is at the computer. Pick tokens from the file dialog are planned (spec §5) |
| 5 | `settings_update(values.export_folder…)` | set where exports are written | phones can't change it (`phone_no_write`); the window sets it from the folder dialog |
| 6 | `dev_setting(key, value)` | set any setting | window only, and only with the developer page switched on |
| 7 | `page_lyrics(url)` | a `file://` address read a file on the computer and sent its text back (shown by a test) | http(s) only; `lyrics.fetch_page` refuses other schemes for every caller |
| 8 | `site_lyrics(…)` with `save_lyric_sites(sites)` | a site template with `file://` (also through the hidden browser window) | `fetch_page` and `_get_html` take http(s) only |
| 9 | `site_template(url)` | – (only text) | nothing to close; the template it makes is used through 8 |
| 10 | `mv_use(url)` | any address handed to yt-dlp | http(s) only |
| 11 | `add_song(url)`, 12 `add_batch(urls)`, 13 `check_links(text)` | – | already http(s) only |
| 14 | `open_url(url)` | – | already http(s) only; window only |
| 15 | `delete_take(name)`, 16 `export_take(name)` | – (already `[\w.-]`) | id-shape check kept; no leading dot |
| 17 | `take_lock(name)`, 18 `take_rename(name)` | read `takes/<name>.json` before checking the name | the name is checked before any file is read |
| 19 | `take_pitch(take)`, 20 `studio_layer(take)`, 21 `studio_tune(take)` | – (resolved from the song's takes) | plus the `take` argument check |
| 22 | `studio_save(id)` and the `studio_version_*` calls (23–26) | `id="../../x"` wrote `x.studio.json` outside the takes folder | `id` must be an id (all 109 calls with id-like arguments) |
| 27 | `studio_midi(name)` | – (made into a safe tag) | nothing more |
| 28 | `dict_download(lang)`, 29 `dict_import(token, lang)`, 30 `dict_remove(lang)` | `lang="../x"` wrote or deleted `…/x-extra.db` | `lang` must be one of the app's languages (and an id) |
| 31 | `restore_backup(token)` | zip entries like `../restore-pending-x/…` got out (text-prefix check); any name was restored | only the names a backup holds, each resolved inside the restore folder; the start-up restore moves only those names |
| 32 | `import_take(token)`, `import_preview(token)`, `import_commit(token)`, `studio_export(project.renders)` | an upload token of another caller | tokens are tied to their sender and expire |
| 33 | `/media/<kind>/<name>` (not a method, same risk) | served without the token | token or key needed; the name must resolve inside its folder (1.10.2 already refused `../`) |
| 35 | 2.0 (R8): `transfer_manifest()` and `GET /xfer/<transfer id>/<number>` (computer → phone app) | – (new) | phone class, and only while the window's user opened the 30-minute window (`transfer_open`, window only); files are asked for by their number in the manifest the computer made, never by a name or a path; the phones' server rules apply (paired key, home-network address, IP `Host`). The phone app's side (`pull_start(address, code)`, window only) contacts only a private IPv4 address, writes only `<known folder>/<plain name>` from the manifest, and keeps a file only when its size and SHA-256 match |
| 34 | 2.0: `add_files(paths)`, `add_folder(path)`, `folder_info(path)`, `drop_add(paths)`, `handoff_files(paths)`, `watch_add(path)`, `watch_remove(path)`, `pick_songs(folder)` (songs from your own files, F01–F04) | – (new) | window only (not on the phone list; phones get `imports`, `stop_import`, `watch_folders`, which take no path). The files are only read (tags, content key) and copied into the library or noted where they are; the app's own folders and other song libraries are refused; nothing outside the data folder is ever deleted (removing an import goes through `delete_song`). `watch_folders` can't be written by a phone (`phone_no_write`). `/media/own/<song>/<audio\|video>` serves only a song's own file, the one the window added (`source_path`), never a path from the address |

Other parameters read and found safe: `download_model(name)` (must be in the model list), `font_ensure(key)` (font
list), `cleanup(what)` (fixed kinds), `anki_import(deck, model)` (AnkiConnect query text, not paths), `use_lyrics(page)`
(stored as text), `playlist_save(name)`, `create_deck(name)`, `rename_tag(old, new)` (database text only).

## Not done yet (see docs/functions.md)

- The token still stays in the window's address (`?t=`); removing it needs the page to keep it in memory first.
- Pick tokens for files chosen in the native dialog (row 4) and restoring a backup straight from where the file is.
- Rate limits beyond pairing codes. (The 30-minute transfer window of spec §4 came with R8: row 35.)
