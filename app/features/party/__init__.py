"""KM remote, the karaoke party: phones on the same Wi-Fi join with a QR code (or the code typed) and a name tag, see
every song of the library and the queue, add to it, move or take out any song, and can search YouTube for a song the
library doesn't have: it's downloaded and made into a karaoke version in the background, in the queue meanwhile.
Guests only reach the remote (party.html and its calls, through httpd.LanHandler), never the rest of the app, and
are signed out when the party ends. Started and ended on the computer (Karaoke › Queue)."""
FEATURE = dict(
    name="party",
    routes=["party_start", "party_stop", "party_status", "party_now", "party_player", "queue_search", "queue_add_link"],
    phone=["party_start", "party_stop", "party_status", "party_now", "party_player", "queue_search", "queue_add_link"],
    guest=["state", "library", "add", "remove", "move", "search", "add_link", "rename", "next", "sing", "key", "playlists",
           "playlist_add", "playlist_new", "skip", "control"],  # /party/api/<call>, KM remote's page (web/party/)
    emits=["party", "queue", "party_sing", "party_skip", "party_ctl"],
    tier="core",
)
