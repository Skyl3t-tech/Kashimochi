# Changelog

The text under each version is what goes in the GitHub release notes, and what the app shows in its update window.

Each change adds its line under **Unreleased** in the same commit, in the words a user would use. At release, the heading becomes the version number. Lines under **Internal** stay out of the release notes.

## 0.5.0

Kashimochi Beta 0.5 is a fresh start of the free app: Windows, Mac and, new, Android. Add a song from a link or your own files, and the app finds or writes down its lyrics, translates them, and turns its words into cards to review; sing along in Karaoke. A short tutorial walks you through your first song.

**Before you update**
- This is a fresh start, numbered 0.5 until the full release. It installs beside the old 1.x app, as Kashimochi Beta, with its own library. The old app and its library stay as they are, and it won't offer you this version by itself.
- Your songs, cards, review progress and settings can be copied over: the app offers it when it first opens, or later in Settings › App › Storage, while the new library is still empty.
- Updating or uninstalling the beta never touches your library.
- The pitch lane and the practice scores on the singing screen are not in this version. Recording takes stays.

**New**
- Android (beta): the app on an Android phone, on its own, without a computer. Add a song from a link (or Share it from YouTube to the app); the phone finds the lyrics or writes them down, and you study, make cards, review and sing along to the karaoke. Long jobs carry on with the screen off, show their progress in a notification with a Stop button, and pick up where they stopped. What a phone can't do yet says "On a computer for now".
- Songs from the computer to the phone app: on the computer, Settings › App › Your phone › "Send my songs to the phone app" opens for 30 minutes and shows an address and a code. In the Android app, type them under "Get songs from my computer", over the same Wi-Fi. Songs come with their sound, lyrics, timings, translations, decks, cards and review progress. If the phone already has songs, you choose whether the computer's are added to them or replace them; replaced songs are kept on the phone and can be brought back. A cut transfer carries on where it stopped. After the first time, no code is needed. You can also link the app by scanning the QR code of Settings › App › Your phone › Add a phone.
- A tutorial for the first song: it shows, step by step on the real pages, how to add a song from a link, then check its title, lyrics, translation and words, and sing it. You can skip it, and open it again in Settings › App › About.
- Songs from your own files: in Add a song, pick music or video files, or a whole folder. Names, album and cover come from the files' tags (or are cleaned up from the file names), lyrics from a same-name .lrc or .txt, the tags, or a video's subtitles; otherwise they're written down as usual. Files are copied into the library, or left where they are (Settings › Your own files); a moved or renamed file is found again.
- A whole folder shows how many songs it holds, their size and the free space before anything is added, then its progress, with a Stop that keeps or removes what was added. Your own files are never deleted.
- Watched folders: music and videos saved into them are added by themselves.
- Drop files or folders on the window to add them.
- New songs take their lyrics from the video's own subtitles, then from LRCLIB. When neither has them, the song's page offers to paste them or to write them down from the singing. Settings › Lyrics & languages › Lyrics can write them down without asking.
- Android: the built-in translator works on the phone too, offline, and is the default there. DeepL and Microsoft stay available. Its model (about 1.1 GB) downloads the first time.
- Android: spoken words in Review, with the phone's own voices.
- Android: words light up whole while their timing is only estimated; once a song has its karaoke version, they fill as they're sung, as on a computer.
- Android: when memory is short, a smaller speech model is used instead of giving up.
- Studio: every take of a song shows as a small waveform under the track in use. Click a part of a take to use it there, or drag across it for just that stretch: the pieces are joined at a quiet moment, without a gap or a click. Recording again into a track adds a take to it.
- Studio: a mixing table with every source side by side: level, volume, left/right, tone, evening out and effects, the music included. "Suggest levels" measures them and sets a starting point.
- New movement across the app: switches, choices and menus glide, the main button leans to the mouse, a song window leans as you drag it, and long jobs fill their own button. Anything that can't be undone is now held for a moment instead of clicked. With "reduce motion" on in your device's settings, the app stays still.
- More movement where it helps: a deleted song, word, playlist or take goes off to the horizon while the others close up; dark and light spread out from the button you press; messages stack up instead of covering each other; the numbers in Review and Progress roll; a finished review gets its check mark.
- Queue and playlists: drag a song by its handle to move it. On a touch screen, swipe a song to the left (or press ⋯) to move or remove it, and a word in a deck to edit or delete it.
- KM remote, the page your friends open at a karaoke party, moves like the app: the pill glides, a song is swiped or dragged, and one that leaves the queue goes to the horizon.
- A small ? at the top right of Home, Library, Review, Decks, Progress, Sing, Playlists, Queue, Practice and Studio says what you can do there.
- Android: Settings is a list; each entry opens its own page.
- The Lyrics button is on the singing page too.
- Android: backups, decks and other files the app makes go where you choose, such as Download, so they stay when the app is removed.
- The queue panel on the singing screen can look a song up on YouTube and add it, without leaving the song.
- Picking a key that isn't ready yet shows its progress, and dictionaries wait their turn instead of being refused.
- Edit furigana is in the Lyrics window too.
- Built-in translator that works offline, the default on new installs. It comes with the Windows app and the Apple Silicon Mac app (macOS 14 or later), and downloads its model (about 1.1 GB) the first time.
- Korean: words are shown as they are sung, with their helper verbs, as for Japanese.
- Japanese: pitch accent and kanji details in the word sheet (a small download in Settings › Dictionaries).
- Hear any word or line, offline, with your device's own voices.
- The song's language is worked out from four parts of the song, not only its start. When they disagree, the song page asks which language it is, and lyrics written down from the singing are written down again in the one you pick.
- Editing lyrics keeps the timing of the lines you didn't change or only reworded, understands [mm:ss] tags, and can give lyrics to a song that had none.
- Edit furigana: on a Japanese song, press a word and write its reading. Your readings are kept when the song is analysed again.
- A song that sounds or is named like one you have asks whether it is the same song. Settings › Storage can check the whole library.
- Better timing: no lyrics where nobody sings, pasted lyrics keep the timing heard in the song, and each timed line is checked against where it was heard.
- Practise a part: pick any lines, or a part of the song found from its sound and lyrics (you can rename and move the parts). Practice has its own panel and lyrics list, with a metronome and a bar of clicks between passes.
- Song parts are found better: a chorus sung again with the same words is always a chorus, and a verse that sounds a bit like the chorus is no longer called one. Parts you renamed or moved yourself are kept as they are.
- Key changes use Signalsmith Stretch, so the voice sounds clearer in other keys, and run in their own process. A key picked for a song that doesn't have its karaoke version yet is kept and made first once it has one.
- Find the details uses MusicBrainz and the Cover Art Archive. Genres come from Wikidata. Apple's catalogue is no longer asked.
- Errors are explained in plain words, with a button to what fixes them.
- The app's language follows your computer's until you pick one.
- DeepL and Microsoft keys are kept in your computer's password store.
- The voice separation model, the beat model and the Latin lyrics fonts come inside the app, so they need no download.
- Smaller changes: the Study and Karaoke switch opens the song that is playing; picking a translation no longer moves the page, and the menu says how many there are; lyrics can be dragged in the look preview; the Processing list is in the order songs joined it and shows work on finished songs; on iPhone, the video copy is made in the background with its progress and no longer plays two sounds; the microphone delay can be measured with headphones, and takes say when sound was lost or too loud.
- Show the file: the song's menu opens the folder that holds its sound file.
- Update checks read a small file published with each release that lists every download and its checksum.
- Texts added since version 1.10 are translated into all seven languages (a few messages are still in English).

**Fixed**
- "Currently unavailable" no longer shows after adding a word, or when moving between pages, while everything works.
- After a karaoke party, songs you add yourself no longer carry a guest's name.
- Texts and buttons are no longer cut off, on a phone or in any language; a long meaning in a deck shows whole.
- Going quickly from song to song could leave the app waiting, with clicks that did nothing for a few seconds.
- A mix saved from the Studio has the voices at the level you heard: they came out louder before.
- Studio: an exported mix is balanced as you heard it. Voices used to come out 3 dB louder in the file than in the Studio.
- The lyrics glide from line to line while a song plays, instead of jerking at each new line.
- Android: the Turbo speech model is used when the phone has room for it; it was turned away with memory to spare.
- A function that fails or doesn't answer now says "Currently unavailable" and why, instead of nothing. On Android, what isn't built yet (the microphone, your own music files, Anki, karaoke videos) says "Coming soon".
- Karaoke: while a take is recorded, the player's record button is a stop button that ends the take.
- Android: the guide vocal stays in time after being turned off, then up.
- Getting songs from the computer no longer replaces the phone's songs without asking: add to them, or replace them (asked twice). The songs an earlier import replaced can be brought back (Settings › App › Your phone).
- Review: Hard no longer brings the same cards back without end. A card being learned comes back once more, then moves on to days.
- The window remembers its choices after the app is closed: Studio's view, your practice results, the small player's place and where you were in the tutorial.
- Windows installer: in a folder that already holds other files, the app goes into its own folder there, so nothing of yours can be replaced or removed.
- Safety: a paired phone could ask the computer to copy and then delete any file, or to read a file through the lyrics-page box. Phones now reach only what their pages use.
- Safety: the app's songs, covers and takes could be read by another program or web page on the computer without the window's key. Everything the window loads now needs it, and the app answers only to its own address.
- Safety: phones no longer receive your DeepL and Microsoft keys or the list of paired phones, and can't restore a backup or change the computer's own settings (keys, export folder, service addresses, microphone, updates).
- Restoring a backup only takes the library, settings, covers, takes and songs from the file, and nothing can land outside the app's folder. The computer keeps its own settings, and Restart reopens the app. Big backups no longer need their whole size in memory.
- Backups are read back and checked before they get their name, and say how many songs left in their own folders they don't hold. A damaged backup or one from a newer version is refused, with the reason.
- Updates are installed only when the downloaded file matches the checksum published with the release; otherwise the app says so and installs nothing. The local AI's download is checked the same way, and the vocals model and fonts pick up where a cut-off download stopped.
- Songs whose sound file is missing are no longer started over and downloaded again by themselves: the app lists them and asks whether to download them again, remove them, or keep them as they are.
- Your files are safer: results are only renamed into place when complete, half-written files are cleaned up, an unreadable settings file is kept aside, the library is copied before its format changes, and a library from a newer version is refused with a message.
- Stop now ends a song's work and every program it started, and Try again right after starts cleanly.
- A song no longer stays "working" after a crash or a close, a busy library is waited for, and asking for lyric timing again while it runs times it once more.
- Downloads of speech models, the timing model, OCR models and meaning dictionaries are checked before use, over a secure connection, and cut-off downloads carry on.
- A song deleted while it was being worked on stays deleted.
- Finding the music video never deletes your own video file, and an exported deck never overwrites an earlier one.

- The tutorial moves on when you use what it shows, and no longer says a song failed when it didn't.
- Karaoke: a song no longer switches to its karaoke version by itself, and its tab shows the progress while it's being made.
- The guide vocal is no longer late after being turned off and on again.
- The Translate button no longer stays on "Translating…" after an error.
- Android: windows are centred and rounded all around, the status bar's icons can be read, and the lyrics scroll more smoothly.
- A microphone without a name no longer fails to open.

**Internal**
- Computer → phone transfer (R8): app/features/transfer (api.py: the 30-minute window, a library copy made with SQLite's backup call, numbered files with SHA-256, served on the phones' server by number with Range; pull.py: the phone's pairing, checked manifest names, staging by SHA-256 with resume, install through the restore folder). tests/test_transfer.py runs a real Android-mode app in its own process against the test computer.
- Android: android/ (the shell: WebView, foreground service, notification, Share target), app/plat/android.py with steps and yt-dlp as threads (plat/inproc.py), sherpa-onnx and onnxruntime-android (plat/android_ml.py), app/main_android.py, the Android beta workflow (ffmpeg + LAME and QuickJS-NG built for arm64, test key, artifact only).
- Rebuild branch (2.0): `app/appname.py` holds the name and ids; `tests/` (plain `python tests/run.py`) with attack tests; branch CI on Windows; `docs/functions.md` register and `build/checks/provenance.py`; `docs/security.md` with the path-parameter audit.
- The window's and phones' servers moved to `app/httpd.py`; calls go through a route table built from the feature manifests (`infra/routes.py`), uploads through `infra/uploads.py`, downloads through `infra/net.py`, the log through `infra/log.py`.
- Platform layer `app/plat/` (desktop, Android stubs, a fake for tests), picked once at start (`KM_PLATFORM` for tests); `paths.py` now reads its folders and tools from it, with the same names and values.
- Job runner `infra/jobs.py` (F09, written new): slots per resource, run numbers so an older run's result is dropped, Stop that ends a step's processes, one final state for every job.
- `infra/proc.py` published from the engine (F10: `alive`, `watch_parent`), used by `transcribe.py` and `separate.py`; their runs go through `plat` `start_worker` and `infra/workers.py`.
- The Api's queues (`jobs` queue, `_worker`, `_transcriber`, `tq`/`tcond`/`running`, `sep_lock`) are replaced by the job runner; `cancel` calls `jobs.stop`; job rows live in a `jobs` table in library.db (R3 folds it into the migrations).
- Job events (`job`: id, song, step, state, progress, eta_s, tier, run; at most 4 a second per job) beside the 1.10 `song` events; ETAs from each step's usual length (`job_rates` setting); a memory budget per RAM tier for phones (`infra/budget.py`, off on computers).
- Library formats (`app/migrations/`, PRAGMA user_version; 0002 jobs table, 0003 file names relative to the data folder) with a checked copy first; 2.0's data folders (`plat/desktop.py` `home_folder`); `app/libmove.py` copies and checks a 1.10 library (window calls `oldlib_find`/`oldlib_move`, a command line for tests); `fs.writing` for results; `net.check_url`, `fetch_bytes`, `github_asset`, `hf_files` (R3).
- Speech and ONNX models open through the platform layer (`plat/desktop_ml.py`: faster-whisper `Transcriber` in transcribe.py, onnxruntime `OnnxSession` in aligner.py, ocr.py and separate.py) with 1.10's settings unchanged.
- R6: `app/appname.py` is the one place for the name and icon (`build/names.py` feeds NSIS, the Mac bundle and the workflows; `build/checks/name.py` keeps build files free of literal names). Windows installer: own folder and uninstall entry (`INSTALL_SLUG`), library in `%LOCALAPPDATA%\<DATA_ID>`, run by 1.x's updater with `/D=<1.x folder>` it installs beside it; `/MODEL=`. Update feed `update.json` (`app/updatefeed.py`, format 1; `build/release_feed.py`). `build.yml`: test builds as artifacts only; `release.yml`: gated, v2.* tags, draft release. VERSION 2.0.0-dev.

## 1.10.2

**Changed**
- Spacing on Home, Library, Review, Progress and Settings follows the app's spacing steps (no visible change beyond a pixel or two).
- Every page uses the same three text sizes and two weights (title, text, small), so pages look calmer and alike; the review card's word, Stats' per-language numbers and the empty-page pictures stay bigger on purpose.

**Fixed**
- Lyrics read from a video: common misreads are put right (変わリ者 → 変わり者, パカ → バカ, プーツ → ブーツ), and lines that still look misread (ユ44オ) are pointed out before you use them.
- Lyrics from a transcription: one long held sound ("ああ…", "oh…") is no longer cut into two lines.
- Japanese furigana: 正義 on its own is せいぎ (not read as the name まさよし), 一途 is いちず, and 君 after a word like ねえ is きみ (くん stays after a name).
- Progress: the Tricky words card no longer runs past the page's edge when a meaning is long, and on a narrow window each language card's name stays on one line (Known words moves under it).
- Lyrics from a video's subtitles no longer keep the subtitle credit as a sung line ("한글자막 by …", "Subtitles by …", "翻訳：…"); a sung line that starts with "Subscribe" stays.
- Translations: a sentence that runs over several lyric lines now shows its own part on each line, in order, instead of the whole sentence repeated under every line (DeepL, Microsoft and the local AI).
- Karaoke › New playlist: the name can be typed again (only Enter worked).
- Your phone and KM remote with a VPN on the computer: the QR code now shows the computer's Wi-Fi or Ethernet address, not the VPN's (or a virtual adapter's), so the phone can connect. If it still can't, Settings › Your phone lets you try the computer's other addresses, and says how to let a VPN allow the local network.
- Decks: the page shows its shape while it loads, says when it can't load (with Try again), and the empty page has New deck and Import buttons. Decks open with the keyboard (Enter or Space), every button and card shows a focus ring when you use the keyboard, and small buttons are 44 px tall on phones and touch screens. The "Couldn't reach Anki" message is translated.
- Names you give your decks, tags and playlists are no longer translated when the app is in another language ("K-pop words" became "Mots en K-pop").
- Empty pages show Mochi again (the picture's address was wrong).
- Dialogs work with the keyboard: focus moves into them and stays inside, Escape closes them, and focus goes back to the button that opened them. A Delete dialog starts on Cancel, so Enter never deletes by accident. Screen readers announce them as dialogs.
- Menus (⋯ and right-click) work with the keyboard: arrow keys, Home and End, the first letter of an item, Enter, and Escape back to the button.
- Decks: renaming a deck uses the app's own dialog, Enter creates a new deck, an empty or taken name is shown under the field (no more error), the Delete question names the deck, the "Deleting…" message only shows when there are words to remove, a right-click on a deck card opens its menu, and New deck has a ✕. Making a new deck from a song's words uses the app's dialog too.
- Library: when nothing matches, it says which filters are on, with a button to show everything; the search box has a ✕, and Escape clears it.
- What's new no longer appears on a brand-new install; it waits for the next update.
- Readable buttons and tags in every colour theme, light and dark, and with your own colour: text on filled buttons and chips, and coloured tags, now reach 4.5:1 contrast. In light themes the buttons are a slightly deeper shade; in dark themes their text is dark.
- Deleting a deck no longer asks first: it goes at once, with Undo for 8 seconds.
- Keyboard shortcuts everywhere: ? shows the keys of the page you're on (Review, the song page, the video, Sing, the Studio, the clip maker) and the ones that work everywhere; Ctrl+F (⌘F) goes to the page's search box; Ctrl+, (⌘,) opens Settings. Also in Settings › About.
- Library: a Clear filters button shows in the toolbar while filters are on.
- Settings: the "Study" group is now "Review & Anki", so it isn't confused with the Study side of the app.
- One tour: Mochi's tour is gone; the Welcome tour (Settings › About) stays.
- On phones, Mochi's message no longer pops up in a corner at start, where it covered the page.
- Calmer text: two weights everywhere (regular and bold), and the Decks page uses three sizes (title, text, small). Card titles are bold at text size; tags are a little bigger.
- French and Spanish: the same words for the same things everywhere (lyric timing, key, mix, delay, Tidy, the Studio), typographic apostrophes in French, and a few awkward lines reworded.

**Internal**
- The Checks workflow on GitHub installs what the newer tests need (numpy, fsrs, fugashi + UniDic), so they run there too: from 2026-12-10 evening the checks had been failing on GitHub only because `fsrs` was missing.
- Design tokens: contrast-safe colours (accent-fill, on-accent, accent-ink, good/warn/bad-ink) computed by build/tokens.py for every flavour and mode, which fails if one is under 4.5:1; a type scale (fs-xs…fs-xl) and a 4 px space scale (sp-1…sp-8), used across the stylesheets.
- build/checks/test_phone_net.py: which address goes in the phone's QR code, with VPN and virtual adapters (task #64).
- docs/i18n-glossary.md: the French and Spanish terms to keep consistent.
- build/eval/: a lyric-timing test set (spoken and "sung" lines with known word times; espeak-ng only makes the test audio, nothing shipped) and a comparison of timing models (MMS, per-language wav2vec2, Whisper words).

## 1.10.1

**Fixed**
- Making the karaoke version (and the clean voice for lyrics) on computers without an NVIDIA graphics card: it needed over 7 GB of memory just to start, so on many computers it ran out of memory and stopped. It now needs about 1 GB, at the same speed.

**Internal**
- build/checks/test_separate.py: the vocals model loads and runs on the processor under 1.5 GB (from the Tobiume engine 0.2.1).

## 1.10.0

**New**
- KM remote, a karaoke party (Karaoke › Queue › Party): any phone on the same Wi-Fi joins with a QR code (or the address and code typed) and a name tag, sees every song of the library and the queue, adds songs, drags them into a new order or takes them out, and has each song's menu (play next, sing now, the key, add to a playlist), the Sing page's skip button (Skip the intro, Skip to the next line in a long break) while it shows, and its control bar under what's being sung (play or pause, from the start, back and forward, the time, music, guide vocal and speed, the key, the microphone, the lyrics' size), with each song showing who added it. A song the library doesn't have can be found on YouTube from the remote: it's downloaded and made into a karaoke version here, waiting in the queue meanwhile with a bar showing what's being done (the queue moves on to the next song that's ready). Guests only reach the remote, and ending the party signs them all out. The party's QR code stays at the bottom of the Sing page's queue panel, so others can join while singing; during a party, recording and the Studio are off. A note in the top left corner of the computer says who just joined. KM remote has its own logo (Mochi with a remote), and Mochi welcomes guests and brings them the app's messages, like suggesting a YouTube search when a song isn't in the library.
- Studio: each track (and the singer) has a voice chain under FX: presets (Natural, Clear voice, Warm, Bright, Radio), a low cut, three tone bands (warmth, body, air) and Even out (a compressor), before the echo and reverb. Heard as you play and the same in the exported mix. The singer's FX button works again.
- Studio: Export the mix asks how: M4A, MP3 or WAV; loudness as mixed, at streaming level (-14 LUFS) or louder, measured over the whole mix with its peaks kept safe; or each track as its own file (stems, all the same length and starting together, for another music app).
- Studio clips: each clip has its own volume (right-click › Clip volume, shown in its waveform), Even the clip's level (its loudest moment at −3 dB), and Copy / Paste / Duplicate with Ctrl+C, Ctrl+V (at the playhead, on the armed track or the clip's own) and Ctrl+D.
- Studio: save the melody as a MIDI file (the ⬇ in the Notes row), with the song's tempo and time signature, bar 1 on its first downbeat, to carry on in another music app.
- Studio: a loop, to play a part again and again (Loop button or L): Shift-drag on the ruler, or right-click a section or a clip › Loop. It shows on the ruler.
- Studio: tune your singing. Right-click a clip › Tune the pitch: each sung note is pulled towards the melody (or, where there's none, the nearest note of the song's key). Presets Gentle, Natural, Tight and Robot, or set the strength and the speed yourself (slow keeps your slides and vibrato). Only the pitch moves, your voice stays yours; the take itself is kept as sung, and the exported mix has the tuning too.
- A loading screen while Kashimochi starts: Mochi holds up a sign with a little message.
- Studio: loop recording and comping. With the Loop on, recording goes round and round the loop until you stop; every time round you sing right through is kept as a take. Under the track (≡) each take has its own row with its score against the melody: click a part of a take to use it there, or drag across a take to use it for just that stretch (on the grid; Alt for free), with a short crossfade at each cut. All uses one take throughout, ✕ removes a take.
- Studio: the loop plays a run-up before each time round, one bar before the loop's start by default, so there's time to breathe before singing the next take. Right-click the Loop button to choose none, 1, 2 or 4 bars; with Count-in on, the run-up has clicks.
- Studio: volume lines (automation). The new button in a track's head (the music and the singer too) shows a line over the track: click to add a point, drag points to shape how loud the track is over time (on the grid; Alt for free), double-click or right-click a point to remove it. For example the music lower under a verse, or the voice up in the chorus. The exported mix follows the same line.
- Studio: a Takes button lists everything recorded or brought in for the song. Tick several to add them as one track or as a track each (each where it was sung), or to delete them; play one on its own; lock a take so it can't be deleted (also from the karaoke's takes list) until it's unlocked.
- Takes can be renamed (in the Studio's Takes, the pencil or a double-click on the name); the name shows in the karaoke's takes list too, and names the track when added on its own.
- Studio: instrument tracks. Add a track › Instrument track plays the melody on piano (or start an empty one). Each has its sound (Piano, Strings, Synth, Bass) and octave, and the usual volume, pan, effects and volume line; it follows the project's key. Its piano button opens its notes in the piano roll to change them, draw new ones or play them on a MIDI keyboard; the button again goes back to the melody. The exported mix (and stems) include it.
- Studio: the melody is an instrument track like the others now (first among the tracks, muted to begin with: unmute it to hear it on its sound, in the mix and the export too). Every MIDI track has a notes menu (✦): Tidy, save as a MIDI file, and for the melody detect it again from the singer or go back to the detected one; for other tracks use the melody's notes or clear them. Every MIDI track, the melody and each instrument track, opens its piano roll inside itself: all 88 keys of a piano, in a box that scrolls up and down (its height can be dragged), with − and + to make the keys smaller or bigger (Ctrl+wheel over the roll zooms the keys along with the timeline, the note under the pointer staying put). One roll is open at a time.
- Karaoke: save the instrumental with its timed lyrics (the save button › .m4a + .lrc): the music without the singer (in the key you sing it in) and a .lrc file of the same name beside it, each line and each word (each character in Korean, Japanese and Chinese) at the moment it's sung, for other karaoke players.
- Studio: a real reverb. Each track's Reverb now places it in a room: Small room, Hall or Plate (under FX), made from real room responses worked out by the app, instead of a few short repeats. The exported mix uses the same rooms.
- Studio: versions. The Versions button keeps named copies of a project ("Final", "Version for Mum") to try things and switch back; the version you're on keeps your changes as you work, and its name shows under the song's title. The takes and the melody are shared by all versions.
- Studio: the loop's start and end can be dragged on the ruler to make it shorter or longer (on the grid; Alt for free).
- When something fails, Mochi tells you in plain words what happened and what to do, with a button to the right Settings tab or to copy a problem report. Technical details are folded away under Details.
- Anki sync works with Anki closed: かしもち writes to your Anki collection directly (a copy is kept first), and uses AnkiConnect when Anki is open. With several Anki profiles, pick one in Settings › Anki.
- Less delay hearing yourself through a USB microphone (or any microphone through Windows): the microphone and the speakers now run separately, each at its own speed. If you hear crackles, turn off Microphone and speakers apart in the microphone menu. Microphone for かしもち alone now works with more USB microphones.
- Hear yourself through: pick the headphones or speakers you hear yourself on (in the microphone settings). The music, the Studio and previews play there too, so your voice and the music come out together. With Use ASIO on, an audio interface's ASIO output is offered too (the least delay); the music then plays through the same interface's Windows output.
- Measure the delay is also in Settings › Karaoke and microphone (it turns the microphone on for it).
- Narrow windows (under 760 px, like a phone): the page buttons move to a bar at the bottom, the logo and Study / Karaoke to a bar at the top, pages take the full width in one column, sheets rise from the bottom, and filter rows scroll sideways. A first step towards using かしもち on a phone. On a phone: a long press opens a song's menu (like a right-click), singing with the phone on its side fills the screen with the video and lyrics, Review's buttons are two by two, and the Studio isn't offered (it's made for a computer).
- Use かしもち on your phone (Settings › Your phone): on the same Wi-Fi, your phone opens かしもち from this computer, nothing goes through the internet. Turn it on, scan the QR code with the phone (one code per phone, good for 5 minutes), and forget a phone any time. Singing into the phone's own microphone isn't there yet. A phone stays joined when its browser reloads the page differently ("desktop site") or forgets the page's storage. If the QR code can't be read, type the code shown under it on the phone.
- Phones and tablets: bigger touch screens (like a foldable opened, or a tablet) get the touch layout too, so the song's title, the whole player bar, Settings and full screen fit; full screen hides the browser's address bar (Android; on iPhone, Safari doesn't allow it); opening a song played partly before stays on the player.
- Phones: in Settings, the groups stay where they are when tapped, and the open group's sections are on a row of their own, from the left, with less empty space.
- Sing: full screen stays on when the queue moves on to the next song.
- Queue: a song that isn't ready to sing yet shows a bar under it with what's being done (downloading, then making its karaoke version) and how far along it is, in Karaoke › Queue and the Sing page's queue panel.
- Sing: back and forward buttons by the play button: a tap jumps 10 seconds, a long press (or right-click) picks how far, from 5 to 60 seconds.
- iPhone and iPad: a song plays as one file with everything in it, made by the computer the first time (a few seconds), so Safari keeps the picture, the music and the singer together by itself, skipping included: the video with the song (Study), or with the karaoke music and the singer's voice on or off (Karaoke has two modes on an iPhone: the guide vocal is a switch, on or off); videos play inside the page, with the lyrics, instead of in the iPhone's own player. These files are only made for songs played on an iPhone, and kept up to a size you choose (Settings › Your phone; 2 GB to start): past it, the ones played longest ago go.

**Fixed**
- Changing a song's language didn't change its lyrics: they stayed as first written down (a Japanese song sung by a Korean singer kept Korean lyrics, even after Re-analyze). Changing the language now offers to write the lyrics down again in it, and Re-analyze song has a new Lyrics choice that does the same.
- Lyrics written down from the singing no longer get lines nobody sings, which the speech model sometimes "hears" in the music: video sign-offs and subtitle credits such as 歌詞です, ご視聴ありがとうございました, 다음 영상에서 만나요 or "Thanks for watching".
- When the window turned black because RivaTuner Statistics Server (MSI Afterburner's overlay) hooked into it and crashed it, the next start explains what happened and how to keep it out of the window.
- Singing the speech model skipped (fast singing, a quiet first line) is listened to again: once the song has its separated voice, any stretch of singing without a line is cut out, slowed down (same pitch) and written down on its own, then added in place. For lyrics written down from the singing only, never over pasted or edited ones.
- After a song's karaoke version was made again (Re-analyze, start over), the guide voice stayed silent until the app was restarted: the window kept the old file. The karaoke files' addresses now change when they're made again.
- In the Studio, Mochi (sitting at the top left) covered the back button: the back button and the song's title now move right, clear of him.
- The Studio's full-screen button (and F) did nothing: it now makes the window fill the screen; F or Esc leaves, and so does leaving the Studio.
- When Mochi finished his messages while you were in the Studio, he went missing from his spot at the top left until the window was resized. He now finds his spot from any page.
- Studio: the loop goes round without a gap. The music used to restart a moment late each time round; the next time round is now set to start exactly where the last one ends.
- French and Spanish: every line read again. The app now says "tu" / "tú" everywhere (French mixed "vous" in most screens with "tu" in Mochi's messages), and uses the same words throughout (Réglages, l'app, vídeo, menu paths with ›).
- Word meanings in Spanish (and French, Japanese, Korean, Chinese): many more Korean and Chinese words have them, taken from the English Wiktionary's translation tables, where the same meaning is listed in many languages. The app fetches the bigger dictionaries by itself.
- Anki checks are quicker when Anki is closed.
- The microphone stays the same one when ASIO is turned on or off (it's kept by name).
- a rare crash while the window opens (the crash log itself read the other threads as they ran).
- sometimes the microphone opened but sent no sound (Measure the delay then waited 9 s and heard nothing). It's opened again by itself, and Measure says so at once.
- changing a microphone setting (like the output to hear yourself through) restarted the microphone with the previous choice, and two quick changes could lose the first.
- Leaving a song while it plays: when the mini player doesn't take over, the song no longer starts again by itself a moment later (iPhone), and a page left behind no longer reacts to the sound.
- iPhone and iPad: furigana, pinyin and romanization show again over the video (Safari cut them off the lyrics' outline), with the spaces between words kept.

## 1.9.0

**New**
- Mochi, the app's companion: a guided tour of the app after the first setup (the window dims and Mochi explains one part at a time; Next, Back, Skip), and short "What's new" cards after an update. Both again any time from Settings › About.
- Mochi says a few kind words in the bottom-left corner when Kashimochi opens, one message after the other (a click moves on), then goes away: one about studying and one about singing, or both about the side you used most last time (40 messages for now). Settings › About › Mochi's messages: every time, sometimes, or never.
- Mochi moves now: he bounces happily, looks surprised, claps, or holds his message up on a sign, then speaks in a manga speech balloon, then hops off and settles where the logo is at the top left, breathing and blinking (click him for a happy bounce). Only when his messages are on (with Sometimes, only on the days he shows up).
- The app's name is written in hiragana everywhere in the app now: かしもち (the window title, the top left, Settings and messages).
- Spotify links: paste a public Spotify playlist, album or song (Add a song or Batch links). Each song is matched to its YouTube video (the official audio when there is one), shown under it so you can untick a wrong match, and keeps Spotify's title and artist. Spotify shares the first 100 songs of a playlist; no Spotify account or key needed.
- The Processing box (songs being made) shows on the Sing page too, and folds with the − in its corner (+ to open it again); it stays the way you left it.
- Find the music video (right-click a song, or its ⋯ menu): for a song whose video is only its cover art, a lyric video or nothing, pick its music video from YouTube. It plays under the song, lined up with the song's sound by Kashimochi; when the video adds scenes or pauses, the picture skips them to stay with the music. A video whose sound doesn't match the song isn't used.
- Scroll bars stay inside their box everywhere (popups, lists, pages), clear of the rounded corners.
- Song details has the song's language, to fix it when it wasn't recognised. Besides the studied languages, a song can be in Spanish, Portuguese, French, Italian, German, Russian, Thai, Vietnamese, Indonesian, Tagalog, Hindi, Arabic or Turkish: lyrics and karaoke only for now (no word cards), transcribed in that language.
- A song's menu is the same from its card and from inside the song, in both modes: Find the music video, Review the song, Analyze the words again and the rest are in both places, and the singing screen has a ⋯ menu like its card on the Sing page.
- The practice tools (Practise a part, the A–B loop on the singing screen) are now in the Practice tab only: a song opened from Sing is just for singing. The Practice tab lists every tool under "What can you do here?" (a + in its corner opens it, − closes it).
- Practice: Line drill (each line a few times, 2, 3 or 5, then the next one).
- Practice: Fade the singer out (the singer gets quieter each time round, until you sing alone).
- A–B loop on the song page, the video page and (from the Practice tab) the singing screen: press for A, again for B, and the part plays again and again (shown as a band on the progress bar); press once more to stop.
- Practice: Start slow, speed up (from 70 % speed, 10 % faster each time round, up to normal speed; the pitch stays).

**Fixed**
- An English song (or video clip) no longer gets its own English subtitles as a "translation" (English into English): English subtitles are only kept as the translation of a song in another language, and nothing is translated into a song's own language. English songs translated that way before no longer show it.
- Lyrics of a song in a language the app doesn't study yet (a Spanish song) didn't show at all; they show now, and light up word by word in karaoke.
- A small dark pill at the top middle of the singing screen (the practice indicator, empty and meant to be hidden) is gone.

## 1.8.1

**Improved**
- Studio projects have a ⋯ menu and a right-click menu: open the project, sing, study the song, or delete the project (your takes and mixes stay).
- The app's own microphone runs on its own, at a higher priority, so the rest of the app (downloads, translations) can't make you hear yourself late or crackle.
- Microphone menu: Measure the delay. Half a second after pressing it (with hearing yourself paused, so the speakers don't feed back), three loud clicks go out of the speakers and the microphone times each one coming back; you get their average. The delays are written to the log too.
- Takes recorded with the app's microphone sit on the music: Measure the delay also plays three clicks the way the music is played and times them through the microphone; takes are moved earlier by that, per microphone, plus the moment Studio waits before playing (before, only the sound card's own estimate was used, and takes came out late).
- Settings › Karaoke and microphone: a note when ASIO is on but no ASIO driver is installed, and "Microphone for Kashimochi alone" (Windows exclusive mode) for less delay when hearing yourself through a USB microphone.

**Fixed**
- Popups and menus always open inside the window: Studio's Hear yourself panel opened upward and was cut off at the top. A popup without room above its button now opens below it, moves in from the sides, and scrolls if it's taller than the window.
- Deleting a song, starting a song over or deleting a deck no longer stays half-done if Kashimochi closes or the PC turns off midway: it's finished the next time the app starts. Files Windows still holds are deleted at the next start (a song downloaded again under the same name is kept).
- In dark mode, notices at the bottom of the window (like "Translating…") were white text on a light background.
- Review the song: the "local AI is reading the song" note sat at the bottom of the window instead of in the page.

**Internal**
- Phase F: the microphone's callback in app/audio_worker.py (its own process, shared-memory rings; decision 0006).
- Phase E cleanup: an unused API call (set_translation), unused functions and settings constants, and 25 translation keys no longer used (Jellyfin, old wordings) removed. build/checks/i18n_unused.py reports keys that may be unused.
- Phase D: every file delete, move and rename goes through app/infra/fs.py (retries, a queue for the next start); song and deck deletes and starting over are journalled (app/infra/ops.py). build/checks/test_infra.py and imports.py added to the checks.
- Phase C started: settings, backup, storage and support moved out of server.py into app/features/ (each with a manifest); events and user errors in app/infra/; the version in app/version.py; lyrics fonts in app/lyric_fonts.py.
- The library (songs, tags, playlists, open, edit, delete, reset) moved to app/features/library; line and word timing helpers to app/core/timing.py.
- Decks and cards (with .apkg files) moved to app/features/decks, AnkiConnect to app/features/anki.
- Card review and stats moved to app/features/review; words, meanings and Review the song to app/features/study.
- Karaoke (keys, sync, instrumental and karaoke video) moved to app/features/karaoke; microphone and takes to app/features/sing.
- The studio moved to app/features/studio; finding, editing and timing lyrics to app/features/lyrics.
- Videos and study clips moved to app/features/video; translations and the local AI to app/features/translation; the build flavour to paths.py.
- Models, updates and yt-dlp moved to app/features/models (download sources in models/downloads.py); extra dictionaries to app/features/dictionaries.
- The job queue and workers moved to app/features/processing (precise timing in processing/align.py): server.py is down to the HTTP server and start-up (446 lines).
- app.js split into app/web/pages/ (one file per page) and app/web/parts/, with start-up in start.js, loaded last; the checks lint the scripts in index.html's order.
- sing.js, studio.js and video.js split into app/web/pages/; app.css into app.css, css/pages.css and css/touches.css. No file is over 600 lines now.
- The colours, shapes and fonts come from one file, app/web/tokens/tokens.json (build/tokens.py writes what the window loads).
- A component gallery (app/web/gallery.html), screenshotted by CI in every flavour, light and dark; docs/DESIGN.md.
- A product rules check (no tracking; features released free stay free: docs/released-free.txt).
- Guard rails in the checks: the largest files can't grow, and no new direct file deletes or raw colours (build/checks/ratchet.py).
- docs/ARCHITECTURE.md and the first decision records (docs/decisions/).

## 1.8.0

**Review the song** (new)
- After singing (or from a song's ⋯ menu): what the song is about, the lines that carry it, and the words that matter most to it, ready to hear, look up and turn into cards.
- The key lines and words are found from the song itself: its chorus, its title, its stand-out words. With the local AI set up, it also explains the song's meaning and why each line matters (in the language you learn from).
- For videos and clips it's "Review the video", with their spoken lines.

**Translations**
- A "Translate" button on each song: pick one or several languages at once (the language you learn from is ticked to start with); only the services you've set up are offered.
- Show up to two translations at once, under each lyric line and on the video, from the chip next to it.
- The local AI now works out where each sentence starts and ends before translating: a sentence sung over several lines, cut short or inverted reads as one natural sentence across its lines. The whole song is sent at once, in order. To redo a song's translation: ⋯ › Re-analyze song › Translation.

**Library**
- A "Processing" panel at the top of the Library shows the songs and clips being made, with their step and progress (and a button to stop each one), whatever the filters.

**Fixed**
- The karaoke sync no longer changes by itself: it stays at 0.0 s unless you move it (the automatic sync is removed, and songs it had shifted are back to 0.0 s).
- The experimental natural guide voice of 1.7 (hidden, off) is removed with its model: other keys keep the singer's own voice, pitch-shifted, as before.
- Starting a song over (Re-analyze › Everything) while its video was open could stop half-way on Windows, leaving the song without its sound (it then vanished from Karaoke). The player now lets go of the song first, files still in use are deleted a moment later, and songs left without their sound start over by themselves.
- Precise lyric timing gave up on long lines (more than about 60 letters of pronunciation): they kept the rougher timing. They're aligned now.
- Back from a song opened from its review goes to where you came from (the Library…), not to the review again.

**Look**
- A new icon for Practice (it looked like a player's repeat button).

## 1.7.1

**Opening on Windows**
- Opening Kashimochi again while it's already open brings its window forward instead of starting a second copy; a copy left running without a window is closed first.
- If the last start didn't end normally, Kashimochi opens in safe display mode (without the graphics card), which fixes most windows that stay blank or close by themselves.
- If the window still can't show the app, Kashimochi opens in your web browser instead.
- No more PowerShell at start-up (some antivirus programs blocked it).
- More details in the log (log.txt) when something goes wrong, to help find the cause.

## 1.7.0

**Learn from any language**
- Settings › Your languages (and the first-run setup): pick the language you learn from (English, French, Spanish, Japanese, Korean, Chinese Simplified or Traditional) apart from the app's language, and the languages you're learning.
- Translations of the lyrics go into the language you learn from, with DeepL, Microsoft or the local AI (English stays one click away on each song).
- Home, the Library ("My languages") and new songs start with the languages you're learning; Review can show one language at a time.
- Word meanings in the language you learn from: dictionaries from JMdict and Wiktionary (French, Spanish, Japanese, Korean, Chinese; a few MB, downloaded when you pick the language), and where a word isn't in them, its English meanings translated by your translation service and kept (marked as translated). New cards use them.
- Changing the language you learn from offers copies of your decks with the meanings in the new language; your decks stay as they are.

**English songs** (and the alphabet)
- English is now a study language, like Korean, Japanese and Chinese: songs in English are recognised, their lyrics are split into words you can click, look up and turn into cards, with stand-out words, the karaoke fill, translations and its own look and speed.
- Words are taken back to their dictionary form (dreams → dream, ran → run, lovin' → love), and sung contractions are explained on the card (gonna = going to, don't = do + not, she's = she + is).
- The dictionary is Open English WordNet, with definitions in English, plus the small words of every line.
- The karaoke fill and the Studio's notes follow English syllables (dream·ing, beau·ti·ful), not letters.

**Precise lyric timing**
- Once a song has its karaoke version, a forced-alignment model (Meta's MMS aligner, about 355 MB, downloaded the first time) places each syllable of the lyrics where it's sung in the singer's voice, using their pronunciation (rōmaji, Korean romanization, pinyin, English letters). It runs in the background; songs that already have a karaoke version get it the next time they're opened to sing.
- Lines it isn't sure about keep the timing worked out from the transcription; a line moved by hand in the Studio takes its timing with it. Re-analyze song › Lyric timing aligns again. It can be turned off in Settings › Transcription.

**The local AI, built in**
- Translations with the local AI no longer need Ollama installed separately: one button (in the setup, or Settings › Translations) downloads the AI engine (Ollama, about 1.7 GB on Windows) and the translation model into Kashimochi's own folder, in the background while you use the app. It starts when translations need it and stops when Kashimochi closes.
- An Ollama you installed yourself still works (it's used when there's no built-in one), and the built-in one uses its own port and models, so the two don't get in each other's way.
- Settings › Translations shows which one is used, and can remove the built-in one.

**Readings, where they belong**
- Korean: romanization now sits above the words, like furigana.
- Japanese: furigana or rōmaji above the words; with both on, furigana above and rōmaji under the line (as before).
- Chinese: pinyin only (no separate romanization line).

**Your lyrics, your way** (Settings › Lyrics look, or the lyrics button by the player)
- **Two looks**: one for Study (song pages and clips), one for Karaoke (the singing screen), each set on its own. Settings › Lyrics look shows a sample line playing as it would in the player while you change it, in Korean, Japanese or Chinese; the font and colours moved there too (the former Lyrics font in Settings › Video is now the Study look's font). Each language has its own fonts (Japanese 13, Korean 12, Chinese 9, English 10: bold, rounded, serif, brush, handwritten, pop, pixel…), from Google Fonts (free, OFL), downloaded the first time you pick one; the computer's own font and its bold one are there too. The font you pick for a language stays when you switch looks' other settings.
- The Lyrics switch is gone (the lyrics always show; Practice can hide words).
- In the player's menu, a size shows only for what's on (lyrics, furigana or pinyin, romanization, translation), and all sizes use the same scale.
- **What's shown**, in one menu: the lyrics, furigana or pinyin, romanization, and now the **translation** under each karaoke line (or only the translation, with the lyrics off).
- **Karaoke styles**: outline fills, words fill, and two new ones: **whole word** (each word lights up as it starts) and **bouncing dot** (a dot hops over the syllables, waiting on the next one in pauses). The style is set in the Karaoke look; Study lyrics get a plain outline, as thick as the Outline slider.
- **Outline** and **shadow** strength.
- **Sizes** of their own for the lyrics, the furigana or pinyin, the romanization and the translation.
- **Dim the video**, so the lyrics stand out.
- **Saved looks**: save a whole look under a name and switch in one click, separately for Study and Karaoke; **Default** puts a look back as it came. "Study" (everything shown, the video dimmed) and "Sing-along" (lyrics and furigana, outlined words) are there to start with; change them, add your own, right-click to delete.

**Tags**: right-click a tag in the Library to rename or remove it; the counts update as soon as you tag a song.

**About**: the downloader (yt-dlp) says when it's up to date, and shows Update only when a newer version is out.

**Jellyfin removed**: clips are cut from links or files on your computer.

**Settings, tidied**: the side menu has five groups (Appearance, Lyrics & languages, Audio and video, Study, App), each opening into its sections.

**Speed per language** (Settings › Lyrics): songs and clips in a language start at the speed you set for it (95 % to 70 %, keeping the key).

**The app in your language**: the Korean, Japanese and Chinese wording was reviewed line by line, for words that read naturally and the same word for the same thing everywhere. Decks are now word books (단어장, 単語帳, 单词本, 單字本), and the Japanese karaoke queue is the 予約 list.

**Fixes**
- On a Mac, if the window can't open, an alert now says why (and the log has the details), instead of the app closing without a word.
- Deleting a large deck no longer slows the app down: it's deleted in the background, a few hundred words at a time, and its card on the Decks page shows the progress until it's gone.
- Large decks are faster to open, count and review (the library now has lookups by deck, word and card).

## 1.6.0

**A mochi look**
- The whole app is softer, rounder and brighter, with a rounded font (M PLUS Rounded 1c) and squishy buttons; a little mochi keeps you company on empty pages.
- **Flavours** (Settings › Look): Sakura, Matcha, Yuzu, Ube, Sora and Kinako, each in light or **Kurogoma** (dark). Or pick your own colour, and set how round the corners are.

**The Studio, grown up**
- **Tempo and key**: the Studio works out the song's tempo, beats and key. Type the tempo or tap it if it's off.
- **Grid**: beats and bars on the timeline, like a music app; moving things snaps to the beat.
- **Sections**: mark Intro, Verse 1, Pre-chorus, Chorus… (or your own names); rename, move or delete them.
- **Outro**: set where the song really ends. The lyrics fade and "Up next" shows from there.
- **Fix the lyrics' timing**: drag a line or its edges on the grid; double-click to change its words.
- **Notes and scoring**: the melody shows as notes; score a take to see your voice over it and how many notes you hit.

**Better timing from the start**
- Each sung syllable now starts on a note of the singer's own melody (heard in the separated voice): on a test, the karaoke fill moved from about 60 ms off to about 15 ms.
- As soon as a song's karaoke version is made, its tempo, beats, tempo changes and key are worked out too, so the Studio's grid and tidy melody are ready when you open it.

**Singing screen**
- At the start of a song the lyrics no longer flash up and fade away: they come in shortly before the first line is sung.
- Everything about recording is in one menu next to the microphone: record a take, pitch lane, hear yourself, takes and Studio. It turns red while recording.
- **Speed** (in the Mix menu): slow a song down to practise without changing its key. Takes are recorded at normal speed.

**Lyrics from the video's picture**
- Many videos show the lyrics on screen. Lyrics › **From the video's text** reads them, in the song's own script (romanisation and translations on screen are left out), with the time each line appears; then the timing is fitted to the singing when the transcription matches.
- The text reader (PaddleOCR's models, about 30 MB) is downloaded the first time.

**Practice (Karaoke)**
- A new **Practice** button (T) on the singing screen:
  - **Loop** a part: a Studio section (Verse 1, Chorus…), a few lines, or the line you're on. With the pitch lane on, each pass gets a score.
  - **Listen, then sing**: each line plays with the singer, then again for you to sing.
  - **The words**: show them all, blur some (Hints), blank some (Gaps), or hide them all (From memory); each word shows as it's sung.
  - Slower speed without changing the key, and the guide vocal turned up while practising.

**Older Macs**
- Two more Mac downloads: **Kashimochi-mac-legacy.dmg** for Apple Silicon Macs on macOS 12 or 13, and **Kashimochi-mac-intel.dmg** for Intel Macs (macOS 12 or later). Each one updates itself from its own download.
- **Kashimochi-mac.dmg** now says what it really needs: macOS 14 or later.

**Studio, round two**
- **Record in the Studio**: a click on every beat (K) and a one-bar count-in; a section's menu has **Record this section** (it stops at the section's end).
- **Edit takes**: split at the playhead (S) or where you right-click, fade in and out from a clip's top corners, duplicate, delete; moving and trimming snap to the grid (hold Alt for free moves); **undo and redo** (Ctrl+Z, Ctrl+Shift+Z); zoom further, also with Ctrl+wheel.
- **Mixer**: each lane has **echo** and **reverb** (FX), heard while playing and the same in the exported mix.
- **Word timing**: a Words row shows when each word is sung; drag a word or its edges to fix the karaoke fill. Right-click a line to go back to automatic timing.
- **Melody editor**: a piano roll with a keyboard to click; move, re-pitch, lengthen, add and delete notes; **Hear** plays the melody on a piano; a **MIDI keyboard** plays along and, with MIDI notes on, adds what you play to the melody. You can always go back to the detected melody.

**Studio: the grid and the melody in time**
- **Time signature** (4/4, 3/4, 2/4, 5/4, 6/8, 12/8, 7/8) and **grid** (1/4, 1/8, 1/16, 1/32, 1/8 and 1/16 triplets), with **swing**. Bars, beats and grid steps show on the timeline; notes, clips and lines snap to the grid (sections and the outro to beats).
- **Bar 1 here** puts the first downbeat where it belongs; **tempo changes** can be added, moved to a new BPM or deleted, and **Detect** now finds where a song speeds up or slows down. The beat detection itself is more precise over a whole song.
- **Bars on the ruler**: count in bars instead of minutes and seconds.
- **Follow the melody** (on by default, with **Keep in the key**): notes that don't fit the line around them come back into it: octave slips, short spikes and leaps that come straight back, grace notes folded into their note, stray off-beat starts moved to the beat, breaths and clicks in rests removed, small gaps closed. On a test melody sung with vibrato, scoops, late entries and cracks, 14 of 15 notes came out right (8 with the grid alone).
- The singing screen's pitch lane and score now use the same melody as the Studio (tidied, or as you fixed it).
- **A tidy melody**: the notes heard in the voice are turned into whole notes on the grid (all the way, or partway with the strength slider), blips removed, octave slips fixed, a note per sung syllable, and optionally kept in the song's key.

**New Karaoke tabs**
- **Practice**: its own tab. Pick a song (the ones you practised lately come first, with the part and your best score) and it opens ready to practise.
- **Studio**: its own tab, with your projects, the songs ready for a new one, and **My takes** (moved here from the side bar).

**Studio, round three**
- **Full screen**: the Studio takes the whole window (the side bar hides while you're in it); the expand button (or F) goes full screen.
- **The singer's voice** as a track of its own (muted at first): bring it in under your takes, with its volume, pan and effects.
- **Tracks**: add empty tracks to record into (● on a track: recordings go there), or **import an audio file** (an instrument, a backing vocal…) at the playhead, kept in stereo. Rename tracks, give them a **colour**, delete them.
- **Master**: one volume for the whole mix, a **limiter**, and a level meter; the exported mix uses the same.
- **Preview** (V): a small window with the song's video (or its cover) and the karaoke lyrics, following the Studio's playhead, to check the timing while you fix it. Drag it by its bar, resize it from its corner.
- **Resizable rows**: drag the bottom edge of any row (sections, lyrics, words, the notes, every track) to make it taller or shorter; on the piano roll it sets the size of the keys. Double-click the edge for the usual size.
- The pointer shows what a press will do on the piano roll: move a note, lengthen it, or draw a selection.
- The Studio is much lighter on long songs: waveforms are only drawn around what's on screen (more as you scroll), and changing notes redraws only the melody, not every track.
- Waveforms stay drawn at every zoom (they disappeared on long tracks zoomed in), with more detail when zoomed in.
- **Undo and redo** (Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z) now also cover the lyrics: lines moved or stretched, words re-timed, a line's words changed.
- **Detect again** (↻ by the notes): the melody is heard again in the singer's voice, and the key worked out again; undo brings back what you had.
- **Melody editor**: drag across the roll to pick several notes (Shift adds), then move, re-pitch or lengthen them all at once; Delete, arrow keys (a semitone, Shift an octave; a grid step left or right), Ctrl+A and Ctrl+D (copy) work on them too.

**Anki**
- Decks (.apkg) are now read with Anki's own engine: files from any Anki version, with their media, without the "export again with 'Support older Anki versions'" step.
- Exported decks keep your progress: cards you've already reviewed here arrive in Anki as review cards with their FSRS memory and next date (instead of as new cards); suspended cards stay suspended.
- Anki sync uses the new name: decks go under "Kashimochi::" (decks synced before are moved there with their cards and reviews, and the empty "Lyricards" deck removed), new notes are tagged "kashimochi", and new collections get a "Kashimochi" note type.
- Bring words from Anki: you now choose between "Copy into a deck here" and "Mark as known only" (nothing is picked for you).

**Re-analyze song** (was Start over)
- Opens a window to choose what to make again: lyric timing, melody/tempo/key, words, translation, karaoke version, or everything (the former Start over).

**Fixes**
- Back to the song from the mini player opens at once (from what's already loaded).
- "Add to a playlist" menu item: no more "…".

## 1.5.0

**Lyricards is now Kashimochi** かしもち — *Lyrics that stick. Learn the words, sing the song.*
- A new name and a new icon: a mochi with かしもち written on it. Your songs, decks, settings and Anki decks stay as they are, and updating keeps the app where it's installed.

**A Karaoke section**
- The app now has two sections, switched at the top of the side bar: **Study** (everything from before) and **Karaoke**. Each remembers where you were.
- The first time it opens, Kashimochi asks whether you'd like to sing or study first.
- **Sing** lists your songs with filters by language, tag and artist, sorted by recently added, recently sung, most sung or A–Z; **Surprise me** picks a song for you. A song without a karaoke version has a **Make the karaoke version** button on its card, which shows the progress and turns to Ready to sing by itself. Songs added from the Karaoke section show up at once and get their karaoke version automatically.
- The **singing screen** keeps only what's needed to sing: big two-line lyrics over the video (or the cover), music and guide vocal volume, key, lyrics size and full screen; the lyrics menu has their position, background and karaoke sync. Press ? for the keyboard shortcuts.
- **Playlists**: make them (or add a song from its menu), reorder them, and sing a whole playlist in order or shuffled.
- **Queue**: add songs (or play one next) from their menu; when a song ends, the next one starts after a short countdown, with the next song shown on the title card. During a song's ending a small **Up next** card appears (hover it for the song, its cover and buttons); the last 10 seconds count down, and the next song starts 1 second after the end (adjustable in Settings). When a song ends you can also sing it again or **learn its words** in Study.
- **Song names**: a song's title and artist in the alphabet and, optionally, in its native script (kana and kanji, Chinese characters, hangul); **Write in the alphabet** turns the native names into the alphabet for you. Settings › Look › Song names shows both, or only one, on the cards.
- **Queue panel** while you sing (Q or the queue button): search your songs and suggestions to add at the end or to play next, the next songs in order (or all of them), drag to reorder, skip to the next song, and a right-click menu per song: play next, sing now, set its key ahead of time, add to a playlist, remove.
- **Tags** replace genres in a song's details (song menu › Edit the details): add as many as you like (a genre, an album, a drama, a mood…), picked from the ones you already use or new, and search or filter by them in the Library and in Karaoke. A tag can be deleted from every song right from the suggestions. The genre is still looked up in Apple's music catalog when a song is added (and for older songs with **Find missing genres**), and added as a tag.

**Mini player**
- Leaving a song (Study) or the singing screen while it plays keeps it playing in a small player in a corner: the video or cover with the line being sung, play/pause, a progress bar, back to the song, close. Drag it anywhere and resize it from its top-left corner; it remembers where you put it.

**Karaoke versions**
- Kashimochi takes the singer's voice out and keeps the music, once per song. In Study, songs have a third choice next to Video and Audio: **Karaoke**; switching between them never stops the song. (It replaces the Karaoke lyrics button on the video player and the Karaoke choice for on-screen lyrics in Settings.)
- **Guide vocal**: keep some of the singer's voice (0–100%) while learning a song.
- **Key**: sing up to 6 semitones higher or lower. The keys around the one you use are prepared ahead, so changing key is almost instant.
- **Automatic timing**: once the karaoke version is made, each word is timed again on the clean, separated voice, and the fill is lined up with the singing by itself (a sync you set yourself is kept).

**While you sing**
- **Karaoke lyrics look like a karaoke box's**: a bold font and an outline that fills with colour as the words are sung, inside stays white. Settings › Video has their own font (apart from the Study lyrics font), the style (outline fills, or words fill) and the colours (fill, before, outline).
- The title and artist show at the start. The lyrics appear 5 seconds before the singing starts (and again after a long break), with three dots counting down the last 3 seconds; during long breaks a bar shows the time left, and a long intro or break can be skipped (button or S). After the last line, the lyrics fade away for the outro.
- **Pitch** (P): with the microphone on, the singer's melody scrolls as notes and a dot shows where your voice is; the notes you hit light up. Any octave counts.

**Microphone, takes and Studio**
- **Kashimochi's own microphone**: your voice comes straight from the sound card, with much less delay when you hear yourself (with echo), and only the input you sing into: with an audio interface, pick its Input 1, 2… and the sound it sends back from the computer stays out. On Windows, interfaces with an ASIO driver can use it for the least delay. The window's microphone is still there as an option.
- **Takes** (R): your voice with its echo, mixed with the music in the key you sang in. If the microphone also picked up the music, the app tells you how to avoid it.
- **Studio**: layer takes over the music for ad-libs and harmonies, with volume, pan, mute and solo per layer, dragging and trimming on a timeline with waveforms and lyrics; record new layers over the others and export the mix.
- **My takes**: all your takes and Studio mixes, to listen to, save a copy, show in their folder or delete.

**Saving**
- From the singing screen: the **instrumental** (.m4a, in the key you sing it in), or a **karaoke video** (.mp4): the song's video, or its cover, with the music and the lyrics filling as they're sung. Saved to the export folder (Downloads unless set in Settings).

**Settings**
- Settings are now a side menu, one part at a time, with a back arrow. A new **Karaoke and microphone** part picks the microphone and its input, tests it, and sets hearing yourself, echo and volume.
- On Windows, the app no longer asks for the microphone each time it opens.
- **Storage** shows what the app keeps on disk (songs' sound, videos, karaoke versions, prepared keys, separated voices, takes, models) and frees space: remove prepared keys, separated voices, or karaoke versions of songs not sung in 60 days.
- **Backup**: one file with your songs list, lyrics, decks and cards, playlists, settings, covers and takes (optionally the songs' sound and videos too). **Restore** puts a backup in place the next time the app opens, and keeps the library you had aside.

**Library**
- **Start over** (song menu): makes a song again as if it had just been added (sound, video, lyrics, timings, translations, karaoke version). Your cards, takes and playlists stay.

**Fixes**
- A karaoke version could stay stuck on "Making": voice separations now run one at a time, one that stops responding is stopped with a message (so it can be tried again), one asked for while its song is still being made starts right after, and one that was under way when Kashimochi closed starts again when it opens.
- The "Get Ollama" button in the first-run setup works again.

## 1.4.0

*If you have 1.3.0 or older, download and install this version below (your songs and decks stay). From 1.4.0 on, updates install from inside the app.*

**Updates inside the app**
- When a new version is out, Lyricards shows what's new and offers **Download and install**. It downloads the update, closes, installs it and opens again. Your songs, decks and settings stay.
- Updating on Windows keeps your app language and speech model.

**Cards: the word as it is in the lyrics**
- Korean and Japanese cards, the stand-out words list and the word window now show the word as it appears in the song (떨림, 만날, 探してる, 美しかった) with its dictionary form (떨리다, 만나다, 探す, 美しい) and its type: noun, verb, adjective, adverb… plus how it's used when that helps (noun form, past, negative…).
- Contractions are explained. Korean: 날 = 나 + 를, 난 = 나 + 는, 내 = 나 + 의, 그건 = 그거 + 는. Japanese: 忘れちゃう = 忘れてしまう, 探してる = 探している, 行かなきゃ = 行かなければ, 見りゃ = 見れば. Chinese: 俩 = 两个, 啥 = 什么.
- Review one kind of word at a time: Nouns, Verbs, Adjectives, Adverbs, Other words or Sentences, next to the deck choice. Decks can be filtered the same way.
- Cards you already have can be updated to the new format from the Decks page, with a preview first. After updating, **Revert** puts them back as they were, **Save** keeps the new format. Your progress on each card doesn't change.

**Review**
- Fill-in-the-lyric cards now give four words to choose from. Pick one: the right answer turns green, a wrong pick red, and the matching rating button is highlighted. Keys 1–4 pick too.

**Library**
- Right-click a song or clip, or press its ⋯ button, for the same menu as on its page: edit, transcribe again, download the video, tags, delete and more.

**Translations explained**
- The first-run tour and Settings now explain the three translation services side by side: what each costs, how much is free (DeepL: 1,000,000 characters in total for new accounts; Microsoft: 2 million characters a month), when they become paid, and how to get a key, with links.
- DeepL now shows how many characters you've used so far.

**Fixes**
- Japanese: readings now follow how words are usually sung — 私 is わたし (not わたくし), 明日 あした, 何を なにを, 僕等 ぼくら, 君の側 そば — and particles are romanized as said (は → wa). Your Japanese songs are updated automatically.
- Review: cards could show a different lyric line than the one they were made from (when a song's lyrics had been redone since), so the word wasn't in the line and fill-in cards had no blank. Cards now always show their own line.
- Mac: after picking English in the first-run tour, some buttons stayed in another language. Changing the app language in the tour now switches everything at once.
