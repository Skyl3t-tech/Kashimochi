# Changelog

The text under each version is what goes in the GitHub release notes, and what the app shows in its update window.

## Next version (not released yet)

**Karaoke**
- The app now has two sections, switched at the top of the side bar: **Study** (everything from before) and **Karaoke**. Karaoke lists your songs ready to sing and opens them in a simple singing screen: big two-line lyrics over the video (or the cover), guide vocal, key, lyrics size and full screen — no word cards or translations to get in the way. Each section remembers where you were.
- In the Sing list, a song without a karaoke version has a **Make the karaoke version** button right on its card; the card shows the progress and turns to Ready to sing by itself when done.
- A song added from the Karaoke section shows up in the Sing list at once with its progress, and its karaoke version is made automatically once its lyrics are ready.
- When singing: the song's title and artist show at the start; during music without singing, a bar shows the time left and the next line is already on screen; three dots count down the last 3 seconds before singing starts again; a long intro or break can be skipped (button or S). The lyrics appear 5 seconds before the singing starts, and again 5 seconds before it comes back after a long break.
- **Microphone and takes** when singing: turn the mic on (M) to see your level; hear yourself with echo (with headphones), set the echo, the mic volume and which microphone. Record a take (R): your voice with its echo is mixed with the music, in the key you sang in. Takes are listed per song, to listen to, show in their folder or delete.
- **Pitch and score** (P): with the microphone on, the singer's melody scrolls as notes at the top of the screen and a dot shows where your voice is; the notes you hit light up. Any octave counts, so anyone can sing along with any singer. At the end of the song you get your score (the share of the melody sung in tune) and your best for that song.
- **Queue**: add songs to the queue (or to play next) from their menu in Sing; the Queue page sets the order. When a song ends, the next one starts after a short countdown, and "Up next" shows while you sing.
- **Save** from the singing screen: the instrumental (in the key you sing it in) as .m4a, or a **karaoke video** (.mp4): the song's video, or its cover, with the music and the lyrics filling as they're sung. Saved to the export folder (Downloads unless set in Settings).
- **Filters** in Sing: language, genre and artist. Songs get a **genre** (looked up in Apple's music catalog when a song is added; a button finds the missing ones), and every song's title, artist and genre can be edited (song menu › Edit the details).
- **Playlists**: make playlists (or add a song to one from its menu), reorder them, and sing a whole playlist in order or shuffled.
- **My takes**: all your takes and Studio mixes, to listen to, save a copy, show in their folder or delete.
- **Lyricards' own microphone**: the app now takes your voice straight from the sound card instead of through the window: much less delay when you hear yourself, and only the input you sing into (with an audio interface, pick its Input 1, 2…; music the interface sends back from the computer stays out). On Windows, interfaces with an ASIO driver can use it for the least delay. The window's microphone is still there as an option (Settings › Karaoke and microphone).
- **Studio**: layer your takes over the music, for ad-libs and harmonies. Each layer has its volume, left/right pan, mute and solo, and can be dragged in time and trimmed; waveforms and the lyrics are shown on the timeline. Record a new layer while hearing the music and the others, then export the mix as one file.
- In Study, songs have a third choice next to Video and Audio: **Karaoke**. Lyricards takes the singer's voice out and keeps the music, then plays the song (with its video, when it has one) with the two-line karaoke lyrics lighting up as they're sung. It's made once per song, with a progress bar and time left; if Clean vocals already ran on a song, its karaoke version is ready at once.
- **Automatic karaoke timing**: once a song's karaoke version is made, Lyricards listens again to the clean, separated voice (in the background) to time each word more precisely, then lines the fill up with the singing by itself. A sync you set yourself is kept. Songs made into karaoke before get this the next time you sing them.
- Switch between Video, Audio and Karaoke at any time: the song keeps playing from the same spot, with no pause.
- **Guide vocal** slider in Karaoke: keep some of the singer's voice (0–100%) to help while learning a song.
- **Key** in Karaoke: sing higher or lower, up to 6 semitones either way. Keys ±1 and ±2 are prepared along with the karaoke version, and the next key up and down is prepared whenever you change key, so switching is almost instant. Video and Audio stay in the song's own key.

**Settings**
- Settings are now a side menu, one part at a time. A new **Karaoke and microphone** part picks the microphone, tests it, and sets its input, echo and volume.
- On Windows, the app no longer asks for the microphone each time it opens.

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
