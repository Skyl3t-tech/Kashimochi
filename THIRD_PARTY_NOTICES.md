# Third-party software and data

Kashimochi bundles or downloads the following. Each keeps its own licence; thank you to everyone who made them.

## Programs bundled with the Windows installer

| Component | What it does here | Licence |
|---|---|---|
| [Python](https://www.python.org/) 3.12 | Runs the app | PSF License |
| [python-build-standalone](https://github.com/astral-sh/python-build-standalone) (Mac only) | The relocatable build of Python used in the Mac app | PSF License for Python; the build scripts are under the Mozilla Public License 2.0 |
| [FFmpeg](https://ffmpeg.org/) — macOS arm64 build by [Martin Riedl](https://ffmpeg.martin-riedl.de/) (Mac only) | Cuts and converts audio and video | LGPL-2.1+ or GPL, depending on the components the build includes (see the build's information page). FFmpeg runs as a separate program; its source is available from [ffmpeg.org](https://ffmpeg.org/download.html). |
| [FFmpeg](https://ffmpeg.org/) — "essentials" build by [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) | Cuts and converts audio and video | GPL-3.0 (this build is configured with `--enable-gpl --enable-version3`). FFmpeg runs as a separate program; its source is available from [ffmpeg.org](https://ffmpeg.org/download.html) and the build's configuration from gyan.dev. |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Downloads songs and videos from links | Unlicense (public domain) |
| [Deno](https://deno.com/) | Lets yt-dlp read YouTube pages | MIT |
| [NSIS](https://nsis.sourceforge.io/) | The installer | zlib/libpng licence |

## Python packages

| Package | Licence |
|---|---|
| faster-whisper, CTranslate2, onnxruntime | MIT |
| tokenizers, huggingface_hub, hf_xet, flatbuffers | Apache-2.0 |
| PyAV (av) | BSD-3-Clause |
| kiwipiepy, kiwipiepy_model (Korean); on Android, Kiwi's own Android library | Apache-2.0 |
| fugashi (Japanese) | MIT and BSD-3-Clause |
| unidic-lite (Japanese) | MIT (as declared by the package) |
| jieba, pypinyin (Chinese) | MIT |
| fsrs (review scheduling) | MIT |
| genanki (Anki files) | MIT |
| pywebview, pythonnet, proxy_tools, bottle | BSD-3-Clause / MIT |
| numpy | BSD-3-Clause and others (see the package) |
| zstandard | BSD-3-Clause |
| python-stretch, with Signalsmith Stretch (Geraint Luff / Signalsmith Audio): key changes | MIT |
| sounddevice (microphone), with PortAudio | MIT; PortAudio: MIT-style (PortAudio licence) |
| frozendict | LGPL-3.0-only |
| qrcode-generator (Kazuhiko Arase), app/web/vendor/qrcode.js: the QR code a phone scans to join | MIT |
| tqdm | MPL-2.0 and MIT |
| others pulled in by these (anyio, cffi, click, filelock, fsspec, h11, httpx2, httpcore2, idna, packaging, protobuf, pycparser, pyyaml, truststore, typing_extensions…) | permissive licences; see each package's metadata |

## In the Android app (beta)

The Android app runs the same Python code as the computer (the Python packages above that a phone can use: yt-dlp,
jieba, pypinyin, fsrs, genanki, numpy, frozendict…) plus these:

| Component | What it does here | Licence |
|---|---|---|
| [Chaquopy](https://chaquo.com/chaquopy/) 17.2 runtime, with [Python](https://www.python.org/) 3.14 | Runs the app's Python code on the phone | MIT (Chaquopy); PSF License (Python) |
| [FFmpeg](https://ffmpeg.org/) 7.1.1, built for arm64 by this project (android/tools/build_natives.sh: `--enable-gpl --enable-version3 --enable-libmp3lame`) | Cuts and converts audio and video, as a separate program | GPL-3.0 (this build); its source is at [ffmpeg.org](https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz) and the exact build options are in build_natives.sh |
| [LAME](https://lame.sourceforge.io/) 3.100, inside that FFmpeg | MP3 encoding | LGPL-2.0-or-later |
| [QuickJS-NG](https://github.com/quickjs-ng/quickjs) | Lets yt-dlp read YouTube pages (in place of Deno) | MIT |
| [yt-dlp-ejs](https://github.com/yt-dlp/ejs) 0.9.0 | yt-dlp's scripts for YouTube's challenges | Unlicense (public domain) |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 2.0.3 (its Android wheels, renamed inside by android/tools/patch_sherpa.py) | Writes down the lyrics with Whisper on the phone | Apache-2.0 |
| [ONNX Runtime](https://onnxruntime.ai/) for Android 1.32.0 | Runs the vocals, timing and pitch models on the phone | MIT |
| [Janome](https://github.com/mocobeta/janome) 0.5.3, with its built-in IPADIC dictionary | Japanese words and readings on the phone (in place of fugashi) | Apache-2.0 (code); IPADIC: its own permissive licence, kept in the package |
| [chevron](https://github.com/noahmorrison/chevron), cached-property, typing-extensions, PyYAML (pure-Python part) | Needed by genanki and fsrs | MIT / BSD-3-Clause / PSF / MIT |
| Kotlin standard library (JetBrains) | The app's Android shell | Apache-2.0 |
| Whisper speech models (OpenAI) in the sherpa-onnx format (k2-fsa), downloaded the first time a song needs one and checked by SHA-256 | Writing down the lyrics | MIT |

## Data

| Data | Used for | Licence |
|---|---|---|
| [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html) (Electronic Dictionary Research and Development Group, [licence](https://www.edrdg.org/edrdg/licence.html)), via [jmdict-simplified](https://github.com/scriptin/jmdict-simplified) | Japanese meanings | CC BY-SA 4.0 |
| [CC-CEDICT](https://cc-cedict.org/) (MDBG) | Chinese meanings | CC BY-SA 4.0 |
| [Kengdic](https://github.com/garfieldnate/kengdic) (Joe Speigle, garfieldnate) | Korean meanings | MPL 2.0 |
| [wordfreq](https://github.com/rspeer/wordfreq) (Robyn Speer), built from SUBTLEX (Brysbaert, New, Keuleers et al.), Google Books Ngrams, OpenSubtitles 2018 through OPUS, Wikipedia and the other sources its README lists | How common each word is | data CC BY-SA 4.0, code Apache-2.0 |
| Wiktionary via [kaikki.org](https://kaikki.org/) and kaikki-to-yomitan (optional download) | Fuller meanings | CC BY-SA |
| [SwiftF0](https://github.com/lars76/swift-f0) pitch model (Lars Nieradzik): app/data/swiftf0/model.onnx, from the swift-f0 0.3.0 package, unchanged | The singer's melody and the live pitch line in karaoke | MIT (app/data/swiftf0/LICENSE); the windowing in app/pitch.py follows the package's own code (MIT) |

The dictionary files shipped with the app (dicts/*.db) are adapted from the data above and are shared under the same terms (CC BY-SA 4.0, and MPL 2.0 for the Kengdic part).

## Artwork

The app's interface font and the icon's lettering (かしもち) are M PLUS Rounded 1c (Coji Morishita, M+ FONTS PROJECT), under the SIL Open Font License 1.1 (app/web/fonts/OFL.txt); the app ships a subset with Latin letters and kana.

## Downloaded when you use them

| Component | Licence |
|---|---|
| Whisper speech models (OpenAI), in the CTranslate2 format from Systran and Mobius Labs on Hugging Face | MIT |
| Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, Alexandre Défossez et al.), ONNX export by StemSplit ([StemSplitio/htdemucs-ft-vocals-onnx](https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx)); the chunking code follows their demucs-onnx package; shipped inside the installers and the Android app | MIT |
| onnxruntime-gpu, NVIDIA CUDA runtime and cuFFT (only if you set up the graphics card) | MIT / NVIDIA's own licence terms |
| NVIDIA cuBLAS and cuDNN (only if you set up the graphics card) | NVIDIA's own licence terms |
| Ollama and its models (optional, installed by you) | their own licences |
| The built-in translator's model: [Hy-MT2-1.8B](https://huggingface.co/tencent/Hy-MT2-1.8B) (Q4_K_M GGUF from [tencent/Hy-MT2-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF)). Hy-MT2 © 2026 Tencent, Apache-2.0 | Apache-2.0 ([licence text](https://www.apache.org/licenses/LICENSE-2.0); the model's LICENSE.txt is in its repository) |
| Japanese pitch accent and kanji details (Settings › Dictionaries): [Kanjium](https://github.com/mifunetoshiro/kanjium) by Uros O. (accents.txt, kanjidict.txt, elements.txt), whose kanji data comes from [KANJIDIC](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) and [KRADFILE](https://www.edrdg.org/krad/kradinf.html) (Electronic Dictionary Research and Development Group, [licence](https://www.edrdg.org/edrdg/licence.html)). "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." The app turns the three files into data/dicts/ja-kanjium.db, an adaptation shared under the same licence; that folder's NOTICES.md names it again | CC BY-SA 4.0 |
| Beats and bars of a song: [Beat This!](https://github.com/CPJKU/beat_this) (Francesco Foscarin, Jan Schlüter, Gerhard Widmer; Institute of Computational Perception, JKU Linz), its small model, exported to ONNX with its spectrogram by this project's "Beat model" workflow and published in the release tagged "models" | MIT (code and weights) |
| The built-in translator's engine: [llama.cpp](https://github.com/ggml-org/llama.cpp)'s llama-server (the ggml authors), the build for your computer from its GitHub releases, shipped inside the Windows and Mac installers (app/engines/llama, with its LICENSE) | MIT |

## Services you can connect

DeepL, Microsoft Translator, LRCLIB, Jellyfin and AnkiConnect are used only when you set them up, under their own terms.

Lyrics found through LRCLIB (or a lyrics site you choose) belong to their owners. They are fetched only when you ask, for your own study, and kept on your device; the app ships no lyrics.

Song details are looked up on MusicBrainz (core data CC0) only when you press "Find the details"; covers come from the Cover Art Archive (each belongs to its owner; kept on your device for that song, never shared) and genres from Wikidata (CC0).

Reading lyrics shown in a video uses PaddleOCR's PP-OCRv6 and PP-OCRv5 (Korean) text models (PaddlePaddle authors, Apache License 2.0), in the ONNX form published by RapidOCR (RapidAI, Apache License 2.0). They are downloaded the first time this is used, not shipped with the app.

Reading and writing Anki deck packages uses Anki's own engine, the `anki` Python package (Ankitects Pty Ltd and contributors, GNU Affero General Public License v3.0 or later; source: https://github.com/ankitects/anki).

The English dictionary is built from Open English WordNet 2024 (english-wordnet contributors, https://github.com/globalwordnet/english-wordnet), licensed CC BY 4.0, with word frequencies from wordfreq (Robyn Speer, CC BY-SA 4.0).

Lyrics fonts picked in Settings › Lyrics look come from the Google Fonts repository (https://github.com/google/fonts): the Latin ones ship inside the app (app/lyric-fonts, each with its licence file), the others are downloaded the first time they're used. Each is under the SIL Open Font License 1.1, except Permanent Marker (Apache License 2.0). M PLUS Rounded 1c ships with the app (OFL 1.1).

The built-in local AI downloads Ollama (https://github.com/ollama/ollama, MIT License) from its GitHub releases when you set it up; translation models are downloaded through it from the Ollama library under their own licenses (Qwen3: Apache 2.0).

Precise lyric timing downloads Meta's MMS forced-alignment model (torchaudio's MMS_FA, from "Scaling Speech Technology to 1,000+ Languages", Pratap et al., 2023), licensed CC BY-NC 4.0 (non-commercial use only; changed: converted to ONNX by this project's "Lyric timing model" workflow).

Where this project publishes a timing model of a language's own (in its "models" release as aligner-<language>.onnx), that model is downloaded and used for that language in place of MMS. These are wav2vec2 models released under Apache-2.0: facebook/wav2vec2-large-960h-lv60-self (English; trained on LibriSpeech, CC BY 4.0, and Libri-Light), w11wo/wav2vec2-xls-r-300m-korean (Korean; Zeroth-Korean, CC BY 4.0), vitouphy/wav2vec2-xls-r-300m-japanese (Japanese; Common Voice, CC0) and jonatasgrosman/wav2vec2-large-xlsr-53-chinese-zh-cn (Chinese; partly ST-CMDS, CC BY-NC-ND 4.0), all built on Meta's XLS-R / wav2vec 2.0, converted to ONNX.

Word meanings in other languages than English (downloaded when you learn from one of them) come from JMdict (EDRDG, CC BY-SA 4.0; French and Spanish meanings, through jmdict-simplified) and from the French, Spanish, Japanese, Korean and Chinese Wiktionaries (CC BY-SA 4.0), extracted by kaikki.org (wiktextract); Chinese meanings are converted between Simplified and Traditional characters with OpenCC (Carbo Kuo / BYVoid and contributors, Apache-2.0). Built by this project's "Meaning dictionaries" workflow.
