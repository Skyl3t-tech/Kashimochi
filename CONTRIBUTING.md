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
- To add a language, copy `fr.json`, translate it, and add the language to `UI_LANGS` in `app/web/app.js` and to the installer's list in `build/installer/setup.nsi`.

The current translations were machine-assisted, so fixes from native speakers are especially useful.

## Lyrics sites

Lyrics sites are only searched when the user asks, and users can add their own in Settings → Lyrics sites. A site is described by its search address, with `{q}`, `{title}` or `{artist}` where the search words go. If a suggested site stops working, please open an issue.

## Code

- `app/server.py`: the local server and everything the window asks for (`/api/<method>`)
- `app/web/`: the interface (plain HTML, CSS and JavaScript, no build step)
- `app/lang/`: one module per language (word splitting, readings, dictionary lookups)
- `app/transcribe.py`: transcription in its own process
- `build/`: dictionary builders, installer scripts

Keep changes focused, and describe in the pull request how you tested them.
