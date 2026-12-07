# Kashimochi かしもち

**Lyrics that stick. Learn the words, sing the song.**

*(formerly Lyricards)*

Learn **Korean, Japanese, Chinese and English** from the songs and videos you love, in the language of your choice.

Paste a link, and Kashimochi downloads the song, writes down its lyrics on your computer, underlines the words worth learning at your level, and turns anything you click into review cards, with the lyric line and its audio as the example.

<!-- Screenshots: add a few to docs/ and link them here, e.g. ![Song page](docs/song.png) -->

## Features

- **Songs from a link**: YouTube, YouTube Music, SoundCloud, Bilibili, Niconico and most video sites. You can paste several links or a whole playlist at once, and a playlist is kept together as a collection.
- **Lyrics written down offline**: Whisper (faster-whisper) runs on your PC, on the processor or an NVIDIA graphics card. When a video has people-made subtitles in the language, those are used instead, and English subtitles become the line-by-line translation.
- **Other lyrics sources**: synced lyrics from LRCLIB, lyrics sites you choose, a page you link, or pasted text. Lyrics without timing are timed to the song automatically.
- **Video or audio**: watch the music video with subtitles (full screen too), or focus on the lyrics.
- **Karaoke**: a Karaoke section with the singer's voice taken out, karaoke lyrics that fill as they're sung, key change, guide vocal, a queue, playlists, your microphone with echo, takes, and a small Studio to layer them. Save the instrumental or a karaoke video.
- **Study karaoke view**: word-by-word fill timed to the singing on the video, and a per-song sync nudge. An optional "clean vocals" step separates the voice from the music for better timing (fastest with an NVIDIA graphics card).
- **Make it yours**: a Study look and a Karaoke look, each with what's shown, sizes, position (or drag the lyrics anywhere), background, outline and shadow, karaoke style (fill, whole word, bouncing dot), colours and a font for each language; save looks under a name. A live preview in Settings.
- **Precise lyric timing**: once a song has its karaoke version, a forced-alignment model places each syllable where it's sung.
- **Readings**: furigana or rōmaji above Japanese words, romanization above Korean, pinyin above Chinese, switched on or off per language.
- **Stand-out words**: picked for your level from word-frequency data, with offline dictionaries (JMdict, CC-CEDICT, Kengdic, Open English WordNet, plus optional Wiktionary).
- **Learn from any language**: meanings, translations and cards in English, French, Spanish, Japanese, Korean or Chinese (from JMdict and Wiktionary, or translated), apart from the app's language.
- **Review the song**: after singing, what the song is about (explained by the local AI), the lines that carry it and the words that matter most, ready to hear and turn into cards.
- **Review**: spaced repetition with FSRS, with word, listening, fill-in-the-lyric, sentence and scene cards. Cards of the same word are spaced out.
- **Anki**: export and import `.apkg` files, and sync through AnkiConnect.
- **Video clips**: cut clips from links or local files, with shadowing practice. When you add a link, the app checks whether it's a song or a regular video.
- **Translations**: a local AI built in (Ollama, free and private, set up in one click), DeepL or Microsoft Translator. Translate a song into several languages at once and show two under each line.
- **App languages**: English, Français, 日本語, 한국어, 简体中文, 繁體中文, Español.

## Install

### Windows

1. Download **Kashimochi-Setup.exe** from the [latest release](../../releases/latest).
2. Run it. It installs for your Windows account, with no administrator rights needed. You can pick the app language, and download the speech model during installation.
3. Open Kashimochi, follow the short welcome tour, and add a song.

**"Windows protected your PC"?** New apps that aren't signed with a paid certificate get this warning from SmartScreen. Click **More info → Run anyway**. The installer is built automatically from this repository's source on GitHub (see the Actions tab).

**Space needed:** about 1.2 GB for the app, 0.5–3 GB for the speech model (Turbo, the default, is about 1.6 GB), plus your songs.

**Requirements:** Windows 10 or 11, 64-bit. An NVIDIA graphics card is optional and makes transcription several times faster.

### Mac (preview)

The Mac version is new and still being tested. Please [report problems](../../issues).

1. Download the disk image for your Mac from the [latest release](../../releases/latest), open it and drag **Kashimochi** into **Applications**:
   - **Kashimochi-mac.dmg**: Apple Silicon (M1 or later), macOS 14 Sonoma or later.
   - **Kashimochi-mac-legacy.dmg**: Apple Silicon on macOS 12 Monterey or 13 Ventura.
   - **Kashimochi-mac-intel.dmg**: Macs with an Intel processor, macOS 12 Monterey or later.
2. Open Kashimochi. The app isn't signed with a paid Apple developer account, so the first time macOS says it can't verify it. Click **Done**, then open **System Settings › Privacy & Security**, scroll down and click **Open Anyway** next to the message about Kashimochi. You only do this once.
3. The welcome tour sets things up, including the speech model download.

**If it still won't open** (it says it's damaged, or it starts and no window appears): open **Terminal** and run

```
xattr -cr /Applications/Kashimochi.app
```

then open it again. If a window still doesn't appear, an alert says why, and the details are in `~/Library/Application Support/Lyricards/data/log.txt` (attach it to a [bug report](../../issues)). Check that you have the disk image for your Mac's processor (Apple menu › About This Mac).

Your songs, decks and settings are kept in `~/Library/Application Support/Lyricards` (the app's former name, kept so nothing moves).

**Requirements:** macOS 12 Monterey or later (Apple Silicon or Intel). Transcription runs on the processor, so it's slower than on a PC with an NVIDIA graphics card.

## Using your own data responsibly

Kashimochi downloads media and fetches lyrics only on your request, for your own study. Respect the terms of the sites you use and the rights of artists and publishers. Don't share downloaded songs or lyrics.

## Building from source

The app is Python (a small local server in `app/server.py`) with a web interface (`app/web`) shown in a window by pywebview.

**Run it for development** (Python 3.12):

```
pip install -r requirements.txt
python app/lyricards.pyw
```

Put `ffmpeg.exe`, `yt-dlp.exe` and `deno.exe` in a `tools/` folder next to `app/`, and the dictionaries in `dicts/` (see below).

**Dictionaries:** `build/build_dicts.py` builds `ja.db`, `ko.db` and `zh.db` from JMdict (jmdict-simplified JSON), CC-CEDICT and Kengdic. `build/build_freq.py` adds the wordfreq frequency tables. The installer build takes them from a release tagged `dicts` (asset `lyricards-dicts.zip`).

**Mac app:** `build/make_mac.sh [main|legacy|intel]` builds `Kashimochi.app` and its disk image (see the top of the script for what each one is) on a Mac of the matching processor, with a relocatable Python from python-build-standalone. The same workflow builds it on GitHub's Mac machines.

**Installer:** `build/make_stage.ps1` gathers Python, the packages, the tools, the dictionaries and the app into `build/stage`, then runs NSIS. The GitHub workflow `.github/workflows/build.yml` does this whenever a release with a `v…` tag is published, and attaches the installer to it.

## Translating the app

The interface text lives in `app/web/i18n/<language>.json` as `"English": "translation"` pairs. The current translations were machine-assisted, so corrections from native speakers are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Kashimochi is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License v3.0** (see [LICENSE](LICENSE)). Copyright © 2026 Skyl3t-tech.

Kashimochi bundles third-party programs and data under their own licences, including FFmpeg (GPL-3.0) and dictionaries under CC BY-SA 4.0. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
