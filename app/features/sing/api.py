"""Singing: the app's microphone, recording takes, and how well a take follows the melody. The window's API methods (/api/<name>), mixed into server.Api."""
import json
import os
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

import media
from infra import fs, log
from infra.errors import UserError
from paths import AUDIO, KARAOKE_DIR, NO_WINDOW, TAKES_DIR


class SingApi:
    def export_take(self, name):
        """A copy of a take (or a Studio mix) into the export folder."""
        f = TAKES_DIR / f"{name}.m4a"
        if not re.fullmatch(r"[\w.\-]+", name or "") or not f.exists():
            raise UserError("Not a take.")
        try:
            m = json.loads((TAKES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            m = {}
        s = self.store.song(m.get("song") or "") or {"id": name, "title": m.get("title") or name, "artist": m.get("artist")}
        when = time.strftime("%Y-%m-%d %H.%M", time.localtime(m.get("created") or f.stat().st_mtime))
        out = self._export_name(s, f"{'mix' if m.get('kind') == 'mix' else 'take'} {when}", ".m4a")
        shutil.copyfile(f, out)
        return {"path": str(out)}

    def _engine(self):
        if getattr(self, "_eng", None) is None:
            if self.settings.get("mic_asio") and os.name == "nt":
                os.environ["SD_ENABLE_ASIO"] = "1"  # read when the audio library loads: takes effect at the next start
            import audio_engine
            self._eng = audio_engine.Engine(lambda kind, **kw: self.events.emit(kind, **kw))
        return self._eng

    def mic_devices(self):
        try:
            return self._engine().devices()
        except Exception as e:
            return {"available": False, "error": str(e), "devices": []}

    def mic_start(self, device=None, channels=None, monitor=False, echo=0.3, vol=1.0):
        eng = self._engine()
        if device in ("", -1):  # none chosen yet: the computer's own default (V, 23 Dec: "Multiple input devices found for ''")
            device = None
        try:  # the microphone by its name (its number moves when ASIO is turned on or off)
            key = self.settings.get("mic_dev_key")
            if key and device is not None:
                found = eng.device_index(key)
                if found is not None:
                    device = found
            elif device is not None:
                self.settings.update({"mic_dev_key": eng.device_key(device)})
        except Exception as e:
            print("mic: device by name:", e)
        self._mic_args = (device, channels, monitor, echo, vol)  # for mic_compare
        try:
            return self._engine().start(device, channels, monitor, echo, vol, exclusive=bool(self.settings.get("mic_exclusive")),
                                        split=self.settings.get("mic_split") is not False,
                                        out_name=self.settings.get("mic_out_name") or "")
        except Exception as e:
            print("mic start:", e)
            raise UserError(f"Couldn't open the microphone: {e}")

    def mic_set(self, monitor=None, echo=None, vol=None):
        return self._engine().set(monitor, echo, vol)

    def mic_latency(self, measure=False, quiet=False):
        """How late you hear yourself: what the sound card reports, the callback's time and lost blocks; with measure,
        the real round trip (a click out, heard back by the microphone). quiet: headphones held against the microphone.
        Provenance: tobi-engine 0.72.0, tobi_engine/sing.py lines 105–116, 141–157 and 164–191 (mic_latency, mic_sync and mic_record_stop with quiet clicks and the take's report), written by V; published under this repo's GPL-3.0 on 2026-12-19 (F38 "publish")"""
        if not getattr(self, "_eng", None) or not self._eng.running:
            raise UserError("Turn the app's microphone on first.")
        try:
            r = self._eng.measure(quiet=bool(quiet)) if measure else self._eng.latency_report()
        except RuntimeError as e:
            raise UserError(str(e))
        if measure and r.get("ms"):  # kept per microphone: takes are lined up with it (mic_record_start)
            self.settings.update({"mic_roundtrip": {**(self.settings.get("mic_roundtrip") or {}), self._eng.info["device"]: r["ms"]}})
        return r

    def _mic_compare(self):
        """The round trip measured in each way the microphone can open on Windows (one stream or two, shared or the
        microphone alone), the same microphone and output; then back to the chosen way. All in the log too."""
        if not getattr(self, "_eng", None) or not self._eng.running or not getattr(self, "_mic_args", None):
            raise UserError("Turn the app's microphone on first.")
        device, channels, monitor, echo, vol = self._mic_args
        out_name = self.settings.get("mic_out_name") or ""
        ways = [("One stream, shared", False, False), ("Two streams, shared", True, False), ("Two streams, microphone alone", True, True)]
        rows = []
        try:
            for label, split, excl in ways:
                try:
                    info = self._eng.start(device, channels, False, echo, vol, exclusive=excl, split=split, out_name=out_name)
                    r = self._eng.measure()
                    rows.append({"way": label, "ms": r.get("ms"), "reported": round((info["in"] + info["out"]) * 1000, 1),
                                 "exclusive": bool(info.get("exclusive")), "split": bool(info.get("split"))})
                except Exception as e:
                    rows.append({"way": label, "ms": None, "error": str(e)})
                print(f"audio: compare: {rows[-1]}")
        finally:
            self.mic_start(device, channels, monitor, echo, vol)
        return {"rows": rows}

    def mic_sync(self, step, lead=0.0, quiet=False):
        """Lining takes up: step "begin" just before the window plays its clicks, "end" once they've played. The
        result is kept per microphone and used for every take (mic_record_start). quiet: headphones held against the
        microphone (an earcup on it): it listens for much quieter clicks, as mic_latency(measure=True, quiet=True) does."""
        eng = getattr(self, "_eng", None)
        if not eng or not eng.running:
            raise UserError("Turn the app's microphone on first.")
        try:
            if step == "begin":
                return eng.sync_begin()
            r = eng.sync_end(quiet=bool(quiet))
        except RuntimeError as e:
            raise UserError(str(e))
        if r["ms"] is not None:  # kept without the clicks' own scheduling lead: each take adds its own
            r["ms"] = round(r["ms"] - float(lead or 0) * 1000, 1)
            self.settings.update({"mic_take_offset": {**(self.settings.get("mic_take_offset") or {}), eng.info["device"]: r["ms"]}})
        return r

    def mic_stop(self):
        if getattr(self, "_eng", None):
            self._eng.stop()
        return True

    def mic_record_start(self, id, start, out_latency=0.0, lead=0.0):
        """Starts writing your voice (song time: start). out_latency: how late the window plays the music; lead: how long
        after this call the window starts playing (Studio schedules its playback a little ahead)."""
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        path = TAKES_DIR / f"rec-{secrets.token_hex(4)}.wav"
        info = self._engine().record_start(path)
        # how late your voice reaches the take after the music you hear: measured for this microphone with the window's
        # own clicks (Measure the delay), otherwise what the sound card and the window report
        measured = (self.settings.get("mic_take_offset") or {}).get((self._engine().info or {}).get("device"))
        offset = (measured / 1000 + float(lead or 0)) if measured else float(info["in"] or 0) + float(out_latency or 0)
        print(f"take: lined up {offset * 1000:.0f} ms earlier ({'measured' if measured else 'reported'} delay)")
        self._rec = {"id": id, "start": float(start), "offset": offset, "path": path}
        return True

    def mic_record_stop(self, save=True):
        """Stops writing; the take is then mixed and listed like the window's."""
        r, self._rec = getattr(self, "_rec", None), None
        got = self._engine().record_stop()
        if not r or not got:
            return None
        if not save or got["duration"] < 1.5:
            fs.delete(Path(got["path"]))
            return None
        try:
            return self._save_take(r["id"], Path(got["path"]), start=r["start"], offset=r["offset"], duration=got["duration"],
                                   stats={k: got[k] for k in ("dropouts", "clipped", "peak") if k in got})
        finally:
            fs.delete(Path(got["path"]))  # the app's own recording (audio_engine made it)

    def save_take(self, id, token, start=0.0, offset=0.0, duration=0.0):
        """Your voice (recorded in the window from song time start, sent by /upload: token) mixed with the music you
        sang over, in its key. offset: how late the voice reached the recording (sound out + microphone in), cut from
        its start. Takes only an upload token, never a path (F39): the file used and then removed is always one that
        arrived in data/incoming/ from this caller."""
        up = self.uploads.pop(token, None)
        if not up or not self.uploads.is_incoming(up["path"]):
            raise UserError("The recording didn't arrive.")
        try:
            return self._save_take(id, Path(up["path"]), start=start, offset=offset, duration=duration)
        finally:
            fs.delete(Path(up["path"]))

    def _save_take(self, id, src, start=0.0, offset=0.0, duration=0.0, stats=None):
        """The take from a voice file the app holds (an upload or its own recording); the caller removes src. stats
        (the app's own recording): sound lost while recording (dropouts), times the voice hit the top (clipped), peak."""
        s = self.store.song(id)
        if not s or not src.is_file():
            raise UserError("The recording didn't arrive.")
        key = int(s.get("kara_key") or 0) if self._karaoke_ready(id, s) else 0
        if self._karaoke_ready(id, s):
            music = KARAOKE_DIR / (f"{id}{self._key_tag(key)}.m4a" if key and self._key_ready(id, key) else f"{id}.m4a")
        else:
            music = AUDIO / s["audio"]
        TAKES_DIR.mkdir(parents=True, exist_ok=True)
        name = f"{id}-{time.strftime('%Y%m%d-%H%M%S')}"
        out, voice = TAKES_DIR / f"{name}.m4a", TAKES_DIR / f"{name}.voice{src.suffix or '.webm'}"
        if src.suffix.lower() == ".wav":  # the app's own recording: kept as .m4a, much smaller
            voice = TAKES_DIR / f"{name}.voice.m4a"
            code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-i", str(src), "-c:a", "aac",
                                      "-b:a", "192k", str(voice)], timeout=600)
            if code != 0:
                print("take voice:", err[-200:])
                voice = TAKES_DIR / f"{name}.voice.wav"
                shutil.copyfile(src, voice)
        else:
            shutil.copyfile(src, voice)
        start, offset = max(0.0, float(start or 0)), max(0.0, min(1.0, float(offset or 0)))
        graph = (f"[0:a]aformat=channel_layouts=stereo,volume=0.85[m];[1:a]atrim=start={offset:.3f},asetpts=PTS-STARTPTS,"
                 "aformat=channel_layouts=mono,aformat=channel_layouts=stereo,volume=1.6[v];"
                 "[m][v]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.95[out]")
        code, _, err = media.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-y", "-ss", f"{start:.3f}", "-i", str(music),
                                  "-i", str(voice), "-filter_complex", graph, "-map", "[out]", "-c:a", "aac", "-b:a", "192k",
                                  str(fs.partial(out))], timeout=600)
        if code != 0 or not fs.partial(out).exists():
            log.say("sing", "take failed:", err[-300:])
            fs.delete(fs.partial(out))
            raise UserError("Couldn't save the take.")
        fs.finish(fs.partial(out), out)  # complete, then under its name (F08)
        dur = max(0.0, float(duration or 0) - offset)
        meta = {"name": name, "song": id, "title": s.get("title"), "artist": s.get("artist"), "start": start, "offset": round(offset, 4),
                "duration": round(dur, 2), "key": key, "created": time.time(), "voice": voice.name}
        meta["bleed"] = self._bleed(voice, music, start)
        meta.update({k: v for k, v in (stats or {}).items() if k in ("dropouts", "clipped", "peak")})
        fs.atomic_write(TAKES_DIR / f"{name}.json", json.dumps(meta, ensure_ascii=False))
        return self._take_out(meta)

    def _bleed(self, voice, music, start):
        """How much the microphone recorded the music as well (0 to 1): the voice compared with the music it was sung over."""
        try:
            import numpy as np

            def pcm(f, ss=0.0, t=None):
                p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{ss:.3f}", "-i", str(f),
                                    *(["-t", f"{t:.3f}"] if t else []), "-ac", "1", "-ar", "8000", "-f", "f32le", "-"],
                                   capture_output=True, timeout=120, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
                return np.frombuffer(p.stdout, np.float32)
            v = pcm(voice, 0, 30)
            m = pcm(music, max(0.0, start - 0.5), 31.5)
            n = min(len(v), len(m) - 8000)
            if n < 8000 * 3:
                return None
            v = v[:n] - v[:n].mean()
            best = 0.0
            for lag in range(0, 8000, 16):  # the music can reach the microphone up to a second later
                w = m[lag:lag + n]
                c = float(np.dot(v, w) / (np.sqrt(np.dot(v, v) * np.dot(w, w)) + 1e-9))
                best = max(best, c)
            return round(best, 3)
        except Exception as e:
            print("bleed check:", e)
            return None

    def _take_out(self, m):
        return {**m, "url": f"/media/takes/{m['name']}.m4a", "path": str(TAKES_DIR / f"{m['name']}.m4a")}

    def takes(self, id=None):
        """Your takes, newest first: all of them, or one song's."""
        out = []
        for f in TAKES_DIR.glob("*.json") if TAKES_DIR.exists() else []:
            if f.name.endswith((".studio.json", ".pitch.json")):
                continue
            try:
                m = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if m.get("name") and (not id or m.get("song") == id) and (TAKES_DIR / f"{m['name']}.m4a").exists():
                out.append(self._take_out(m))
        return sorted(out, key=lambda m: -m.get("created", 0))

    def delete_take(self, name):
        if not re.fullmatch(r"[\w.\-]+", name or "") or name.endswith(".studio"):
            raise UserError("Not a take.")
        if self._take_meta(name).get("locked"):
            raise UserError("This take is locked. Unlock it first to delete it.")
        for f in TAKES_DIR.glob(f"{name}.*"):
            fs.delete(f)
        return True

    def _take_meta(self, name):
        if not re.fullmatch(r"[\w\-][\w.\-]*", str(name or "")):
            return {}
        try:
            return json.loads((TAKES_DIR / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def take_lock(self, name, on=True):
        """Locks a take (it can't be deleted until unlocked), or unlocks it."""
        m = self._take_meta(name)
        if not m:
            raise UserError("Not a take.")
        if on:
            m["locked"] = True
        else:
            m.pop("locked", None)
        fs.atomic_write_json(TAKES_DIR / f"{name}.json", m)
        return self._take_out(m)

    def take_rename(self, name, label=""):
        """Gives a take a name of its own ("" = back to its date)."""
        m = self._take_meta(name)
        if not m:
            raise UserError("Not a take.")
        label = " ".join(str(label or "").split())[:80]
        if label:
            m["label"] = label
        else:
            m.pop("label", None)
        fs.atomic_write_json(TAKES_DIR / f"{name}.json", m)
        return self._take_out(m)

    def pitch(self, id):
        """The singer's melody (from the separated voice), one MIDI note per 20 ms (x10, 0 = none). Made once."""
        voice = KARAOKE_DIR / f"{id}.voice.m4a"
        if not voice.exists():
            return None
        cache = KARAOKE_DIR / f"{id}.pitch.json"
        import pitch as P
        if cache.exists() and cache.stat().st_mtime >= voice.stat().st_mtime:
            try:
                got = json.loads(cache.read_text(encoding="utf-8"))
                if got.get("engine", "yin") == P.engine():  # made by YIN before SwiftF0 was there: made again
                    return got
            except ValueError:
                pass
        import numpy as np
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", str(P.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        m = P.track(np.frombuffer(p.stdout, np.float32))
        out = {"hop": P.HOP / P.SR, "frames": [int(round(v * 10)) for v in m], "engine": P.engine()}
        fs.atomic_write(cache, json.dumps(out, separators=(",", ":")))
        return out

    def _melody_notes(self, id):
        """The sung notes (from the cached pitch of the separated voice; none if it isn't worked out yet), kept in
        memory while the pitch file stays the same."""
        f = KARAOKE_DIR / f"{id}.pitch.json"
        if not f.exists():
            return []
        cache = getattr(self, "_mel_cache", None) or {}
        self._mel_cache = cache
        m = f.stat().st_mtime
        if cache.get(id, (None,))[0] != m:
            try:
                import analysis as A
                pt = json.loads(f.read_text(encoding="utf-8"))
                cache[id] = (m, A.notes(pt["frames"], pt["hop"]))
            except (OSError, ValueError, KeyError):
                return []
        return cache[id][1]

    def notes_of(self, id):
        """The singer's melody as notes [[start, end, midi]] for the Studio's note lane: the one fixed by hand in
        the Studio if there is one ({"edited": true}), else the one worked out from the separated voice (always
        given as "detected": the Studio tidies it to the song's grid)."""
        import analysis as A
        pt = self.pitch(id)
        detected = A.notes(pt["frames"], pt["hop"]) if pt else []
        f = KARAOKE_DIR / f"{id}.notes.json"
        if f.exists():
            try:
                return {"notes": json.loads(f.read_text(encoding="utf-8")), "edited": True, "detected": detected}
            except ValueError:
                pass
        return {"notes": detected, "edited": False, "detected": detected}

    def notes_save(self, id, notes=None):
        """The melody fixed by hand ([[start, end, midi]]), or None to go back to the detected one."""
        f = KARAOKE_DIR / f"{id}.notes.json"
        if notes is None:
            fs.delete(f)
            return self.notes_of(id)
        clean = sorted([[round(max(0.0, float(a)), 3), round(max(float(a) + 0.03, float(b)), 3), int(round(float(m)))]
                        for a, b, m in notes if 20 <= float(m) <= 108], key=lambda n: n[0])
        KARAOKE_DIR.mkdir(parents=True, exist_ok=True)
        fs.atomic_write(f, json.dumps(clean))
        return {"notes": clean, "edited": True}

    def take_pitch(self, id, take):
        """A take's (or layer's) sung pitch, MIDI x10 per 20 ms, dated from the take's own start. Made once."""
        t = next((x for x in self.takes(id) if x["name"] == take), None)
        if not t:
            raise UserError("Not a take.")
        voice = TAKES_DIR / t["voice"]
        cache = voice.with_suffix(".pitch.json")
        import pitch as P
        if cache.exists() and cache.stat().st_mtime >= voice.stat().st_mtime:
            try:
                got = json.loads(cache.read_text(encoding="utf-8"))
                if got.get("engine", "yin") == P.engine():  # made by YIN before SwiftF0 was there: made again
                    return got
            except ValueError:
                pass
        import numpy as np
        p = subprocess.run([media.tool("ffmpeg"), "-v", "error", "-nostdin", "-i", str(voice), "-ac", "1", "-ar", str(P.SR),
                            "-f", "f32le", "-"], capture_output=True, timeout=600, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        m = P.track(np.frombuffer(p.stdout, np.float32))
        out = {"hop": P.HOP / P.SR, "frames": [int(round(v * 10)) for v in m], "engine": P.engine()}
        fs.atomic_write(cache, json.dumps(out, separators=(",", ":")))
        return out
