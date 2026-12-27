# Third-party software and data

Kashimochi bundles or downloads the following. Each keeps its own licence; thank you to everyone who made them.

## Programs in the Windows installer and the Mac apps

| Component | What it does here | Licence |
|---|---|---|
| [Python](https://www.python.org/) 3.12 | Runs the app | PSF License |
| [python-build-standalone](https://github.com/astral-sh/python-build-standalone) (Mac) | The relocatable build of Python used in the Mac app | PSF License for Python; the build scripts are under the Mozilla Public License 2.0 |
| [FFmpeg](https://ffmpeg.org/) 9.1, "essentials" build by [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) (Windows) | Cuts and converts audio and video, as a separate program | GPL-3.0; its source is at [ffmpeg.org](https://ffmpeg.org/download.html), and the build's own README names the commit and the libraries |
| [FFmpeg](https://ffmpeg.org/) 9.1, builds by [Martin Riedl](https://ffmpeg.martin-riedl.de/) for Apple Silicon and Intel (Mac) | Cuts and converts audio and video, as a separate program | LGPL-2.1+ or GPL, depending on the components the build includes (see the build's information page); its source is at [ffmpeg.org](https://ffmpeg.org/download.html) |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) 2026.12.12, its ready-made program | Downloads songs and videos from links | yt-dlp itself is under the Unlicense; the ready-made program includes GPL-3.0+ parts, so as a whole it is GPL-3.0+ (its THIRD_PARTY_LICENSES.txt lists them) |
| [Deno](https://github.com/denoland/deno) 2.9.9 | Lets yt-dlp read YouTube pages | MIT |
| [llama.cpp](https://github.com/ggml-org/llama.cpp)'s llama-server (the ggml authors), in the Windows app and the main Apple Silicon Mac app (not the Intel or macOS 12–13 ones), and llama.cpp's own Android build in the Android app | Runs the built-in translator | MIT (app/engines/llama, with its licence) |
| [NSIS](https://github.com/kichik/nsis) (Windows) | The installer | zlib/libpng licence |

## Python packages

| Package | Licence |
|---|---|
| faster-whisper 1.2.1 (with the Silero VAD model inside it), CTranslate2 4.9.1, onnxruntime | MIT |
| tokenizers, huggingface_hub, hf_xet, flatbuffers, requests | Apache-2.0 |
| [PyAV](https://github.com/PyAV-Org/PyAV) (av) | BSD-3-Clause. Its ready-made packages carry FFmpeg libraries ([pyav-ffmpeg](https://github.com/PyAV-Org/pyav-ffmpeg)) with x264 and x265, which makes those FFmpeg libraries GPL |
| [anki](https://github.com/ankitects/anki) 26.9.5 (Ankitects Pty Ltd and contributors): reads and writes Anki deck packages | GNU AGPL v3 or later |
| kiwipiepy 0.25.1, kiwipiepy_model (Korean) | Apache-2.0 |
| fugashi 1.5.2 (Japanese) | MIT and BSD-3-Clause |
| unidic-lite 1.0.8 (Japanese) | MIT; the UniDic dictionary inside is under its own BSD terms, kept in the package |
| jieba 0.42.1, pypinyin 0.55.0 (Chinese) | MIT |
| fsrs 6.3.3 (review scheduling) | MIT |
| genanki 0.13.1 (Anki files) | MIT |
| pywebview 6.2.1, bottle, proxy_tools; pythonnet and clr-loader (Windows); PyObjC (Mac) | BSD-3-Clause (pywebview) / MIT |
| numpy 2.5.5 | BSD-3-Clause and others (see the package) |
| zstandard 0.25.0 | BSD-3-Clause |
| python-stretch 0.3.1, with [Signalsmith Stretch](https://github.com/Signalsmith-Audio/signalsmith-stretch) (Geraint Luff / Signalsmith Audio): key changes | MIT |
| sounddevice 0.5.6 (microphone), with [PortAudio](https://github.com/PortAudio/portaudio) | MIT; PortAudio: MIT-style (PortAudio licence) |
| Steinberg ASIO, built into the PortAudio library that sounddevice brings on Windows (used only with "Use ASIO") | © Steinberg Media Technologies GmbH. Steinberg offers [the ASIO SDK](https://github.com/audiosdk/asio) under its own licence or GPL-3.0. ASIO is a trademark of Steinberg |
| frozendict | LGPL-3.0-only |
| qrcode-generator (Kazuhiko Arase), app/web/vendor/qrcode.js: the QR code a phone scans to join | MIT |
| certifi | MPL-2.0 |
| orjson | MPL-2.0 and (Apache-2.0 or MIT) |
| tqdm | MPL-2.0 and MIT |
| others pulled in by these (anyio, cffi, charset-normalizer, click, colorama, decorator, filelock, fsspec, h11, httpx2, httpcore2, idna, markdown, packaging, protobuf, pycparser, PySocks, pyyaml, truststore, typing_extensions, urllib3…) | permissive licences; see each package's metadata |

Files from other companies that come inside some Windows packages, under their own terms rather than an open-source licence: NVIDIA's cuDNN library (cudnn64_9.dll) and Intel's OpenMP runtime (libiomp5md.dll, Intel's end user licence) inside CTranslate2, and Microsoft's WebView2 libraries inside pywebview.

## Models and files inside the app

In the Windows installer, the Mac apps and the Android app, besides the dictionaries and artwork below:

| Component | What it does here | Licence |
|---|---|---|
| Clean vocals: HT-Demucs v4 fine-tuned vocals model (Meta, Alexandre Défossez et al.), ONNX export by StemSplit ([StemSplitio/htdemucs-ft-vocals-onnx](https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx)); the chunking code follows their demucs-onnx package | Separates the voice from the music | MIT |
| [Beat This!](https://github.com/CPJKU/beat_this) (Francesco Foscarin, Jan Schlüter, Gerhard Widmer; Institute of Computational Perception, JKU Linz), its small model, exported to ONNX with its spectrogram by this project's "Beat model export" workflow | Beats and bars of a song | MIT (code and weights) |
| [SwiftF0](https://github.com/lars76/swift-f0) pitch model (Lars Nieradzik): app/data/swiftf0/model.onnx, from the swift-f0 0.3.0 package, unchanged; the windowing in app/pitch.py follows the package's own code | The singer's melody | MIT (app/data/swiftf0/LICENSE) |
| Latin lyrics fonts from [Google Fonts](https://github.com/google/fonts) (app/lyric-fonts, each with its licence file) | Settings › Lyrics look | SIL Open Font License 1.1; Permanent Marker: Apache License 2.0 |

## In the Android app (beta)

The Android app runs the same Python code as the computer (the Python packages above that a phone can use: yt-dlp,
jieba, pypinyin, fsrs, genanki, numpy, frozendict…; not anki) plus these:

| Component | What it does here | Licence |
|---|---|---|
| [Chaquopy](https://chaquo.com/chaquopy/) 17.2 runtime, with [Python](https://www.python.org/) 3.14 | Runs the app's Python code on the phone | MIT (Chaquopy); PSF License (Python) |
| [FFmpeg](https://ffmpeg.org/) 7.1.1, built for arm64 by this project (android/tools/build_natives.sh: `--enable-gpl --enable-version3 --enable-libmp3lame`) | Cuts and converts audio and video, as a separate program | GPL-3.0 (this build); its source is at [ffmpeg.org](https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz) and the exact build options are in build_natives.sh |
| [LAME](https://lame.sourceforge.io/) 3.100, inside that FFmpeg | MP3 encoding | LGPL-2.0-or-later |
| [QuickJS-NG](https://github.com/quickjs-ng/quickjs) (the newest release when the app is built) | Lets yt-dlp read YouTube pages (in place of Deno) | MIT |
| [yt-dlp-ejs](https://github.com/yt-dlp/ejs) 0.9.0 | yt-dlp's scripts for YouTube's challenges, which carry [meriyah](https://github.com/meriyah/meriyah) and [astring](https://github.com/davidbonnet/astring) | Unlicense (public domain); meriyah ISC, astring MIT |
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) 2.0.3 (its Android wheels, renamed inside by android/tools/patch_sherpa.py) | Writes down the lyrics with Whisper on the phone | Apache-2.0 |
| [ONNX Runtime](https://onnxruntime.ai/) for Android 1.32.0 | Runs the vocals, timing and pitch models on the phone | MIT |
| [Janome](https://github.com/mocobeta/janome) 0.5.3, with its built-in IPADIC dictionary | Japanese words and readings on the phone (in place of fugashi) | Apache-2.0 (code); IPADIC: its own permissive licence, kept in the package |
| [chevron](https://github.com/noahmorrison/chevron), cached-property, typing-extensions, PyYAML (pure-Python part) | Needed by genanki and fsrs | MIT / BSD-3-Clause / PSF / MIT |
| Kiwi 0.25.0's [Android library](https://github.com/bab2min/Kiwi), with kiwipiepy_model 0.25.0 | Korean words on the phone | Apache-2.0 |
| libc++ (LLVM), from the Android NDK | Needed by the compiled libraries | Apache-2.0 with LLVM exceptions |
| Kotlin standard library (JetBrains) | The app's Android shell | Apache-2.0 |
| Whisper speech models (OpenAI) in the sherpa-onnx format (k2-fsa), downloaded the first time a song needs one and checked by SHA-256 | Writing down the lyrics | MIT |

## Data

| Data | Used for | Licence |
|---|---|---|
| [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html) (Electronic Dictionary Research and Development Group, [licence](https://www.edrdg.org/edrdg/licence.html)), via [jmdict-simplified](https://github.com/scriptin/jmdict-simplified) | Japanese meanings | CC BY-SA 4.0 |
| [CC-CEDICT](https://cc-cedict.org/) (MDBG) | Chinese meanings | CC BY-SA 4.0 |
| [Kengdic](https://github.com/garfieldnate/kengdic) (Joe Speigle, garfieldnate) | Korean meanings | MPL 2.0 |
| [wordfreq](https://github.com/rspeer/wordfreq) (Robyn Speer), built from SUBTLEX (Brysbaert, New, Keuleers et al.), Google Books Ngrams, OpenSubtitles 2018 through OPUS, Wikipedia and the other sources its README lists | How common each word is | data CC BY-SA 4.0, code Apache-2.0 |
| [Open English WordNet](https://github.com/globalwordnet/english-wordnet) 2024 (english-wordnet contributors), derived from Princeton WordNet | English meanings | CC BY 4.0, with the WordNet License for the Princeton WordNet parts |
| Wiktionary via [kaikki.org](https://kaikki.org/) and kaikki-to-yomitan (optional download) | Fuller meanings | CC BY-SA |

The dictionary files shipped with the app (dicts/*.db) are adapted from the data above and are shared under the same terms (CC BY-SA 4.0, MPL 2.0 for the Kengdic part, and Open English WordNet's terms for en.db).

## Artwork

The app's interface font and the icon's lettering (かしもち) are M PLUS Rounded 1c (Coji Morishita, M+ FONTS PROJECT), under the SIL Open Font License 1.1 (app/web/fonts/OFL.txt); the app ships a subset with Latin letters and kana.

The page titles of the Tobiume flavour are in Zen Antique (Copyright 2021 The Zen Antique Project Authors, https://github.com/googlefonts/zen-antique), under the SIL Open Font License 1.1 (app/web/fonts/OFL-zen-antique.txt).

The app's transitions (switches, choices, menus and others: app/web/tobi-ui) are Tobi UI 1.7.1, by this app's own author, under the MIT licence (its text is in app/web/tobi-ui/LICENSE), so any project may use them.

The app's file handling, plain error messages and problem reports (app/app_basics, app/web/app-basics) are App basics 0.2.0, by this app's own author, under the MIT licence (its text is beside them), so any project may use them.

## Downloaded when you use them

| Component | Licence |
|---|---|
| Whisper speech models (OpenAI), in the CTranslate2 format from [Systran](https://huggingface.co/Systran) and [Mobius Labs](https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo) on Hugging Face (computers; the Android app's are above) | MIT |
| The built-in translator's model: [Hy-MT2-1.8B](https://huggingface.co/tencent/Hy-MT2-1.8B) (Q4_K_M GGUF from [tencent/Hy-MT2-1.8B-GGUF](https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF)). Hy-MT2 © 2026 Tencent | Apache-2.0 ([licence text](https://www.apache.org/licenses/LICENSE-2.0); the model's LICENSE.txt is in its repository) |
| llama.cpp's llama-server, from its GitHub releases, where the app doesn't carry it (Intel and macOS 12–13 Macs) | MIT |
| onnxruntime-gpu 1.24.4 and NVIDIA's CUDA runtime, cuFFT, cuBLAS and cuDNN (only if you set up the graphics card) | MIT (onnxruntime); NVIDIA's own licence terms |
| The built-in local AI: [Ollama](https://github.com/ollama/ollama) from its GitHub releases when you set it up; translation models are downloaded through it from the Ollama library (Qwen3: Apache-2.0) | MIT (Ollama); each model its own licence |
| An Ollama you installed yourself, and its models | their own licences |
| Japanese pitch accent and kanji details (Settings › Dictionaries): [Kanjium](https://github.com/mifunetoshiro/kanjium) by Uros O. (accents.txt, kanjidict.txt, elements.txt), whose kanji data comes from [KANJIDIC](https://www.edrdg.org/wiki/index.php/KANJIDIC_Project) and [KRADFILE](https://www.edrdg.org/krad/kradinf.html) (Electronic Dictionary Research and Development Group, [licence](https://www.edrdg.org/edrdg/licence.html)). "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database." The app turns the three files into data/dicts/ja-kanjium.db, an adaptation shared under the same licence; that folder's NOTICES.md names it again | CC BY-SA 4.0 |
| Lyrics fonts for Japanese, Korean and Chinese picked in Settings › Lyrics look, from [Google Fonts](https://github.com/google/fonts), the first time each is used | SIL Open Font License 1.1 |

## Services you can connect

DeepL, Microsoft Translator, LRCLIB, Jellyfin and AnkiConnect are used only when you set them up, under their own terms.

Lyrics found through LRCLIB (or a lyrics site you choose) belong to their owners. They are fetched only when you ask, for your own study, and kept on your device; the app ships no lyrics.

Song details are looked up on MusicBrainz (core data CC0) only when you press "Find the details"; covers come from the Cover Art Archive (each belongs to its owner; kept on your device for that song, never shared) and genres from Wikidata (CC0).

Reading lyrics shown in a video uses PaddleOCR's PP-OCRv6 and PP-OCRv5 (Korean) text models (PaddlePaddle authors, Apache License 2.0), in the ONNX form published by RapidOCR (RapidAI, Apache License 2.0). They are downloaded the first time this is used, not shipped with the app.

Precise lyric timing downloads Meta's MMS forced-alignment model (torchaudio's MMS_FA, from "Scaling Speech Technology to 1,000+ Languages", Pratap et al., 2023), licensed CC BY-NC 4.0 (non-commercial use only; changed: converted to ONNX by this project's "Lyric timing model" workflow).

Where this project publishes a timing model of a language's own (in its "models" release as aligner-<language>.onnx), that model is downloaded and used for that language in place of MMS. These are wav2vec2 models released under Apache-2.0: facebook/wav2vec2-large-960h-lv60-self (English; trained on LibriSpeech, CC BY 4.0, and Libri-Light), w11wo/wav2vec2-xls-r-300m-korean (Korean; Zeroth-Korean, CC BY 4.0), vitouphy/wav2vec2-xls-r-300m-japanese (Japanese; Common Voice, CC0) and jonatasgrosman/wav2vec2-large-xlsr-53-chinese-zh-cn (Chinese; partly ST-CMDS, CC BY-NC-ND 4.0), all built on Meta's XLS-R / wav2vec 2.0, converted to ONNX.

Word meanings in other languages than English (downloaded when you learn from one of them) come from JMdict (EDRDG, CC BY-SA 4.0; French and Spanish meanings, through jmdict-simplified) and from the French, Spanish, Japanese, Korean and Chinese Wiktionaries (CC BY-SA 4.0), extracted by kaikki.org (wiktextract); Chinese meanings are converted between Simplified and Traditional characters with OpenCC (Carbo Kuo / BYVoid and contributors, Apache-2.0). Built by this project's "Meaning dictionaries" workflow.
