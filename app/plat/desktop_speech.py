"""Words and lines spoken by the computer's own voices, offline (report C item 1; plat/base.py Speech).

- Windows: the voices Settings › Time & language › Speech adds (OneCore, through Windows.Media.SpeechSynthesis), then
  the older SAPI ones (System.Speech), by a short PowerShell script. The text and language travel in environment
  variables (base64), never in the script, so nothing said can become a command.
- macOS: `say`, with the first voice `say -v ?` lists for the language; the text goes in on stdin.
- Linux (development): spd-say or espeak-ng when installed.

One thing is said at a time: a new word stops the one before. Nothing is downloaded and nothing leaves the computer.

Written for 2.0 (report C item 1); no engine code.
"""
import base64
import os
import re
import shutil
import subprocess
import sys
import threading

from .base import NotAvailable, Speech

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LANG_OK = re.compile(r"^[a-z]{2,3}([-_][A-Za-z0-9]{2,8})?$")
NAMES = {"ja": "Japanese", "ko": "Korean", "zh": "Chinese", "en": "English", "fr": "French", "es": "Spanish"}
MAX_TEXT = 500

WIN_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$lang = $env:KM_SAY_LANG
$list = $env:KM_SAY_LIST -eq '1'
$t = ''
if (-not $list) { $t = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($env:KM_SAY_TEXT)) }
$rate = [double]::Parse($env:KM_SAY_RATE, [Globalization.CultureInfo]::InvariantCulture)
try {
  Add-Type -AssemblyName System.Runtime.WindowsRuntime
  $null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
  $all = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices
  if ($list) { foreach ($v in $all) { [Console]::Out.WriteLine("onecore`t" + $v.DisplayName + "`t" + $v.Language) } }
  else {
    $v = $all | Where-Object { $_.Language -like "$lang*" } | Select-Object -First 1
    if ($v) {
      $s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
      $s.Voice = $v
      try { $s.Options.SpeakingRate = $rate } catch {}
      $as = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
      $task = $as.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($s.SynthesizeTextToStreamAsync($t)))
      $null = $task.Wait(-1)
      $st = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($task.Result)
      $f = Join-Path $env:TEMP ('km-say-' + [guid]::NewGuid().ToString('N') + '.wav')
      $out = [IO.File]::Create($f); $st.CopyTo($out); $out.Close()
      try { (New-Object Media.SoundPlayer $f).PlaySync() } finally { Remove-Item $f -ErrorAction SilentlyContinue }
      exit 0
    }
  }
} catch {}
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $s.GetInstalledVoices() | Where-Object { $_.Enabled }
if ($list) { foreach ($v in $voices) { [Console]::Out.WriteLine("sapi`t" + $v.VoiceInfo.Name + "`t" + $v.VoiceInfo.Culture.Name) }; exit 0 }
$v = $voices | Where-Object { $_.VoiceInfo.Culture.Name -like "$lang*" } | Select-Object -First 1
if (-not $v) { exit 3 }
$s.SelectVoice($v.VoiceInfo.Name)
$s.Rate = [int][Math]::Round(($rate - 1) * 10)
$s.Speak($t)
"""


def _encoded(script):
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def norm_lang(code):
    return str(code or "").replace("_", "-").lower()


def no_voice(lang, system=None):
    name = NAMES.get(lang.split("-")[0], lang)
    where = {"win32": "Windows Settings › Time & language › Speech › Add voices",
             "darwin": "System Settings › Accessibility › Spoken Content › System voice › Manage Voices"}.get(
        system or sys.platform, "your system's speech settings")
    return NotAvailable(f"There's no {name} voice on this computer yet. Add one in {where}, then try again.")


class DesktopSpeech(Speech):
    def __init__(self, system=None, popen=None, which=None, run=None):
        self.system = system or sys.platform
        self._popen = popen or subprocess.Popen
        self._run = run or subprocess.run
        self._which = which or shutil.which
        self._proc = None
        self._voices = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ voices
    def voices(self):
        if self._voices is None:
            try:
                self._voices = self._list()
            except (OSError, subprocess.SubprocessError):
                self._voices = []
        return self._voices

    def _list(self):
        if self.system == "win32":
            r = self._run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", _encoded(WIN_SCRIPT)],
                          env={**os.environ, "KM_SAY_LIST": "1", "KM_SAY_LANG": "", "KM_SAY_RATE": "1"},
                          capture_output=True, timeout=30, creationflags=NO_WINDOW)
            out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
            vs = []
            for line in out.splitlines():
                parts = line.strip().split("\t")
                if len(parts) == 3 and parts[1]:
                    vs.append({"name": parts[1], "lang": parts[2], "kind": parts[0]})
            return vs
        if self.system == "darwin":
            r = self._run(["say", "-v", "?"], capture_output=True, timeout=20)
            out = r.stdout.decode("utf-8", "replace") if isinstance(r.stdout, bytes) else (r.stdout or "")
            vs = []
            for line in out.splitlines():
                m = re.match(r"^(.+?)\s+([a-z]{2,3}[_-][A-Za-z0-9]+)\s+#", line)
                if m:
                    vs.append({"name": m.group(1).strip(), "lang": m.group(2).replace("_", "-")})
            return vs
        return []

    def voice_for(self, lang):
        """The first voice for lang ("ja" matches "ja-JP"), or None."""
        want = norm_lang(lang)
        for v in self.voices():
            got = norm_lang(v.get("lang"))
            if got == want or got.startswith(want + "-"):
                return v
        return None

    # ------------------------------------------------------------------ speaking
    def stop(self):
        with self._lock:
            p, self._proc = self._proc, None
        if p is not None:
            try:
                if p.poll() is None:
                    p.kill()
            except OSError:
                pass

    def speak(self, text, lang, rate=1.0):
        text = " ".join(str(text or "").split())[:MAX_TEXT]
        lang = norm_lang(lang)
        if not text:
            return
        if not LANG_OK.match(lang):
            raise NotAvailable("That language can't be spoken.")
        rate = min(1.5, max(0.5, float(rate or 1.0)))
        argv, env, stdin = self._command(text, lang, rate)
        self.stop()
        p = self._popen(argv, env=env, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        if stdin is not None:
            try:
                p.stdin.write(stdin)
                p.stdin.close()
            except OSError:
                pass
        with self._lock:
            self._proc = p

    def _command(self, text, lang, rate):
        """-> (argv, env or None, bytes for stdin or None). NotAvailable when there's no voice or no program."""
        if self.system == "win32":
            if self.voices() and not self.voice_for(lang):
                raise no_voice(lang, self.system)
            env = {**os.environ, "KM_SAY_TEXT": base64.b64encode(text.encode("utf-8")).decode("ascii"),
                   "KM_SAY_LANG": lang.split("-")[0], "KM_SAY_RATE": f"{rate:.2f}", "KM_SAY_LIST": "0"}
            return ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", _encoded(WIN_SCRIPT)], env, None
        if self.system == "darwin":
            v = self.voice_for(lang)
            if not v:
                raise no_voice(lang, self.system)
            return ["say", "-v", v["name"], "-r", str(int(180 * rate))], None, text.encode("utf-8")
        if self._which("spd-say"):
            return ["spd-say", "-w", "-l", lang.split("-")[0], "-r", str(int((rate - 1) * 100)), "--", text], None, None
        if self._which("espeak-ng"):
            return ["espeak-ng", "-v", lang.split("-")[0], "-s", str(int(160 * rate)), "--stdin"], None, text.encode("utf-8")
        raise no_voice(lang, self.system)
