"""Plays a song that has its karaoke version in the app's real window (WebKit on a Mac) and says what each of the two
players does: the music (#player) and the singer's voice (#voice). For problems nobody can reproduce on Windows.

    python build/mac_playback_test.py

Only runs on a build machine (CI=true). Exits 1 when the voice doesn't keep playing beside the music."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = sys.stdout  # (the app sends sys.stdout to its log)
SID, SECS = "Youtube-playtest001", 240

PROBE = r"""
(() => {
  const T = window.__T = { log: [], n: {} };
  const t0 = performance.now(), note = (who, what) => T.log.push([Math.round(performance.now() - t0), who, what]);
  for (const [who, el] of [['music', document.getElementById('player')], ['voice', document.getElementById('voice')]]) {
    for (const e of ['loadstart', 'loadedmetadata', 'canplay', 'play', 'playing', 'pause', 'waiting', 'stalled', 'suspend', 'seeking', 'seeked', 'error', 'emptied', 'ended'])
      el.addEventListener(e, () => { const k = who + '.' + e; T.n[k] = (T.n[k] || 0) + 1; if (T.n[k] <= 6) note(who, e + ' @' + el.currentTime.toFixed(2) + (e === 'error' ? ' code ' + el.error?.code + ' ' + el.error?.message : '')); });
    const play = el.play.bind(el);
    el.play = () => { const p = play(); p.catch(x => { T.n[who + '.refused'] = (T.n[who + '.refused'] || 0) + 1; note(who, 'play refused: ' + x.name + ' ' + x.message); }); return p; };
  }
  window.__state = () => { const s = el => ({ t: +el.currentTime.toFixed(3), paused: el.paused, seeking: el.seeking, ready: el.readyState, net: el.networkState, vol: el.volume, rate: el.playbackRate, err: el.error?.code || 0, src: (el.getAttribute('src') || '').slice(0, 60) });
    return { page: S.page, view: !!S.song?.karaoke_view, stems: !!S.song?.stems, music: s(document.getElementById('player')), voice: s(document.getElementById('voice')) }; };
  return navigator.userAgent;
})()
"""


def say(*a):
    print(*a, file=OUT, flush=True)


def make_song(data):
    """A song in the library with its sound and its two parts, as separate.py leaves them."""
    from paths import AUDIO, KARAOKE_DIR, tool
    import store
    for d in (AUDIO, KARAOKE_DIR):
        d.mkdir(parents=True, exist_ok=True)

    def ff(src, out, rate):
        subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", src, "-t", str(SECS), "-ac", "2", "-ar", "44100",
                        "-c:a", "aac", "-b:a", rate, "-movflags", "+faststart", str(out)], check=True)
    music, voice = "anoisesrc=a=0.05:c=pink", "sine=f=880,tremolo=f=3:d=0.8"
    ff(f"{music}[a];{voice}[b];[a][b]amix=2[out0]", AUDIO / f"{SID}.m4a", "128k")
    ff(music, KARAOKE_DIR / f"{SID}.m4a", "192k")
    ff(voice, KARAOKE_DIR / f"{SID}.voice.m4a", "160k")
    st = store.Store(data / "library.db")
    st.save_song(SID, kind="song", url="https://www.youtube.com/watch?v=playtest001", title="Playback test", artist="Nobody", lang="ja",
                 audio=f"{SID}.m4a", duration=SECS, status="ready", view="audio")
    st.save_lines(SID, [{"start": 5.0 * i + 2, "end": 5.0 * i + 6, "text": "君の名は", "segs": [{"t": "君の名は"}]} for i in range(40)])
    st.db.close()


def drive(webview):
    failed = []
    try:
        time.sleep(3)
        w = webview.windows[0]
        js = w.run_js  # (the page allows no eval, which evaluate_js uses)
        for _ in range(60):
            if js("typeof S !== 'undefined' && !!S.boot && typeof go === 'function'"):
                break
            time.sleep(1)
        say("browser:", js(PROBE))

        def watch(what, secs):
            n0 = json.loads(js("JSON.stringify(__T.n)"))
            a, rows, moved, silent = json.loads(js("JSON.stringify(__state())")), [], 0.0, 0
            for _ in range(int(secs * 2)):
                time.sleep(0.5)
                b = json.loads(js("JSON.stringify(__state())"))
                step = b["voice"]["t"] - a["voice"]["t"]
                if b["voice"]["paused"] or b["voice"]["seeking"] or b["voice"]["ready"] < 3 or not 0.05 < step:
                    silent += 1
                moved += b["music"]["t"] - a["music"]["t"]
                rows.append(round(b["voice"]["t"] - b["music"]["t"], 3))
                a = b
            n1 = json.loads(js("JSON.stringify(__T.n)"))
            more = {k: v - n0.get(k, 0) for k, v in n1.items() if v != n0.get(k, 0)}
            say(f"\n== {what}\n music moved {moved:.1f} s; voice not running in {silent} of {len(rows)} looks\n voice minus music: {rows}\n events: {more}\n now: {json.dumps(a)}")
            if moved < secs * 0.5:
                failed.append(f"{what}: the music didn't play")
            elif silent > len(rows) * 0.25 or more.get("voice.seeking", 0) > 4:
                failed.append(f"{what}: the voice didn't keep playing ({silent}/{len(rows)}, {more.get('voice.seeking', 0)} jumps)")
            elif sorted(map(abs, rows[len(rows) // 2:]))[len(rows) // 4] > 0.05:  # (the middle one of the later looks)
                failed.append(f"{what}: the voice isn't in step with the music")

        js(f"go('song', {{ id: '{SID}' }}); 0")
        time.sleep(4)
        say("opened:", js("JSON.stringify(__state())"))
        js("player().play().catch(() => {}); 0")
        watch("Study, original sound (both players at full volume)", 12)
        js("player().currentTime = 100; 0")
        watch("after a jump", 8)
        js(f"player().pause(); go('sing', {{ id: '{SID}' }}); 0")
        time.sleep(4)
        js("player().play().catch(() => {}); 0")
        watch("Karaoke, guide vocal at 0", 8)
        js("S.boot.settings.guide_vocal = 0.8; applyMix(); 0")
        watch("Karaoke, guide vocal up to 80 %", 12)
        js("player().pause(); 0")
        time.sleep(1)
        js("player().play().catch(() => {}); 0")
        watch("paused, then played again", 8)
        say("\nlog:\n" + "\n".join(f"{int(t):6d} {who} {what}" for t, who, what in json.loads(js("JSON.stringify(__T.log)"))))
    except Exception as e:
        failed.append(f"the test itself: {type(e).__name__}: {e}")
    try:
        from paths import DATA
        say("\napp's log:\n" + (DATA / "log.txt").read_text(encoding="utf-8")[-3000:])
    except OSError:
        pass
    say("\nFAILED:\n " + "\n ".join(failed) if failed else "\nOK: the voice kept playing beside the music")
    os._exit(1 if failed else 0)


def main():
    if os.environ.get("CI") != "true":
        raise SystemExit("Only on a build machine.")
    tmp = Path(tempfile.mkdtemp())
    os.environ.update(LYRICARDS_DATA=str(tmp / "data"), LYRICARDS_MODELS=str(tmp / "models"), KM_TESTS="1")
    sys.path.insert(0, str(ROOT / "app"))
    sys.argv = [str(ROOT / "app" / "lyricards.pyw")]  # (pywebview looks for files beside the program)
    data = tmp / "data"
    data.mkdir(parents=True)
    (data / "settings.json").write_text(json.dumps({"setup_done": True, "section_asked": True, "tour_done": True, "news_seen": "99",
                                                    "update_check": False, "ui_lang": "en"}), encoding="utf-8")
    make_song(data)
    loader = importlib.machinery.SourceFileLoader("km_window", str(ROOT / "app" / "lyricards.pyw"))
    app = importlib.util.module_from_spec(importlib.util.spec_from_loader("km_window", loader))
    loader.exec_module(app)
    import webview
    start = webview.start

    def started(*a, **k):
        threading.Thread(target=drive, args=(webview,), daemon=True).start()
        return start(*a, **k)
    webview.start = started
    app.main()


if __name__ == "__main__":
    main()
