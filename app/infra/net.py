"""Checked downloads (F45): into <dest>.part, resumed where a cut-off try stopped, retried, and checked (size and
SHA-256) before the file takes its real name. A file that doesn't match is removed and never used."""
import hashlib
import time
import urllib.error
import urllib.request
from pathlib import Path

from appname import USER_AGENT
from infra import fs

PIECE = 1 << 20


class BadDownload(Exception):
    """The file arrived but isn't the one expected (size or SHA-256)."""


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(PIECE), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, sha256=None, size=None, retries=3, progress=None, timeout=60, headers=None):
    """Downloads url to dest; -> dest. progress(got, total) is called now and then. sha256 (hex) and size, when given,
    must match, else BadDownload. Only http(s)."""
    if not str(url).lower().startswith(("https://", "http://")):
        raise ValueError("only http(s) downloads")
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    want = (sha256 or "").lower().removeprefix("sha256:") or None
    last_err = None
    for attempt in range(max(1, retries)):
        try:
            _fetch(url, part, size, progress, timeout, headers)
            break
        except BadDownload:
            fs.delete(part)
            raise
        except (OSError, urllib.error.URLError) as e:  # cut off: the next try resumes from what arrived
            last_err = e
            time.sleep(min(8, 1.5 * (attempt + 1)))
    else:
        raise last_err
    got = part.stat().st_size
    if size and got != int(size):
        fs.delete(part)
        raise BadDownload(f"size {got}, expected {size}")
    if want and sha256_of(part) != want:
        fs.delete(part)
        raise BadDownload("the file's SHA-256 doesn't match")
    fs.move(part, dest)
    return dest


def _fetch(url, part, size, progress, timeout, headers):
    have = part.stat().st_size if part.exists() else 0
    h = {"User-Agent": USER_AGENT, **(headers or {})}
    if have:
        h["Range"] = f"bytes={have}-"
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if have and r.status != 206:  # the server sends it all again
            have = 0
        total = have + int(r.headers.get("Content-Length") or 0) or int(size or 0)
        if size and total > int(size):
            raise BadDownload(f"bigger than expected ({total} > {size})")
        got, last = have, 0.0
        with open(part, "ab" if have else "wb") as out:
            while True:
                chunk = r.read(PIECE)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if size and got > int(size):
                    raise BadDownload("bigger than expected")
                if progress and time.time() - last > 0.4:
                    last = time.time()
                    progress(got, total)
        if total and got < total:
            raise OSError("the download stopped early")
