"""Studio: takes as layers over the music, projects, mixing and exporting, and the melody. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import secrets
import subprocess
import time
import urllib.request
from pathlib import Path

import media
from infra import fs
from infra.errors import UserError
from paths import AUDIO, KARAOKE_DIR, NO_WINDOW, TAKES_DIR

from .fx import studio_fx


class StudioApi:
    def _studio_music(self, id, s, key):
        if self._karaoke_ready(id, s):
            return KARAOKE_DIR / (f"{id}{self._key_tag(key)}.m4a" if key and self._key_ready(id, key) else f"{id}.m4a")
        return AUDIO / s["audio"]

    def _layer_from_take(self, t, n):
        return {"id": secrets.token_hex(4), "take": t["name"], "voice": t["voice"], "name": n,
                "at": t.get("start", 0), "trim_start": min(1.0, float(t.get("offset", 0) or 0)), "trim_end": None,
                "vol": 1.0, "pan": 0.0, "mute": False, "solo": False}

    def studio(self, id):
        """The song's studio project (made from its latest take the first time), with what's needed to play it."""
        s = self.store.song(id)
        if not s or not s.get("audio"):
            raise UserError("This song has no sound yet.")
        f = TAKES_DIR / f"{id}.studio.json"
        takes = [t for t in self.takes(id) if t.get("kind") != "mix"]
        try:
            proj = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            key = takes[0]["key"] if takes else int(s.get("kara_key") or 0)
            proj = {"key": key, "music": {"vol": 0.85, "mute": False, "solo": False},
                    "layers": [self._layer_from_take(takes[0], "Main vocal")] if takes else []}
        have = {t["name"]: t for t in takes}
        proj["layers"] = [l for l in proj.get("layers", []) if l.get("take") in have]  # takes deleted since
        proj.setdefault("singer", {"vol": 1.0, "pan": 0.0, "mute": True, "solo": False})
        proj.setdefault("master", {"vol": 1.0, "limiter": True})
        key = int(proj.get("key") or 0)
        music = self._studio_music(id, s, key)
        rel = f"/media/karaoke/{music.name}" if music.parent == KARAOKE_DIR else f"/media/audio/{urllib.parse.quote(music.name)}"
        singer = self._studio_singer(id, s, key)
        return {"project": proj, "takes": takes, "music_url": rel, "duration": s.get("duration"),
                "singer_url": f"/media/karaoke/{singer.name}" if singer else None}

    def _studio_singer(self, id, s, key):
        """The singer's own voice, taken out of the song (in the project's key when it was made in it)."""
        if not self._karaoke_ready(id, s):
            return None
        f = KARAOKE_DIR / (f"{id}{self._key_tag(key)}.voice.m4a" if key and self._key_ready(id, key) else f"{id}.voice.m4a")
        return f if f.exists() else None

    def import_take(self, id, token, start=0.0, name=""):
        """An audio file brought into the Studio (an instrument, a backing vocal…): kept with the takes, in stereo."""
        up = self.uploads.pop(token, None)
        s = self.store.song(id)
        if not s or not up:
            raise UserError("The file didn't arrive.")
        src = Path(up["path"])
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tname = f"{id}-{time.strftime('%Y%m%d-%H%M%S')}-in"
        out = TAKES_DIR / f"{tname}.m4a"
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "2", "-c:a", "aac",
                                  "-b:a", "256k", str(out)], timeout=900)
        fs.delete(src)
        if code != 0 or not out.exists():
            print("import failed:", err[-300:])
            raise UserError("Couldn't read that file as audio.")
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(out), "-ac", "1", "-ar", "1000", "-f", "u8", "-"],
                           capture_output=True, timeout=300, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        meta = {"name": tname, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": max(0.0, float(start or 0)),
                "offset": 0, "duration": round(len(p.stdout) / 1000, 2), "key": 0, "created": time.time(), "voice": out.name,
                "kind": "import", "label": str(name or up.get("name") or "")[:80]}
        (TAKES_DIR / f"{tname}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return self._take_out(meta)

    def studio_projects(self):
        """Songs that have a Studio project: [{id, layers, updated}], the latest first."""
        out = []
        for f in TAKES_DIR.glob("*.studio.json") if TAKES_DIR.exists() else []:
            try:
                proj = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({"id": f.name[:-len(".studio.json")], "layers": len(proj.get("layers") or []), "updated": f.stat().st_mtime})
        return sorted(out, key=lambda x: -x["updated"])

    def studio_delete(self, id):
        """Removes a song's Studio project (its layers, sections, mix settings); the takes and mixes stay."""
        fs.delete(TAKES_DIR / f"{id}.studio.json")
        return True

    def studio_save(self, id, project):
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tmp = TAKES_DIR / f"{id}.studio.tmp"
        tmp.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
        fs.move(tmp, TAKES_DIR / f"{id}.studio.json")
        return True

    def studio_layer(self, id, take, name="Layer"):
        """A take as a new layer, where it was sung."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        return self._layer_from_take(t, name)

    def studio_export(self, id, project):
        """The mix as one file: the music and every layer heard, with their volume, pan, place and trim."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        self.studio_save(id, project)
        music_p, singer_p, master = project.get("music") or {}, project.get("singer") or {"mute": True}, project.get("master") or {}
        layers = [l for l in project.get("layers", []) if (TAKES_DIR / l.get("voice", "")).is_file()]
        singer_f = self._studio_singer(id, s, int(project.get("key") or 0))
        solo = any(l.get("solo") for l in layers) or music_p.get("solo") or (singer_f and singer_p.get("solo"))
        heard = lambda x: not x.get("mute") and (not solo or x.get("solo"))
        ins, parts = [], []
        if heard(music_p):
            ins += ["-i", str(self._studio_music(id, s, int(project.get("key") or 0)))]
            parts.append(f"[0:a]aformat=channel_layouts=stereo,volume={float(music_p.get('vol', 0.85)):.3f}[a0]")
        if singer_f and heard(singer_p):
            i = len(ins) // 2
            ins += ["-i", str(singer_f)]
            pan = max(-1.0, min(1.0, float(singer_p.get("pan") or 0)))
            fx = studio_fx(singer_p, float(project.get("bpm") or 0), 1e9)
            parts.append(f"[{i}:a]aformat=channel_layouts=stereo,volume={float(singer_p.get('vol', 1)):.3f}{fx},"
                         f"pan=stereo|c0={min(1.0, 1 - pan):.3f}*c0|c1={min(1.0, 1 + pan):.3f}*c1[a{i}]")
        for l in layers:
            if not heard(l):
                continue
            i = len(ins) // 2
            ins += ["-i", str(TAKES_DIR / l["voice"])]
            ts = max(0.0, float(l.get("trim_start") or 0))
            te = l.get("trim_end")
            trim = f"atrim=start={ts:.3f}" + (f":end={float(te):.3f}" if te else "")
            pan = max(-1.0, min(1.0, float(l.get("pan") or 0)))
            lg, rg = min(1.0, 1 - pan), min(1.0, 1 + pan)
            ms = int(max(0.0, float(l.get("at") or 0)) * 1000)
            length = (float(te) if te else 1e9) - ts
            fx = studio_fx(l, float(project.get("bpm") or 0), length)
            if l.get("stereo"):  # an imported file: kept in stereo, at its own level
                parts.append(f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=stereo,volume={float(l.get('vol', 1)):.3f}{fx},"
                             f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c1,adelay={ms}|{ms}[a{i}]")
            else:
                parts.append(f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=mono,volume={float(l.get('vol', 1)) * 1.6:.3f}{fx},"
                             f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c0,adelay={ms}|{ms}[a{i}]")
        if not parts:
            raise UserError("Nothing to hear: every track is muted.")
        n = len(parts)
        labels = [p[p.rindex("["):] for p in parts]
        mvol = max(0.0, min(2.0, float(master.get("vol", 1) or 0)))
        tail = f"volume={mvol:.3f}" + (",alimiter=limit=0.95" if master.get("limiter", True) else "")
        graph = ";".join(parts) + ";" + "".join(labels) + f"amix=inputs={n}:duration=longest:normalize=0,{tail}[out]"
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{id}-mix-{time.strftime('%Y%m%d-%H%M%S')}"
        out = TAKES_DIR / f"{name}.m4a"
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", graph,
                                  "-map", "[out]", "-c:a", "aac", "-b:a", "256k", str(out)], timeout=900)
        if code != 0 or not out.exists():
            print("studio export failed:", err[-400:])
            raise UserError("Couldn't make the mix.")
        meta = {"name": name, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": 0, "kind": "mix",
                "duration": float(s.get("duration") or 0), "key": int(project.get("key") or 0), "created": time.time()}
        (TAKES_DIR / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
        return {"path": str(out), "url": f"/media/takes/{out.name}"}

    def redetect_melody(self, id):
        """The melody heard again in the separated voice (the cache dropped, the hand-made changes too), and the key
        worked out again from it."""
        fs.delete(KARAOKE_DIR / f"{id}.pitch.json")
        fs.delete(KARAOKE_DIR / f"{id}.notes.json")
        pt = self.pitch(id)
        if not pt:
            raise UserError("The melody shows once the song has a karaoke version.")
        import analysis as A
        key = A.key(pt["frames"])[0]
        if key:
            self.store.save_song(id, song_key=key)
        out = self.notes_of(id)
        out["key"] = key
        return out
