"""Plays a song that has its karaoke version in the app's real window (WebKit on a Mac) and says what each of the two
players does (#player, #voice), and how much of the singer is in what plays. For problems nobody can reproduce on Windows.

    python build/mac_playback_test.py

Only runs on a build machine (CI=true). Exits 1 when the singer isn't heard where they should be, or the sound stops."""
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
  // how far the picture is from the sound, looked at every 100 ms (the first 2 s after a jump or a new sound left out)
  let calm = 0; T.gaps = []; T.vvSeeks = 0;
  document.getElementById('player').addEventListener('seeking', () => { calm = performance.now() + 2000; });
  document.getElementById('player').addEventListener('loadstart', () => { calm = performance.now() + 2000; });
  setInterval(() => { const v = document.getElementById('vv'), p = document.getElementById('player');
    if (v && !v.__t) { v.__t = 1; calm = performance.now() + 2000; v.addEventListener('seeking', () => { T.vvSeeks++; }); }
    if (v && v.readyState < 2) T.novideo = (T.novideo || 0) + 1;
    if (v && !p.paused && !p.seeking && performance.now() > calm) T.gaps.push(+(v.currentTime - p.currentTime).toFixed(3)); }, 100);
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
    from video import VIDEOS
    import store
    for d in (AUDIO, KARAOKE_DIR):
        d.mkdir(parents=True, exist_ok=True)

    def ff(src, out, rate):
        subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", src, "-t", str(SECS), "-ac", "2", "-ar", "44100",
                        "-c:a", "aac", "-b:a", rate, "-movflags", "+faststart", str(out)], check=True)
    music, voice = "anoisesrc=a=0.05:c=pink", "sine=f=880,tremolo=f=3:d=0.8"
    ff(f"{music}[a];{voice}[b];[a][b]amix=2:normalize=0[out0]", AUDIO / f"{SID}.m4a", "128k")
    ff(music, KARAOKE_DIR / f"{SID}.m4a", "192k")
    ff(voice, KARAOKE_DIR / f"{SID}.voice.m4a", "160k")
    VIDEOS.mkdir(parents=True, exist_ok=True)
    subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30", "-t", str(SECS), "-c:v", "libx264",
                    "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "150", "-movflags", "+faststart", str(VIDEOS / f"{SID}.mp4")], check=True)
    st = store.Store(data / "library.db")
    st.save_song(SID, kind="song", url="https://www.youtube.com/watch?v=playtest001", title="Playback test", artist="Nobody", lang="ja",
                 audio=f"{SID}.m4a", video=f"{SID}.mp4", duration=SECS, status="ready", view="audio")
    st.save_lines(SID, [{"start": 5.0 * i + 2, "end": 5.0 * i + 6, "text": "君の名は", "segs": [{"t": "君の名は"}]} for i in range(40)])
    st.db.close()


def voice_level(src):
    """How loud the singer (the 880 Hz tone) is in the file the player has, in dB."""
    import re
    from paths import AUDIO, KARAOKE_DIR, tool
    kind, name = re.match(r"/media/(\w+)/([^?]+)", src).groups()
    f = AUDIO / name if kind == "audio" else KARAOKE_DIR / re.sub(r"~(\d+)\.m4a$", r".mix\1.m4a", name)
    r = subprocess.run([tool("ffmpeg"), "-nostdin", "-i", str(f), "-t", "20", "-af", "bandpass=f=880:width_type=h:w=20,volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    return float(re.search(r"mean_volume: (-?[\d.]+) dB", r.stderr).group(1))


def drive(webview):
    failed, levels, pictures = [], {}, []
    try:
        time.sleep(3)
        w = webview.windows[0]
        js = w.run_js  # (the page allows no eval, which evaluate_js uses)
        for _ in range(60):
            if js("typeof S !== 'undefined' && !!S.boot && typeof go === 'function'"):
                break
            time.sleep(1)
        say("browser:", js(PROBE))

        def state():
            return {**json.loads(js("JSON.stringify(__state())")), "at": time.time()}

        def watch(what, secs):
            n0 = json.loads(js("JSON.stringify(__T.n)"))
            js("__T.gaps = []; __T.vvSeeks = 0; 0")
            first, t0, last, still = state(), time.time(), None, 0
            for _ in range(int(secs * 2)):
                time.sleep(0.5)
                b = state()
                still += last is not None and b["music"]["t"] - last < 0.05
                last = b["music"]["t"]
            took = time.time() - t0
            n1 = json.loads(js("JSON.stringify(__T.n)"))
            more = {k: v - n0.get(k, 0) for k, v in n1.items() if v != n0.get(k, 0)}
            levels[what] = lv = voice_level(b["music"]["src"])
            say(f"\n== {what}\n moved {last - first['music']['t']:.1f} s in {took:.1f} s, standing still in {still} looks; the singer in it: {lv:.1f} dB\n events: {more}\n now: {json.dumps(b)}")
            gaps = sorted(abs(g) for g in json.loads(js("JSON.stringify(__T.gaps)")))
            if gaps:  # (Karaoke: the video follows the sound)
                typical, worst, jumps = gaps[len(gaps) // 2], gaps[int(len(gaps) * 0.95)], js("__T.vvSeeks")
                say(f" the picture against the sound: {typical * 1000:.0f} ms usually, {worst * 1000:.0f} ms at worst, {jumps} jumps, {len(gaps)} looks")
                pictures.append(what)
                if typical > 0.08 or jumps > 2:
                    failed.append(f"{what}: the video isn't in step with the sound ({typical:.2f} s, {jumps} jumps)")
            if last - first["music"]["t"] < took - 2:
                failed.append(f"{what}: the sound didn't keep playing")
            if b["voice"]["src"] and (more.get("voice.seeking", 0) > 4):
                failed.append(f"{what}: a second sound that jumps {more['voice.seeking']} times")
            return b

        def expect(what, ok):
            if not ok:
                failed.append(what)
        js(f"go('song', {{ id: '{SID}' }}); 0")
        time.sleep(4)
        say("opened:", js("JSON.stringify(__state())"))
        js("player().play().catch(() => {}); 0")
        watch("Study", 8)
        js("player().currentTime = 100; 0")
        time.sleep(1)
        watch("after a jump", 5)
        js(f"player().pause(); go('sing', {{ id: '{SID}' }}); 0")
        time.sleep(4)
        js("player().play().catch(() => {}); 0")
        a = watch("Karaoke, guide vocal at 0", 6)
        js("S.boot.settings.guide_vocal = 0.5; applyMix(); 0")
        t1 = time.time()
        while "/media/mix/" not in state()["music"]["src"] and time.time() - t1 < 60:  # (being made: a slow machine takes a while)
            time.sleep(0.5)
        say(f"the sound at 50 % came after {time.time() - t1:.1f} s")
        b = watch("guide vocal up to 50 %", 6)
        expect("the song went back or on when the guide vocal was turned up", abs(b["music"]["t"] - a["music"]["t"] - (b["at"] - a["at"])) < 2)
        js("player().playbackRate = 0.8; S.boot.settings.guide_vocal = 1; applyMix(); 0")
        time.sleep(6)
        expect("the speed was lost when the guide vocal changed", abs(state()["music"]["rate"] - 0.8) < 0.01)
        js("player().playbackRate = 1; 0")
        watch("guide vocal up to 100 %", 5)
        js("S.boot.settings.guide_vocal = 0; applyMix(); 0")
        time.sleep(2)
        watch("guide vocal back to 0", 5)
        js("player().pause(); 0")
        time.sleep(1)
        js("player().play().catch(() => {}); 0")
        watch("paused, then played again", 4)
        k0, k50, k100 = levels["Karaoke, guide vocal at 0"], levels["guide vocal up to 50 %"], levels["guide vocal up to 100 %"]
        expect("Study plays without the singer", levels["Study"] > k0 + 10)
        expect("the guide vocal isn't in the sound", k100 > k50 + 3 > k0 + 13)
        expect("the guide vocal stays after going back to 0", abs(levels["guide vocal back to 0"] - k0) < 1)
        # how to keep a picture in step on a Mac: three ways, each for 12 s from the same place
        ways = {"alone (both started together, nothing corrected)": "",
                "as now (a slightly other speed, set at every frame)": "const r = 1 - Math.max(-0.05, Math.min(0.05, dt * 0.5)); if (Math.abs(v.playbackRate - r) > 0.002) v.playbackRate = Math.abs(dt) > 0.04 ? r : 1;",
                "one speed at a time (changed at most once a second)": "if (now - (v.__r || 0) > 1000) { v.__r = now; const r = Math.abs(dt) > 0.03 ? 1 - Math.max(-0.1, Math.min(0.1, dt * 0.7)) : 1; if (Math.abs(v.playbackRate - r) > 0.004) v.playbackRate = r; }",
                "jumps only (over 0.1 s, a little ahead)": "if (Math.abs(dt) > 0.1 && now - (v.__s || 0) > 1500) { v.__s = now; v.currentTime = p.currentTime + 0.1; }"}
        js("document.getElementById('vv').id = 'vvx'; 0")  # (the app's own following lets go of it)
        for name, how in ways.items():
            js("""(() => { const v = document.getElementById('vvx'), p = document.getElementById('player'); cancelAnimationFrame(window.__raf || 0);
              p.pause(); v.pause(); v.playbackRate = 1; p.currentTime = 60; v.currentTime = 60; window.__tr = [];
              setTimeout(() => { p.play(); v.play(); const t0 = performance.now(); let last = 0;
                const f = () => { window.__raf = requestAnimationFrame(f); const now = performance.now(), dt = v.currentTime - p.currentTime;
                  if (now - last > 500) { last = now; window.__tr.push([Math.round(now - t0), Math.round(dt * 1000), +v.playbackRate.toFixed(3), v.readyState, v.getVideoPlaybackQuality?.().droppedVideoFrames]); }
                  if (!v.seeking && !p.seeking) { %s } }; f(); }, 2500); return 0; })()""" % how)
            time.sleep(15)
            say(f"\n{name}: [ms, picture against sound in ms, speed, ready, dropped]\n " + js("JSON.stringify(window.__tr)"))
        expect("the video was never looked at, or never loaded", bool(pictures) and js("document.getElementById('vvx').readyState") >= 2)
        say("\nlog:\n" + "\n".join(f"{int(t):6d} {who} {what}" for t, who, what in json.loads(js("JSON.stringify(__T.log)"))))
    except Exception as e:
        failed.append(f"the test itself: {type(e).__name__}: {e}")
    try:
        from paths import DATA
        say("\napp's log:\n" + (DATA / "log.txt").read_text(encoding="utf-8")[-3000:])
    except OSError:
        pass
    say("\nFAILED:\n " + "\n ".join(failed) if failed else "\nOK: the singer is heard where it should be, and the sound keeps playing")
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
