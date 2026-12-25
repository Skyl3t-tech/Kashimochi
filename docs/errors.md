# Error codes

A route that fails answers `{"ok": false, "error": "<message>", "code": "<CODE>"}` (`app/httpd.py`). The message is
ready to show; the code is stable, so the window explains an error by its code, in the app's language, with a button
to what fixes it (`app/web/parts/error-help.js`, F31). An error with no code is shown as it came. Codes are added here
in the same change as the code that raises them (`UserError(message, code)`, `app/infra/errors.py`).

## From your own files (features/files, F01–F04)

| Code | Cause | What you can do | Button |
|---|---|---|---|
| FILE-FORMAT | Not a sound or video file ffmpeg can read, or a video with no sound | Pick another file | – |
| FILE-PROTECTED | The file is copy-protected | Use an unprotected copy | – |
| FILE-MISSING | The file or folder isn't where it was (moved, renamed, its drive unplugged) | Put it back, or add it again | – |
| IN-LIBRARY | The file or folder is one of the app's own (karaoke versions, voices, takes) | Nothing: the song is already there | – |
| DISK-FULL | Not enough room to copy the file into the library | Free some space, or add it without a copy | Settings › Storage |

## Not there, or not answering (V, 24 Dec)

The window shows a title above the message. HELPER-STOPPED and UNEXPECTED below have "Currently unavailable" too. When a press
starts something that fails and nothing else says so, the window does (app/web/app.js `tellFailed`).

| Code | Title | Cause | What you can do | Button |
|---|---|---|---|---|
| SOON | Coming soon | Planned, not on Android yet (app/main_android.py `COMING`) | Use a computer for now | – |
| UNAVAILABLE | Currently unavailable | Doesn't run on a phone | What the message says | – |
| NO-ANSWER | Currently unavailable | The app's own server didn't answer | Try again; close the app and open it again | – |

## Unexpected errors (infra/plain.py: `plain_code`)

The message comes from `plain()`, in plain words; the technical text is under "Details" and in the log.

| Code | Cause | What you can do | Button |
|---|---|---|---|
| MEMORY | The computer ran out of memory | Close other programs; a smaller model | Settings › Transcription |
| DISK-FULL | No room left on the drive | Free some space | Settings › Storage |
| FILE-IN-USE | Another program has the file open (Windows: errors 5, 32, 33) | Close it, try again | – |
| NETWORK | The internet couldn't be reached | Check the connection | – |
| FILE-MISSING | A file the app needs is missing | Try again; report it if it happens again | – |
| HELPER-STOPPED | A helper program (ffmpeg, a model) stopped halfway | Try again; report it if it happens again | Copy a problem report |
| UNEXPECTED | Anything else | Try again; report it if it happens again | Copy a problem report |

Messages that name a Settings section ("Settings › Translations") get a button to it without a code (`mochiSection`).
