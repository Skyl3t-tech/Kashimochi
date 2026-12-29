# Changelog

The text under each version is what goes in the GitHub release notes, and what the app shows in its update window.

Each change adds its line under **Unreleased** in the same commit, in the words a user would use. At release, the heading becomes the version number. Lines under **Internal** stay out of the release notes.

## 0.5.2

**New look**
- The Tobiume look (cream paper, plum red and ink) is the default. The other flavours are one click away in Settings › Appearance.
- Song cards keep their length, language and "ready to sing" tag on one line at the bottom, in any window size.
- Today's review on Home also shows the cards coming up and how well you remember them.

**Fixed**
- Karaoke sync moves the lyrics up to 5 minutes either way. Or press the line you hear, and all the lyrics move to it.
- Lyrics timed for another recording of a song (a video with a longer intro, for example) are moved into place as a whole.
- The mini player opens the song again from Settings, and after leaving Settings.
- The mini player always stays inside the window, also when it was left on the far side of a larger one.
- Songs, the library and the app itself open much faster, most of all from a hard disk. A page that still takes a moment shows Mochi with a "Loading" sign.
- Problem reports open at once, and can be sent by email.
- Review's answer buttons are always in view, and playlists fit a phone's screen.
- Adding cards with no meaning asks first.
- Messages with a button go away when you change page, and stay for 6 seconds.
- Mac: a guide vocal level that couldn't be made says so, and is tried again.
- Texts that were still in English are translated, and buttons and sliders have names for screen readers.

**Internal**
- The data folder and the saved keys carry the app's present name; 0.5.1's are renamed at the first start (app/homemove.py).
- App basics 0.2.0 (MIT) does the file handling, plain errors and problem reports, unchanged from the library (tests/test_app_basics.py).
- A song's words are looked up all at once and kept in memory (Language.facts); the dictionaries are read ahead after the start (infra/warm.py); the start loads no tokenizer.
- A song that takes over 2 s to open says in the log which step took the time.

## 0.5.1

- Mac: the singer's voice plays again in songs that have a karaoke version, and the guide vocal works.

**Internal**
- A test plays a song in the app's window on GitHub's Macs (build/mac_playback_test.py), on fix/mac-* and test/mac-* branches.

## 0.5.0

The first release of Kashimochi: a free app for learning Korean, Japanese, Chinese and English from the songs you love, on Windows, Mac and Android.

**Study**
- Add songs from a link or your own files, and watch a folder for new ones.
- The app finds the lyrics or writes them down on your device, and times them to the song.
- Read along with furigana, rōmaji, romanization or pinyin.
- Click a word for its meaning, hear it spoken, and turn it into a review card.
- Translate offline with the built-in translator, or use your own DeepL or Microsoft key.
- Practise a part on a loop, slower if you like, with a metronome.
- Review with spaced repetition, or export your cards to Anki.

**Sing**
- Karaoke with the singer's voice taken out, lyrics that fill as they're sung, key change and a guide vocal.
- Parties: friends add songs to the queue from their phones.
- Studio: record takes, layer them and mix them.

**Good to know**
- A short tutorial walks you through your first song.
- The app is available in English, French, Spanish, Japanese, Korean and Chinese.
- On Android, some features are still for computers only, and the app tells you which.
- Your songs and decks can be sent from the computer to the phone app over your own Wi-Fi.
