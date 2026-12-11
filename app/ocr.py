"""Reads lyrics that are burnt into a video's picture.

PP-OCR text detection and recognition (PaddleOCR's models, Apache 2.0, in the ONNX
form RapidOCR publishes) on the onnxruntime the app already has. No OpenCV: frames
come from PyAV, the rest is numpy.

read_video(path, lang) -> [{"text", "start", "end", "y"}], one entry per line of text
as long as it stays on screen, in the song's own script only."""
import difflib
import hashlib
import re
import sqlite3
import unicodedata
import urllib.request
import zipfile

import numpy as np
from infra import fs
from paths import DICTS, MODELS

OCR_DIR = MODELS / "ocr"
MS = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx"
# PP-OCRv6 (small) reads Japanese, both Chinese scripts and Latin letters; Korean still needs PP-OCRv5's Korean model.
# The PP-OCRv6 pair also ships inside the rapidocr package on PyPI, used if ModelScope can't be reached.
WHEEL = ("https://files.pythonhosted.org/packages/py3/r/rapidocr/rapidocr-3.10.0-py3-none-any.whl")
FILES = {
    "det": ("PP-OCRv6_det_small.onnx", f"{MS}/PP-OCRv6/det/PP-OCRv6_det_small.onnx",
            "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f", 10_000_000),
    "rec": ("PP-OCRv6_rec_small.onnx", f"{MS}/PP-OCRv6/rec/PP-OCRv6_rec_small.onnx",
            "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884", 21_000_000),
    "rec_ko": ("korean_PP-OCRv5_rec_mobile.onnx", f"{MS}/PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx",
               "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b", 13_000_000),
}


def needed(lang):
    return ["det", "rec_ko" if lang == "ko" else "rec"]


def have(lang):
    return all((OCR_DIR / FILES[k][0]).exists() for k in needed(lang))


def download(lang, report=None):
    """Fetches the models this language needs, once (about 30 MB)."""
    OCR_DIR.mkdir(parents=True, exist_ok=True)
    keys = [k for k in needed(lang) if not (OCR_DIR / FILES[k][0]).exists()]
    total = sum(FILES[k][3] for k in keys) or 1
    done = 0
    for k in keys:
        name, url, sha, size = FILES[k]
        dest, part = OCR_DIR / name, OCR_DIR / (name + ".part")
        try:
            _fetch(url, part, sha, lambda n: report and report((done + n) / total))
        except Exception:
            if k == "rec_ko":
                raise
            _from_wheel(name, part, sha)  # ModelScope unreachable: the same file from PyPI
        part.replace(dest)
        done += size


def _fetch(url, part, sha, progress):
    req = urllib.request.Request(url, headers={"User-Agent": "Kashimochi"})
    h, got = hashlib.sha256(), 0
    with urllib.request.urlopen(req, timeout=60) as r, open(part, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
            h.update(b)
            got += len(b)
            progress(got)
    if h.hexdigest() != sha:
        fs.delete(part)
        raise RuntimeError("the download was damaged")


def _from_wheel(name, part, sha):
    whl = OCR_DIR / "rapidocr.whl.part"
    try:
        req = urllib.request.Request(_wheel_url(), headers={"User-Agent": "Kashimochi"})
        with urllib.request.urlopen(req, timeout=60) as r, open(whl, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        with zipfile.ZipFile(whl) as z, open(part, "wb") as f:
            f.write(z.read(f"rapidocr/models/{name}"))
        if hashlib.sha256(part.read_bytes()).hexdigest() != sha:
            fs.delete(part)
            raise RuntimeError("the download was damaged")
    finally:
        fs.delete(whl)


def _wheel_url():
    import json
    with urllib.request.urlopen("https://pypi.org/pypi/rapidocr/3.10.0/json", timeout=20) as r:
        for f in json.load(r)["urls"]:
            if f["filename"].endswith(".whl"):
                return f["url"]
    return WHEEL


# ---------------------------------------------------------------- image helpers

def resize(img, w, h):
    """Bilinear resize of an H×W×C uint8 image."""
    H, W = img.shape[:2]
    if (H, W) == (h, w):
        return img
    ys = (np.arange(h) + 0.5) * H / h - 0.5
    xs = (np.arange(w) + 0.5) * W / w - 0.5
    y0 = np.clip(np.floor(ys).astype(int), 0, H - 1)
    x0 = np.clip(np.floor(xs).astype(int), 0, W - 1)
    y1, x1 = np.minimum(y0 + 1, H - 1), np.minimum(x0 + 1, W - 1)
    fy = np.clip(ys - y0, 0, 1)[:, None, None]
    fx = np.clip(xs - x0, 0, 1)[None, :, None]
    a = img.astype(np.float32)
    top = a[y0][:, x0] * (1 - fx) + a[y0][:, x1] * fx
    bot = a[y1][:, x0] * (1 - fx) + a[y1][:, x1] * fx
    return (top * (1 - fy) + bot * fy).astype(np.uint8)


def _runs(mask, min_gap=1):
    """[start, end) of the True runs in a 1-D mask, joining runs closer than min_gap."""
    idx = np.flatnonzero(mask)
    if not len(idx):
        return []
    cut = np.flatnonzero(np.diff(idx) > min_gap)
    starts = np.r_[idx[0], idx[cut + 1]]
    ends = np.r_[idx[cut], idx[-1]] + 1
    return list(zip(starts.tolist(), ends.tolist()))


class Reader:
    def __init__(self, lang):
        import onnxruntime as ort
        o = ort.SessionOptions()
        o.log_severity_level = 3
        prov = ["CPUExecutionProvider"]
        self.det = ort.InferenceSession(str(OCR_DIR / FILES["det"][0]), o, providers=prov)
        self.rec = ort.InferenceSession(str(OCR_DIR / FILES[needed(lang)[1]][0]), o, providers=prov)
        chars = self.rec.get_modelmeta().custom_metadata_map["character"].split("\n")
        self.chars = ["", *chars, " "]

    # text detection: DB probability map → horizontal line boxes
    def boxes(self, img):
        H, W = img.shape[:2]
        w, h = 640, max(32, int(round(H * 640 / W / 32)) * 32)
        x = resize(img, w, h).astype(np.float32).transpose(2, 0, 1)[None] / 127.5 - 1
        prob = self.det.run(None, {"x": x})[0][0, 0]
        mask = prob > 0.3
        out = []
        for y0, y1 in _runs(mask.any(1), 2):
            band = mask[y0:y1]
            hb = y1 - y0
            for x0, x1 in _runs(band.any(0), max(4, int(hb * 1.2))):
                sub = band[:, x0:x1]
                rows = _runs(sub.any(1), 1)
                yy0, yy1 = rows[0][0] + y0, rows[-1][1] + y0
                bh, bw = yy1 - yy0, x1 - x0
                if bh < 4 or bw < bh * 0.8:
                    continue
                score = float(prob[yy0:yy1, x0:x1][mask[yy0:yy1, x0:x1]].mean())
                if score < 0.5:
                    continue
                d = bw * bh * 1.6 / (2 * (bw + bh))  # DB's unclip
                sx, sy = W / w, H / h
                out.append((max(0, int((x0 - d) * sx)), max(0, int((yy0 - d) * sy)),
                            min(W, int((x1 + d) * sx)), min(H, int((yy1 + d) * sy))))
        return out

    # text recognition: CTC over the model's character list
    def read(self, img, boxes):
        crops = [img[y0:y1, x0:x1] for x0, y0, x1, y1 in boxes]
        res = []
        for i in range(0, len(crops), 8):
            part = crops[i:i + 8]
            ratio = max(max(c.shape[1] / c.shape[0] for c in part), 320 / 48)
            W = int(48 * ratio)
            batch = np.zeros((len(part), 3, 48, W), np.float32)
            for j, c in enumerate(part):
                rw = min(W, int(np.ceil(48 * c.shape[1] / c.shape[0])))
                batch[j, :, :, :rw] = resize(c, rw, 48).astype(np.float32).transpose(2, 0, 1) / 127.5 - 1
            out = self.rec.run(None, {"x": batch})[0]
            for p in out:
                ids, conf = p.argmax(1), p.max(1)
                keep = np.r_[True, ids[1:] != ids[:-1]] & (ids != 0)
                text = "".join(self.chars[k] for k in ids[keep] if k < len(self.chars))
                res.append((text.strip(), float(conf[keep].mean()) if keep.any() else 0.0))
        return res


# ---------------------------------------------------------------- the song's own script

def _script(ch):
    o = ord(ch)
    if 0x3040 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF or 0xFF66 <= o <= 0xFF9F:
        return "kana"
    if 0x4E00 <= o <= 0x9FFF or 0x3400 <= o <= 0x4DBF or 0xF900 <= o <= 0xFAFF:
        return "han"
    if 0xAC00 <= o <= 0xD7AF or 0x1100 <= o <= 0x11FF or 0x3130 <= o <= 0x318F:
        return "hangul"
    if ch.isalpha():
        return "latin"
    return ""


def in_script(text, lang):
    """Share of the letters that belong to the song's language."""
    ok = {"ja": {"kana", "han"}, "zh": {"han"}, "ko": {"hangul", "han"}}.get(lang)
    kinds = [_script(c) for c in text]
    kinds = [k for k in kinds if k]
    if not kinds:
        return 0.0
    if ok is None:  # other languages: anything written in letters
        return 1.0
    return sum(k in ok for k in kinds) / len(kinds)


def _same(a, b):
    return a == b or difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= 0.6


def _norm(t):
    return unicodedata.normalize("NFKC", t).replace(" ", "")


# ---------------------------------------------------------------- the video

def read_video(path, lang, fps=3.0, report=None, stop=None):
    import av
    reader = Reader(lang)
    tracks, live = [], []  # a track: one line of text while it stays on screen
    step = 1.0 / fps
    with av.open(str(path)) as box:
        vs = box.streams.video[0]
        vs.thread_type = "AUTO"
        dur = float(box.duration / 1e6) if box.duration else 0.0
        W = vs.codec_context.width or 1280
        H = vs.codec_context.height or 720
        tw = min(1280, W)
        th = int(round(H * tw / W / 2)) * 2
        nxt, prev, prev_lines = 0.0, None, []
        for frame in box.decode(vs):
            if stop and stop():
                return None
            t = float(frame.pts * vs.time_base) if frame.pts is not None else nxt
            if t + 1e-3 < nxt:
                continue
            nxt = t + step
            img = frame.to_ndarray(width=tw, height=th, format="bgr24")
            small = img[::8, ::8].astype(np.int16)
            if prev is not None and np.abs(small - prev).mean() < 1.5:
                lines = prev_lines  # the picture hasn't changed: same text
            else:
                bx = reader.boxes(img)
                lines = []
                for b, (text, conf) in zip(bx, reader.read(img, bx) if bx else []):
                    text = _norm(text)
                    if conf >= 0.6 and len(text) >= 2 and in_script(text, lang) >= 0.5:
                        lines.append((text, conf, (b[1] + b[3]) / 2 / th))
                prev, prev_lines = small, lines
            seen = set()
            for text, conf, y in lines:
                for k, tr in enumerate(live):
                    if k not in seen and abs(tr["y"] - y) < 0.08 and _same(tr["last"], text):
                        seen.add(k)
                        tr["end"] = t + step
                        tr["last"] = text
                        tr["votes"][text] = tr["votes"].get(text, 0) + conf
                        break
                else:
                    live.append({"start": t, "end": t + step, "y": y, "last": text, "votes": {text: conf}})
                    seen.add(len(live) - 1)
            still = []
            for k, tr in enumerate(live):
                if k in seen or t - tr["end"] < step * 1.5:  # one missed frame doesn't end a line
                    still.append(tr)
                else:
                    tracks.append(tr)
            live = still
            if report and dur:
                report(min(1.0, t / dur))
    tracks += live
    total = dur or max((tr["end"] for tr in tracks), default=0)
    out = []
    for tr in tracks:
        length = tr["end"] - tr["start"]
        if length < 0.6 or (total and length > max(40, total * 0.3)):
            continue  # a flash, or text that never leaves (a title, a channel's name)
        text = max(tr["votes"], key=tr["votes"].get)
        out.append({"text": text, "start": round(tr["start"], 2), "end": round(tr["end"], 2), "y": round(tr["y"], 3)})
    out.sort(key=lambda r: (round(r["start"] * 2) / 2, r["y"]))
    # the same line shown again a moment later (a fade, a flicker) is one line
    merged = []
    for r in out:
        m = merged[-1] if merged else None
        if m and _same(m["text"], r["text"]) and r["start"] - m["end"] < 1.0:
            m["end"] = max(m["end"], r["end"])
        else:
            merged.append(r)
    return tidy(merged, lang)


# ---------------------------------------------------------------- misreads (DW-12: "変わリ者とパカ", "ユ44オ")

# katakana the reader takes for their hiragana twin (not カ: inside kanji it's usually 力, as in 女子力)
LOOKALIKE = {"リ": "り", "ロ": "ろ", "ニ": "に", "ハ": "は", "ヘ": "へ", "ベ": "べ", "ペ": "ぺ", "エ": "え",
             "モ": "も", "セ": "せ", "キ": "き"}
DAKU = str.maketrans("パピプペポバビブベボ", "バビブベボパピプペポ")  # ゜ and ゛ mixed up
_JA_TEXT = r"[ぁ-ゖ一-鿿々]"


def _zipf(con, word):
    row = con.execute("SELECT zipf FROM freq WHERE word = ?", (word,)).fetchone() if con else None
    return row[0] if row else 0.0


def tidy_text(text, lang, con=None):
    """One line read from the picture, with the common misreads put right, and whether it still needs a look:
    -> (text, check). Japanese: a lone katakana look-alike inside hiragana/kanji becomes hiragana
    (変わリ者 → 変わり者); a katakana word whose ゛/゜ twin is far more common (word frequency, 2 zipf or more) is
    swapped (パカ → バカ). ja/ko/zh: one or two digits or Latin letters stuck between letters of the line's own
    script (katakana for Japanese) are flagged (ユ44オ; not "4時", "君とLOVEソング" or "사랑해 2번")."""
    if lang == "ja":
        lone = rf"(?<={_JA_TEXT})([{''.join(LOOKALIKE)}])(?={_JA_TEXT}|$)"
        text = re.sub(lone, lambda m: LOOKALIKE[m.group(1)], text)

        def swap(m):
            w = m.group(0)
            best, score = w, _zipf(con, w) + 2.0
            for i, ch in enumerate(w):
                if ch in "パピプペポバビブベボ":
                    alt = w[:i] + ch.translate(DAKU) + w[i + 1:]
                    z = _zipf(con, alt)
                    if z >= score:
                        best, score = alt, z
            return best
        if con is not None:
            text = re.sub(r"[ァ-ヺー]+", swap, text)
    own = {"ja": "ァ-ヺ", "ko": "가-힣", "zh": "一-鿿"}.get(lang)  # (Japanese: between katakana; "4時", "1つ" are fine)
    check = bool(own) and bool(re.search(rf"(?<=[{own}])[0-9０-９A-Za-zＡ-Ｚａ-ｚ]{{1,2}}(?=[{own}])", text))
    return text, check


def tidy(lines, lang):
    """tidy_text on every line: fixed text, and "check": True on the lines that still look misread."""
    db = DICTS / f"{lang}.db"
    con = None
    if lang == "ja" and db.exists():
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        except sqlite3.Error:
            con = None
    try:
        for r in lines:
            r["text"], check = tidy_text(r["text"], lang, con)
            if check:
                r["check"] = True
    finally:
        if con is not None:
            con.close()
    return lines
