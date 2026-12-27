// Errors explained by their code, with a button to what fixes it (F31; the codes are listed in docs/errors.md), and
// problem reports: App basics (app-basics/), told here what's this app's own.
// A failed request answers {ok: false, error, code}; api() keeps the code on the error, and mochiHelp(msg, {code})
// asks errorHelp(code, msg) -> {msg, action, title} or null (the message as it came). The words the server sent stay under
// "Details" when the explanation replaces them.
const ERROR_CODES = {
  'FILE-FORMAT': { msg: "かしもち can't read this file. Pick a music or video file with sound." },
  'FILE-PROTECTED': { msg: 'This file is copy-protected. Use a copy without protection.' },
  'FILE-MISSING': { msg: "A file isn't where it was (moved, renamed, or its drive unplugged). Put it back, or add the song again." },
  'IN-LIBRARY': { msg: "These are かしもち's own files: their songs are already in your library." },
  'MEMORY': { msg: 'The computer ran out of memory. Close other programs, then try again.', section: 'Transcription' },
};
// at the start, and again when the window's language changes
function basicsSetup() {
  return AppBasics.configure({
    app: appName(), lang: I18N.lang, base: 'app-basics/', tr, codes: ERROR_CODES,
    sections: MOCHI_SECTIONS, openSettings: mochiOpenSettings,
    sheet: html => sheet(html, { wide: true }), btn: 'btn', primary: 'btn primary',
    report: () => api('problem_report'),
    // (this window can't follow an email link itself; a phone's browser that opened the app from the computer can)
    open: url => { if (REMOTE) location.href = url; else api('open_url', { url }); },
  });
}
const errorHelp = (code, msg) => AppBasics.errorHelp(code, msg);
