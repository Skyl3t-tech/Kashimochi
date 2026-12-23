# Kashimochi かしもち

**Lyrics that stick. Learn the words, sing the song.**

*(formerly Lyricards)*

Learn **Korean, Japanese, Chinese and English** from the songs and videos you love, in the language of your choice.

Paste a link, and Kashimochi downloads the song, finds its lyrics or writes them down on your device, underlines the words worth learning at your level, and turns anything you click into review cards, with the lyric line and its audio as the example.

<!-- Screenshots: add a few to docs/ and link them here, e.g. ![Song page](docs/song.png) -->

## Features

- **Songs from your own files** (computers): add music or video files or whole folders, or watch a folder.
- **Songs from a link**: YouTube, YouTube Music, SoundCloud, Bilibili, Niconico and most video sites. You can paste several links or a whole playlist at once, and a playlist is kept together as a collection.
- **Lyrics**: the video's people-made subtitles first, then LRCLIB. When neither has them, look them up on lyrics sites, paste them, or let Whisper write them down on your own device (on a PC, on the processor or an NVIDIA graphics card). English subtitles become the line-by-line translation.
- **Other lyrics sources**: lyrics sites you choose, a page you link, or pasted text. Lyrics without timing are timed to the song automatically.
- **Video or audio**: watch the music video with subtitles (full screen too), or focus on the lyrics.
- **Karaoke**: a Karaoke section with the singer's voice taken out, karaoke lyrics that fill as they're sung, key change, guide vocal, a queue, playlists, your microphone with echo, takes, and a small Studio to layer them. Save the instrumental or a karaoke video.
- **Study karaoke view**: word-by-word fill timed to the singing on the video, and a per-song sync nudge. An optional "clean vocals" step separates the voice from the music for better timing (fastest with an NVIDIA graphics card).
- **Practise a part**: pick lines or a part of the song and loop it, slower if you like, with a metronome.
- **Make it yours**: a Study look and a Karaoke look, each with what's shown, sizes, position (or drag the lyrics anywhere), background, outline and shadow, karaoke style (fill, whole word, bouncing dot), colours and a font for each language; save looks under a name. A live preview in Settings.
- **Precise lyric timing**: once a song has its karaoke version, a forced-alignment model places each syllable where it's sung.
- **Japanese extras**: edit furigana, and see pitch accent and kanji details.
- **Readings**: furigana or rōmaji above Japanese words, romanization above Korean, pinyin above Chinese, switched on or off per language.
- **Stand-out words**: picked for your level from word-frequency data, with offline dictionaries (JMdict, CC-CEDICT, Kengdic, Open English WordNet, plus optional Wiktionary).
- **Learn from any language**: meanings, translations and cards in English, French, Spanish, Japanese, Korean or Chinese (from JMdict and Wiktionary, or translated), apart from the app's language.
- **Review the song**: after singing, what the song is about (explained by the local AI), the lines that carry it and the words that matter most, ready to hear and turn into cards.
- **Review**: spaced repetition with FSRS, with word, listening, fill-in-the-lyric, sentence and scene cards. Cards of the same word are spaced out.
- **Anki**: export and import `.apkg` files, and sync through AnkiConnect.
- **Video clips**: cut clips from links or local files, with shadowing practice. When you add a link, the app checks whether it's a song or a regular video.
- **Translations**: a built-in translator that works offline (Windows, and Apple Silicon Macs on macOS 14 or later), a local AI (Ollama, free and private, set up in one click), DeepL or Microsoft Translator. Translate a song into several languages at once and show two under each line.
- **App languages**: English, Français, 日本語, 한국어, 简体中文, 繁體中文, Español.

## Install

Kashimochi Beta 0.5 runs on four platforms:

| Platform | Needs | File in the release |
|---|---|---|
| Windows | Windows 10 or 11, 64-bit | `Kashimochi-<version>-windows-setup.exe` |
| Mac with Apple Silicon | macOS 14 Sonoma or later | `Kashimochi-<version>-mac-arm64.dmg` |
| Mac with Apple Silicon, older macOS | macOS 12 Monterey or 13 Ventura | `Kashimochi-<version>-mac-arm64-legacy.dmg` |
| Mac with an Intel processor | macOS 12 Monterey or later | `Kashimochi-<version>-mac-intel.dmg` |

There is also an [Android beta](#android-beta).

### Windows

1. Download **Kashimochi-&lt;version&gt;-windows-setup.exe** from the [latest release](../../releases/latest).
2. Run it. It installs for your Windows account, with no administrator rights needed. You can pick the app language, and download the speech model during installation.
3. Open Kashimochi, follow the short welcome tour, and add a song.

**"Windows protected your PC"?** New apps that aren't signed with a paid certificate get this warning from SmartScreen. Click **More info → Run anyway**. The installer is built automatically from this repository's source on GitHub (see the Actions tab).

**Space needed:** about 1.2 GB for the app, 0.5–3 GB for the speech model (Turbo, the default, is about 1.6 GB), plus your songs.

An NVIDIA graphics card is optional and makes transcription several times faster.

### Mac (preview)

The Mac version is new and still being tested. Please [report problems](../../issues).

1. Download the disk image for your Mac (see the table above) from the [latest release](../../releases/latest), open it and drag **Kashimochi** into **Applications**.
2. Open Kashimochi. The app isn't signed with a paid Apple developer account, so the first time macOS says it can't verify it. Click **Done**, then open **System Settings › Privacy & Security**, scroll down and click **Open Anyway** next to the message about Kashimochi. You only do this once.
3. The welcome tour sets things up, including the speech model download.

**If it still won't open** (it says it's damaged, or it starts and no window appears): open **Terminal** and run

```
xattr -cr /Applications/Kashimochi.app
```

then open it again. If a window still doesn't appear, an alert says why, and the details are in `~/Library/Application Support/Kashimochi/data/log.txt` (attach it to a [bug report](../../issues)). Check that you have the disk image for your Mac's processor (Apple menu › About This Mac).

Transcription runs on the processor, so it's slower than on a PC with an NVIDIA graphics card. The built-in translator doesn't come with the Intel and macOS 12–13 disk images.

### Coming from version 1

The beta is a fresh start, numbered 0.5 until the full release. It installs beside version 1, as **Kashimochi Beta**, and version 1 won't offer it as an update: download it here once, and later versions update by themselves. Version 1 and its library stay as they are.

The new version offers to copy your songs, cards, review progress and settings when it first opens. You can also do it later in **Settings › App › Storage**, while the new library is still empty. The old library is only read, never changed.

Your library is kept in `%LOCALAPPDATA%\Lyricards` on Windows and `~/Library/Application Support/Kashimochi` on a Mac. Updating or uninstalling the beta doesn't touch it.

### Android (beta)

For Android 8 or later on a 64-bit ARM phone. Download the file ending in `-android-beta.apk` from the release, open it on the phone, and allow your browser to install apps when Android asks. The app tells you when there's a newer version, which installs over it and keeps your songs.

The phone app works on its own: add a song from a link or Share it from YouTube, then study, review and sing along. It can also get your songs from the computer app over Wi-Fi (**Settings › Your phone**).

On a computer for now:

- Anki sync and deck import, and decks exported with review progress (plain `.apkg` export works)
- the built-in translator and the local AI (DeepL or Microsoft keys work)
- singing with the microphone, takes and the Studio
- making karaoke videos and clips, and reading lyrics from a video
- adding your own files and watched folders
- hosting a party or pairing another phone
- updating from inside the app, and opening folders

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

**Dictionaries:** `build/build_dicts.py` builds `ja.db`, `ko.db` and `zh.db` from JMdict (jmdict-simplified JSON), CC-CEDICT and Kengdic, and `en.db` (`--en`) from Open English WordNet. `build/build_freq.py` adds the wordfreq frequency tables. The installer build takes them from a release tagged `dicts` (asset `lyricards-dicts.zip`).

**Android app:** see the steps in `.github/workflows/android.yml` (`android/tools/prepare.py`, then Gradle).

**Mac app:** `build/make_mac.sh [main|legacy|intel]` builds `Kashimochi.app` and its disk image (see the top of the script for what each one is) on a Mac of the matching processor, with a relocatable Python from python-build-standalone. The same workflow builds it on GitHub's Mac machines.

**Installer:** `build/make_stage.ps1` gathers Python, the packages, the tools, the dictionaries and the app into `build/stage`, then runs NSIS. The GitHub workflow `.github/workflows/build.yml` builds the Windows installer and the Mac disk images as test artifacts. `.github/workflows/release.yml` uses it for a `v2.*` tag and makes a draft release with the files.

## Translating the app

The interface text lives in `app/web/i18n/<language>.json` as `"English": "translation"` pairs. The current translations were machine-assisted, so corrections from native speakers are very welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Kashimochi is free software: you can redistribute it and/or modify it under the terms of the **GNU General Public License v3.0** (see [LICENSE](LICENSE)). Copyright © 2026 Skyl3t-tech.

Kashimochi bundles third-party programs and data under their own licences, including FFmpeg (GPL-3.0) and dictionaries under CC BY-SA 4.0. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
