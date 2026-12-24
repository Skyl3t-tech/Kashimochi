// Errors explained by their code, with a button to what fixes it (F31; the codes are listed in docs/errors.md).
// A failed request answers {ok: false, error, code}; api() keeps the code on the error, and mochiHelp(msg, {code})
// asks errorHelp(code, msg) -> {msg, action, title} or null (the message as it came). The words the server sent stay under
// "Details" when the explanation replaces them.
// Provenance: tobi-engine 0.72.0, tobi_engine/web/parts/error-help.js lines 1–29, written by V; published under this repo's GPL-3.0 on 2026-12-19 (F31 "publish")
// Adapted: one app, so no per-app codes or app word; the lyrics-lookup codes are left out (this app looks lyrics up);
// IN-LIBRARY added (F02); SOON, UNAVAILABLE, NO-ANSWER and the titles too (V, 24 Dec).
function errorHelp(code, msg) {
  const settings = name => typeof MOCHI_SECTIONS === 'object' && MOCHI_SECTIONS[name]
    ? { label: `${tr('Open Settings')} › ${tr(name)}`, run: () => mochiOpenSettings(MOCHI_SECTIONS[name]) } : null;
  const report = { label: tr('Copy a problem report'), run: () => mochiReport() };
  const say = (text, action = null) => ({ msg: tr(text), action });
  const off = tr('Currently unavailable');
  switch (code) {
    case 'SOON': return { title: tr('Coming soon'), msg: tr(msg) };
    case 'UNAVAILABLE': return { title: off, msg: tr(msg) };
    case 'NO-ANSWER': return { title: off, ...say("The app didn't answer. Try again; if it stays like this, close the app and open it again.") };
    case 'FILE-FORMAT': return say("かしもち can't read this file. Pick a music or video file with sound.");
    case 'FILE-PROTECTED': return say('This file is copy-protected. Use a copy without protection.');
    case 'FILE-MISSING': return say("A file isn't where it was (moved, renamed, or its drive unplugged). Put it back, or add the song again.");
    case 'IN-LIBRARY': return say("These are かしもち's own files: their songs are already in your library.");
    case 'DISK-FULL': return say('The drive is full. Free some space, then try again.', settings('Storage'));
    case 'MEMORY': return say('The computer ran out of memory. Close other programs, then try again.', settings('Transcription'));
    case 'FILE-IN-USE': return say('Another program has the file open. Close it, then try again.');
    case 'NETWORK': return say("The internet couldn't be reached. Check the connection, then try again.");
    case 'HELPER-STOPPED': return { title: off, ...say('A helper program stopped halfway. Try again; if it happens again, copy a problem report.', report) };
    case 'UNEXPECTED': return { title: off, msg: tr(msg || 'Something went wrong'), action: report };
    default: return null;
  }
}
