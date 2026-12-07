# Contributing

Thanks for helping! Bug reports, translations and code are all welcome.

## Reporting a bug

In the app, open **Settings → About → Copy a report** and paste it into a new issue, together with what you did and what happened. The report holds the app version, Windows version and the end of the log. It contains no API keys or personal folder names, but read it before posting.

## Translations

The interface is written in English. Each language is a file in `app/web/i18n/` (`fr.json`, `ja.json`…):

```json
"Add a song": "Ajouter une chanson",
"{n} songs": "{n} chansons"
```

- The left side is the English text exactly as it appears in the app. Only change the right side.
- `{n}`, `{m}`, `{k}` stand for numbers. `{x}`, `{t}` and others stand for names or times. Keep them in the translation.
- Text missing from a file stays in English, so partial translations are fine.
- To add a language, copy `fr.json`, translate it, and add the language to `UI_LANGS` in `app/web/parts/labels.js` and to the installer's list in `build/installer/setup.nsi`.

The current translations were machine-assisted, so fixes from native speakers are especially useful.

## Lyrics sites

Lyrics sites are only searched when the user asks, and users can add their own in Settings → Lyrics sites. A site is described by its search address, with `{q}`, `{title}` or `{artist}` where the search words go. If a suggested site stops working, please open an issue.

## Code

- `app/server.py`: the local server and the window's API (`/api/<method>`) not yet moved to a feature
- `app/features/<name>/`: one folder per feature: `__init__.py` (its manifest) and `api.py` (its API methods)
- `app/web/`: the interface (plain HTML, CSS and JavaScript, no build step)
- `app/lang/`: one module per language (word splitting, readings, dictionary lookups)
- `app/transcribe.py`: transcription in its own process
- `build/`: dictionary builders, installer scripts

How it all fits together, and the restructuring under way: `docs/ARCHITECTURE.md`. Why things are the way they are: `docs/decisions/`.

### Rules (checked by `build/checks/run.sh` on every push)

- `settings.get("key")` takes the key only; defaults live in `Settings.DEFAULTS` (`app/store.py`).
- No file over 600 lines. The files already over it may only shrink: put new code in a new module.
- No new direct file deletes, moves or renames (`os.remove`, `Path.unlink`, `shutil.rmtree`…): Windows may still hold the file and the operation stops half-way. Use `Api._remove_files` for now; a shared helper comes with the restructuring. A line that really needs one ends with a comment saying `check: allow` and why.
- No new colours written in the CSS or set from JavaScript: use the palette variables (`var(--accent)`, `var(--text-2)`…).
- After removing code, run `python build/checks/ratchet.py --update` to lock in the lower numbers.

### Every change

- Add a line under **Unreleased** in `CHANGELOG.md` (or under **Internal** if users won't notice it).
- Keep changes focused, and describe in the pull request how you tested them.
