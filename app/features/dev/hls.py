"""Developer test (only where data/dev.txt exists): a song as HLS, Apple's streaming format, for iPhones. One video
track and two sound tracks (the karaoke music with the singer's voice off, and on), which Safari keeps in step itself
and can switch between while it plays. If switching is smooth, iPhones could use this instead of one file per mode
(features/karaoke/ios.py), with nothing stored twice. Files in data/hlstest/ (flat names: '<id>.<part>'); served under
/media/hlstest/. The window's API methods, mixed into server.Api.
"""
import re
import subprocess
import threading

import video as vid
from infra import fs
from infra.errors import UserError
from paths import DATA, KARAOKE_DIR, NO_WINDOW, tool

from .api import dev_on

HLS_DIR = DATA / "hlstest"
_LOCK = threading.Lock()


def _pack(src, stream, out_stem):
    """One track of src as HLS: '<out_stem>.m3u8' and its single file '<out_stem>.mp4' (cut at the keyframes, copied)."""
    r = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-map", stream, "-c", "copy",
                        "-f", "hls", "-hls_time", "4", "-hls_playlist_type", "vod", "-hls_segment_type", "fmp4",
                        "-hls_flags", "single_file", "-hls_segment_filename", f"{out_stem}.mp4", f"{out_stem}.m3u8"],
                       capture_output=True, text=True, timeout=600, cwd=str(HLS_DIR), creationflags=NO_WINDOW,
                       stdin=subprocess.DEVNULL)
    if r.returncode:
        raise UserError(f"Couldn't pack {src.name}: {(r.stderr or '')[-300:]}")


class DevHlsApi:
    def _hls_ready(self, id):
        """The master playlist for the player (packed the first time; None if it can't be): the iPhone's karaoke
        player with the HLS test switched on asks for it directly."""
        if not dev_on() or not re.fullmatch(r"[\w\-]+", id or ""):
            return None
        try:
            self.hlstest_make(id, force=False)
        except UserError as e:
            print("HLS test:", id, e)
            return None
        return HLS_DIR / f"{id}.m3u8"

    def hlstest_songs(self):
        """Songs that can be tried: a video and a karaoke version."""
        if not dev_on():
            raise UserError("Developer tools only.")
        rows = self.store.q("SELECT id, title FROM songs WHERE video IS NOT NULL AND video != '' ORDER BY opened DESC")
        return [dict(r) for r in rows if (KARAOKE_DIR / f"{r['id']}.m4a").exists() and (KARAOKE_DIR / f"{r['id']}.voice.m4a").exists()]

    def hlstest_make(self, id, force=True):
        """Packs a song as HLS (a few seconds, nothing re-encoded); returns its address."""
        if not dev_on():
            raise UserError("Developer tools only.")
        if not re.fullmatch(r"[\w\-]+", id or ""):
            raise UserError("Not a song.")
        s = self.store.song(id)
        if not s or not s.get("video"):
            raise UserError("That song has no video.")
        on = self._mix_file(f"{id}~100.m4a")  # the music with the voice (features/karaoke/ios.py)
        music = KARAOKE_DIR / f"{id}.m4a"
        if not on or not music.exists():
            raise UserError("That song has no karaoke version yet.")
        master = HLS_DIR / f"{id}.m3u8"
        with _LOCK:
            if not force and master.exists() and master.stat().st_mtime >= max(p.stat().st_mtime for p in (vid.VIDEOS / s["video"], music, on)):
                return f"/media/hlstest/{id}.m3u8"
            HLS_DIR.mkdir(parents=True, exist_ok=True)
            for old in HLS_DIR.glob(f"{id}.*"):
                fs.delete(old)
            _pack(vid.VIDEOS / s["video"], "0:v:0", f"{id}.video")
            _pack(music, "0:a:0", f"{id}.off")
            _pack(on, "0:a:0", f"{id}.on")
            master.write_text("\n".join([
                "#EXTM3U", "#EXT-X-VERSION:7", "#EXT-X-INDEPENDENT-SEGMENTS",
                f'#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="Guide off",LANGUAGE="und",DEFAULT=YES,AUTOSELECT=YES,URI="{id}.off.m3u8"',
                f'#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="Guide on",LANGUAGE="und",DEFAULT=NO,AUTOSELECT=NO,URI="{id}.on.m3u8"',
                '#EXT-X-STREAM-INF:BANDWIDTH=6000000,AUDIO="a"', f"{id}.video.m3u8", ""]), encoding="utf-8")
        return f"/media/hlstest/{id}.m3u8"
