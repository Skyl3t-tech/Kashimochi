"""Your phone: かしもち on a phone on the same Wi-Fi, served by this computer (2.0 groundwork). Off until turned on in
Settings › Your phone; a phone joins by scanning a QR code (a pairing code good for 5 minutes) and gets its own key,
which can be taken back. Only addresses of the local network are answered; nothing goes through the internet."""
FEATURE = dict(
    name="phone",
    routes=["phone_status", "phone_set", "phone_pair", "phone_forget"],
    phone=[],  # pairing is done on the computer
    tier="core",
)
