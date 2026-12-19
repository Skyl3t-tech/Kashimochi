"""Studio: takes as layers over the music, projects, mixing and exporting, and the melody. The window's API methods (/api/<name>), mixed into server.Api."""
import hashlib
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

from .fx import studio_auto, studio_fx, studio_room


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
        self._tune_tidy(proj, have)
        proj.setdefault("singer", {"vol": 1.0, "pan": 0.0, "mute": True, "solo": False})
        proj.setdefault("master", {"vol": 1.0, "limiter": True})
        key = int(proj.get("key") or 0)
        music = self._studio_music(id, s, key)
        rel = f"/media/karaoke/{music.name}" if music.parent == KARAOKE_DIR else \
            self.media_url(s, "audio") if music.is_absolute() and str(music) == s.get("audio") else f"/media/audio/{urllib.parse.quote(music.name)}"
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
        w = fs.writing(out)  # under its .partial name until complete (F08)
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "2", "-c:a", "aac",
                                  "-b:a", "256k", str(w.tmp)], timeout=900)
        w.done() if code == 0 and w.tmp.exists() else w.drop()
        fs.delete(src)
        if code != 0 or not out.exists():
            print("import failed:", err[-300:])
            raise UserError("Couldn't read that file as audio.")
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(out), "-ac", "1", "-ar", "1000", "-f", "u8", "-"],
                           capture_output=True, timeout=300, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        meta = {"name": tname, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": max(0.0, float(start or 0)),
                "offset": 0, "duration": round(len(p.stdout) / 1000, 2), "key": 0, "created": time.time(), "voice": out.name,
                "kind": "import", "label": str(name or up.get("name") or "")[:80]}
        fs.atomic_write(TAKES_DIR / f"{tname}.json", json.dumps(meta, ensure_ascii=False))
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
        fs.delete(TAKES_DIR / f"{id}.studio-versions.json")
        return True

    def studio_save(self, id, project):
        """The project as it is now; with versions, the version you're on is kept up to date too."""
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tmp = TAKES_DIR / f"{id}.studio.tmp"
        tmp.write_text(json.dumps(project, ensure_ascii=False), encoding="utf-8")
        fs.move(tmp, TAKES_DIR / f"{id}.studio.json")
        v = self._versions(id)
        cur = next((x for x in v["items"] if x["name"] == v.get("current")), None)
        if cur:
            cur["project"], cur["saved"] = project, time.time()
            self._versions_write(id, v)
        return True

    # ---------- versions: named copies of a song's project ("Final", "Version for Mum"), one of them the one you're on.
    # Kept in takes/<id>.studio-versions.json: {current, items: [{name, saved, project}]}; the project you're working on
    # (<id>.studio.json) is the current version's, saved into it as you go.
    def _versions(self, id):
        try:
            v = json.loads((TAKES_DIR / f"{id}.studio-versions.json").read_text(encoding="utf-8"))
            return v if isinstance(v.get("items"), list) else {"current": None, "items": []}
        except (OSError, ValueError):
            return {"current": None, "items": []}

    def _versions_write(self, id, v):
        fs.atomic_write_json(TAKES_DIR / f"{id}.studio-versions.json", v, indent=None)

    def studio_versions(self, id):
        """The project's versions: {current, items: [{name, saved}]}, the latest saved first."""
        v = self._versions(id)
        items = sorted(({"name": x["name"], "saved": x.get("saved", 0)} for x in v["items"]), key=lambda x: -x["saved"])
        return {"current": v.get("current"), "items": items}

    def studio_version_new(self, id, name, project, first=""):
        """The project as it is now kept as a new version (or over the one with that name), which becomes the one
        you're on. first: with no versions yet, the name to keep it under before that too (so nothing is lost)."""
        name = " ".join(str(name or "").split())[:60]
        if not name:
            raise UserError("Give the version a name.")
        v = self._versions(id)
        now = time.time()
        if first and not v["items"]:
            v["items"].append({"name": " ".join(str(first).split())[:60], "saved": now - 1, "project": project})
        v["items"] = [x for x in v["items"] if x["name"] != name] + [{"name": name, "saved": now, "project": project}]
        v["current"] = name
        self._versions_write(id, v)
        return self.studio_versions(id)

    def studio_version_open(self, id, name):
        """Switches to a version: its project becomes the one you work on."""
        v = self._versions(id)
        x = next((x for x in v["items"] if x["name"] == name), None)
        if not x:
            raise UserError("This version is gone.")
        v["current"] = name
        self._versions_write(id, v)
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        fs.atomic_write_json(TAKES_DIR / f"{id}.studio.json", x["project"], indent=None)
        return True

    def studio_version_rename(self, id, name, new):
        new = " ".join(str(new or "").split())[:60]
        v = self._versions(id)
        if not new or any(x["name"] == new for x in v["items"]):
            raise UserError("Another version already has that name." if new else "Give the version a name.")
        for x in v["items"]:
            if x["name"] == name:
                x["name"] = new
        if v.get("current") == name:
            v["current"] = new
        self._versions_write(id, v)
        return self.studio_versions(id)

    def studio_version_delete(self, id, name):
        """Removes a version (not the one you're on)."""
        v = self._versions(id)
        if v.get("current") == name:
            raise UserError("Open another version first: this is the one you're on.")
        v["items"] = [x for x in v["items"] if x["name"] != name]
        self._versions_write(id, v)
        return self.studio_versions(id)

    def studio_layer(self, id, take, name="Layer"):
        """A take as a new layer, where it was sung."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        return self._layer_from_take(t, name)

    EXPORT_FORMATS = {"m4a": ["-c:a", "aac", "-b:a", "256k"], "wav": ["-c:a", "pcm_s24le"], "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"]}
    LOUDNESS = {"stream": -14.0, "loud": -10.0}  # integrated LUFS: streaming services' level, and louder

    def studio_export(self, id, project, fmt="m4a", loudness="", stems=False):
        """The mix as one file: the music and every track heard, with their volume, pan, place, trim and effects;
        fmt m4a, wav or mp3; loudness "" (as mixed), "stream" (-14 LUFS) or "loud" (-10 LUFS), worked out over the whole
        mix (two passes) and kept under -1 dB true peak. stems: each track as its own file instead, in a folder, all the
        same length and starting together (for another DAW); no master volume or loudness on them."""
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        fmt = fmt if fmt in self.EXPORT_FORMATS else "m4a"
        renders = {k: self.uploads.pop(v, None) for k, v in (project.pop("renders", None) or {}).items()}  # instrument tracks, played by the window
        try:
            return self._studio_export(id, s, project, fmt, loudness, stems, {k: v["path"] for k, v in renders.items() if v})
        finally:
            for v in renders.values():
                if v:
                    fs.delete(Path(v["path"]))

    def _studio_export(self, id, s, project, fmt, loudness, stems, renders):
        self.studio_save(id, project)
        music_p, singer_p, master = project.get("music") or {}, project.get("singer") or {"mute": True}, project.get("master") or {}
        layers = [dict(l, voice=self._tuned_voice(l)) for l in project.get("layers", []) if (TAKES_DIR / l.get("voice", "")).is_file()]
        singer_f = self._studio_singer(id, s, int(project.get("key") or 0))
        insts = [ln for ln in project.get("lanes") or [] if ln.get("inst") and renders.get(ln.get("key"))]
        solo = any(x.get("solo") for x in layers + insts) or music_p.get("solo") or (singer_f and singer_p.get("solo"))
        heard = lambda x: not x.get("mute") and (not solo or x.get("solo"))  # noqa: E731
        bpm = float(project.get("bpm") or 0)
        ins, parts = [], []  # parts: (filter, its label, the track it belongs to)
        end = float(s.get("duration") or 0)
        if heard(music_p):
            ins += ["-i", str(self._studio_music(id, s, int(project.get("key") or 0)))]
            parts.append((f"[0:a]aformat=channel_layouts=stereo,volume={float(music_p.get('vol', 0.85)):.3f}{studio_auto(music_p.get('auto'))}[a0]",
                          "[a0]", "Music"))
        if singer_f and heard(singer_p):
            i = len(ins) // 2
            ins += ["-i", str(singer_f)]
            pan = max(-1.0, min(1.0, float(singer_p.get("pan") or 0)))
            fx = studio_fx(singer_p, bpm, 1e9)
            f = (f"[{i}:a]aformat=channel_layouts=stereo,volume={float(singer_p.get('vol', 1)):.3f}{studio_auto(singer_p.get('auto'))}{fx},"
                 f"pan=stereo|c0={min(1.0, 1 - pan):.3f}*c0|c1={min(1.0, 1 + pan):.3f}*c1[a{i}]")
            parts.append((studio_room(singer_p, ins, f, f"[a{i}]", media.tool("ffmpeg")), f"[a{i}]", "Singer"))
        lane_names = {ln.get("key"): ln.get("name") for ln in project.get("lanes") or []}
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
            at = max(0.0, float(l.get("at") or 0))
            ms = int(at * 1000)
            length = (float(te) if te else 1e9) - ts
            if te:
                end = max(end, at + length)
            fx = studio_auto(l.get("auto"), at) + studio_fx(l, bpm, length)
            vol = float(l.get("vol", 1)) * 10 ** (max(-24.0, min(12.0, float(l.get("cgain") or 0))) / 20)  # track × the clip's own
            if l.get("stereo"):  # an imported file: kept in stereo, at its own level
                f = (f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=stereo,volume={vol:.3f}{fx},"
                     f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c1,adelay={ms}|{ms}[a{i}]")
            else:
                f = (f"[{i}:a]{trim},asetpts=PTS-STARTPTS,aformat=channel_layouts=mono,volume={vol * 1.6:.3f}{fx},"
                     f"pan=stereo|c0={lg:.3f}*c0|c1={rg:.3f}*c0,adelay={ms}|{ms}[a{i}]")
            parts.append((studio_room(l, ins, f, f"[a{i}]", media.tool("ffmpeg")), f"[a{i}]", lane_names.get(l.get("lane")) or l.get("name") or "Track"))
        for ln in insts:  # an instrument track: its notes played into a file by the window, from the song's start
            if not heard(ln):
                continue
            i = len(ins) // 2
            ins += ["-i", renders[ln["key"]]]
            pan = max(-1.0, min(1.0, float(ln.get("pan") or 0)))
            fx = studio_auto(ln.get("auto")) + studio_fx(ln, bpm, 1e9)
            f = (f"[{i}:a]aformat=channel_layouts=stereo,volume={float(ln.get('vol', 1)):.3f}{fx},"
                 f"pan=stereo|c0={min(1.0, 1 - pan):.3f}*c0|c1={min(1.0, 1 + pan):.3f}*c1[a{i}]")
            parts.append((studio_room(ln, ins, f, f"[a{i}]", media.tool("ffmpeg")), f"[a{i}]", ln.get("name") or "Instrument"))
        if not parts:
            raise UserError("Nothing to hear: every track is muted.")
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{id}-mix-{time.strftime('%Y%m%d-%H%M%S')}"
        if stems:
            return self._export_stems(name, ins, parts, fmt, end + 3)
        labels = "".join(p[1] for p in parts)
        mvol = max(0.0, min(2.0, float(master.get("vol", 1) or 0)))
        tail = f"volume={mvol:.3f}" + (",alimiter=limit=0.95" if master.get("limiter", True) and loudness not in self.LOUDNESS else "")
        graph = ";".join(p[0] for p in parts) + ";" + labels + f"amix=inputs={len(parts)}:duration=longest:normalize=0,{tail}"
        if loudness in self.LOUDNESS:
            graph += self._loudnorm(ins, graph, self.LOUDNESS[loudness])
        out = TAKES_DIR / f"{name}.{fmt}"
        w = fs.writing(out)
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", graph + "[out]",
                                  "-map", "[out]", *self.EXPORT_FORMATS[fmt], str(w.tmp)], timeout=1800)
        w.done() if code == 0 and w.tmp.exists() else w.drop()
        if code != 0 or not out.exists():
            print("studio export failed:", err[-400:])
            raise UserError("Couldn't make the mix.")
        meta = {"name": name, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": 0, "kind": "mix",
                "duration": float(s.get("duration") or 0), "key": int(project.get("key") or 0), "created": time.time()}
        if fmt == "m4a":  # the takes list plays the .m4a mixes
            fs.atomic_write(TAKES_DIR / f"{name}.json", json.dumps(meta, ensure_ascii=False))
        return {"path": str(out), "url": f"/media/takes/{out.name}"}

    def _loudnorm(self, ins, graph, target):
        """The loudness filter for a mix: measured over the whole mix first, then applied as one steady change of
        level (so the mix keeps its dynamics), the peaks kept under -1 dB."""
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "info", "-nostdin", "-y", *ins, "-filter_complex",
                                  graph + f",loudnorm=I={target}:TP=-1:LRA=20:print_format=json[out]", "-map", "[out]", "-f", "null", "-"],
                                 timeout=1800)
        try:
            m = json.loads(err[err.rindex("{"):err.rindex("}") + 1])
            return (f",loudnorm=I={target}:TP=-1:LRA=20:measured_I={m['input_i']}:measured_TP={m['input_tp']}"
                    f":measured_LRA={m['input_lra']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
        except (ValueError, KeyError):
            return f",loudnorm=I={target}:TP=-1:LRA=20"  # couldn't measure: one pass

    def _export_stems(self, name, ins, parts, fmt, length):
        groups = {}
        for f, label, track in parts:
            groups.setdefault(track, []).append((f, label))
        final = TAKES_DIR / f"{name}-stems"
        folder = fs.partial(final)  # the tracks are written in "<name>-stems.partial", renamed when all are done (F08)
        folder.mkdir(parents=True, exist_ok=True)
        graph, maps, used = [f for f, _, _ in parts], [], set()
        for k, (track, items) in enumerate(groups.items()):
            src = "".join(lb for _, lb in items) + (f"amix=inputs={len(items)}:duration=longest:normalize=0," if len(items) > 1 else "anull,")
            graph.append(f"{src}apad=whole_dur={length:.2f},atrim=end={length:.2f}[s{k}]")
            base = "".join(c if c.isalnum() or c in " -_" else "_" for c in track).strip() or f"Track {k + 1}"
            fname, n = base, 2
            while fname.lower() in used:
                fname, n = f"{base} {n}", n + 1
            used.add(fname.lower())
            maps += ["-map", f"[s{k}]", *self.EXPORT_FORMATS[fmt], str(folder / f"{k + 1:02d} {fname}.{fmt}")]
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", *ins, "-filter_complex", ";".join(graph), *maps],
                                 timeout=1800)
        if code != 0:
            print("studio stems failed:", err[-400:])
            fs.delete(folder)
            raise UserError("Couldn't make the tracks.")
        fs.finish(folder, final)
        return {"path": str(final), "stems": len(groups)}

    def studio_midi(self, id, notes, bpm=0, beat0=0, meter="4/4", name=""):
        """A track's notes (the melody's or an instrument track's) as a MIDI file next to the mixes (bar 1 on the
        song's first downbeat)."""
        from core.midi import melody_midi
        s = self.store.song(id)
        if not s:
            raise UserError("This song is no longer in the library.")
        notes = [n[:3] for n in notes or [] if len(n) >= 3 and float(n[1]) > float(n[0])]
        if not notes:
            raise UserError("There are no notes to save yet.")
        name = " ".join(str(name or "").split())[:60]
        data, pad = melody_midi(notes, float(bpm or 0), float(beat0 or 0), meter or "4/4", name or s.get("title") or "Melody")
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        tag = "".join(c if c.isalnum() else "-" for c in name).strip("-")[:30] or "melody"
        out = TAKES_DIR / f"{id}-{tag}-{time.strftime('%Y%m%d-%H%M%S')}.mid"
        fs.atomic_write(out, data)
        return {"path": str(out), "pad": pad}

    def studio_tune(self, id, take, offset, notes=None, key=0, scale=None, amount=0.7, speed=0.4):
        """A take with its pitch corrected towards the melody (core/tune.py), kept next to it as <take>.tune-<hash>.flac
        and made once for the same settings. offset: the song time of the take's start where the clip sits (clip
        start - its trim); notes: the Studio's melody [[start, end, midi]] in the song's own key; key: semitones the
        project is moved by; scale: the song's scale (pitch classes, in the moved key) for where there's no melody;
        amount and speed 0-1. Returns {"file"} (a file name in the takes folder, played and exported in place of the take)."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        src = TAKES_DIR / t["voice"]
        offset, key = float(offset or 0), int(key or 0)
        end = offset + float(t.get("duration") or 1e6)
        notes = [[round(float(a), 3), round(float(b), 3), int(m)] for a, b, m in (n[:3] for n in notes or [] if len(n) >= 3)
                 if float(b) > offset - 1 and float(a) < end + 1]
        sig = json.dumps([src.name, round(offset, 2), key, sorted(int(p) % 12 for p in scale or []), round(float(amount), 2),
                          round(float(speed), 2), notes])
        out = TAKES_DIR / f"{take}.tune-{hashlib.sha1(sig.encode()).hexdigest()[:10]}.flac"
        if out.exists():
            return {"file": out.name}
        import numpy as np
        import pitch as P
        from core.tune import correct
        sr = 44100

        def pcm(rate):
            p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(src), "-ac", "1", "-ar", str(rate),
                                "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
            return np.frombuffer(p.stdout, np.float32)
        x = pcm(sr)
        if not len(x):
            raise UserError("Couldn't read this take.")
        y, mid, _ = correct(x, sr, pcm(P.SR), offset, notes, key, scale or None, float(amount), float(speed))
        tmp = out.with_suffix(".tmp.flac")
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-",
                            "-c:a", "flac", str(tmp)], input=np.clip(y, -1, 1).astype(np.float32).tobytes(), capture_output=True,
                           timeout=600, creationflags=NO_WINDOW)
        if p.returncode != 0 or not tmp.exists():
            print("tune failed:", p.stderr[-300:])
            raise UserError("Couldn't tune this take.")
        fs.move(tmp, out)
        print(f"tune {take}: {int((mid > 0).sum() * 0.02)} s of singing, amount {amount}, speed {speed}")
        return {"file": out.name}

    @staticmethod
    def _tuned_voice(l):
        """The file a clip plays: its tuned take when it has one, else the take."""
        f = (l.get("tune") or {}).get("file")
        return f if f and (TAKES_DIR / f).is_file() else l.get("voice", "")

    def _tune_tidy(self, proj, have):
        """Tuned copies of this project's takes that no clip uses any more (other settings, a moved clip) are removed."""
        used = {(l.get("tune") or {}).get("file") for l in proj.get("layers", [])}
        for name in have:
            for f in TAKES_DIR.glob(f"{name}.tune-*.flac"):
                if f.name not in used:
                    fs.delete(f)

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
