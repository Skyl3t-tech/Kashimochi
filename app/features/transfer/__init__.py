"""Computer → phone (spec-rebuild §4 "Computer to phone", R8): the phone app gets the computer's songs over the home
Wi-Fi. On the computer, Settings › Your phone › "Send my songs to the phone app" opens a 30-minute window and shows a
pairing code (the usual phone pairing, features/phone); the phone app pairs, then PULLS: a manifest (every file with
its size and SHA-256), then each file, resumable (HTTP Range). The phone never opens a port.

What goes: the library (songs, lyrics, timings, translations, decks, cards and their review state: one consistent
copy of library.db) and the songs' files (audio, videos, covers, clips, frames, karaoke versions, takes). Settings,
keys and paired devices stay on the computer. The phone puts the library in place as soon as it's all there, without
closing the app (server.put_in_place), keeping its own settings; its old library is kept aside. Or, as the person
chooses, the computer's songs are added to the phone's (merge.py), which also brings back the songs of a library kept aside.

Security (F42–F44): the manifest and the files are phone-class calls on the phones' server, answered only while the
window is open; files are asked for by their number in the manifest, never by a name or a path."""
FEATURE = dict(
    name="transfer",
    routes=["transfer_open", "transfer_close", "transfer_status", "transfer_manifest",
            "pull_start", "pull_pair", "pull_status", "pull_stop", "kept_songs", "kept_add"],
    phone=["transfer_manifest"],
    data=["transfer-out/", "transfer-in/"],
    emits=["transfer", "pull"],
    tier="core",
)
