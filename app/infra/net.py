"""Checked downloads (F45): into <dest>.part, resumed where a cut-off try stopped, retried, and checked (size and
SHA-256, or a git blob id for Hugging Face's small files) before the file takes its real name. A file that doesn't
match is removed and never used.

Rules for every download from the internet:
- https only, redirects included (a redirect to http is refused). Plain http only to this computer (127.0.0.1,
  localhost: the local AI, the tests' stand-in server).
- A size cap: the expected size when it's known, else max_size (a download that grows past it is stopped).
- Small answers (JSON, covers) through fetch_bytes(), with their own cap.
"""
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from appname import USER_AGENT
from infra import fs

PIECE = 1 << 20
MAX_FILE = 8 << 30  # a download with no known size stops past this (models are at most a few GB)
MAX_SMALL = 8 << 20  # fetch_bytes: JSON answers and covers
LOCAL = {"127.0.0.1", "localhost", "::1"}


def check_url(url, allow_http=False):
    """Raises ValueError unless url is https (or http to this computer; allow_http: any http, for covers only)."""
    u = urllib.parse.urlsplit(str(url))
    scheme = u.scheme.lower()
    if scheme == "https" or (scheme == "http" and (allow_http or (u.hostname or "") in LOCAL)):
        return url
    raise ValueError("only https downloads")


class _Redirects(urllib.request.HTTPRedirectHandler):
    """Follows redirects only to addresses check_url() accepts."""
    allow_http = False

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl, getattr(req, "allow_http", False))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_Redirects)


def open_url(url, headers=None, timeout=60, allow_http=False):
    check_url(url, allow_http)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    req.allow_http = allow_http
    return _OPENER.open(req, timeout=timeout)


def fetch_bytes(url, max_size=MAX_SMALL, timeout=30, headers=None, allow_http=False):
    """A small answer (JSON, an image) read whole, at most max_size bytes, else ValueError."""
    with open_url(url, headers, timeout, allow_http) as r:
        n = int(r.headers.get("Content-Length") or 0)
        if n > max_size:
            raise ValueError(f"the answer is too big ({n} bytes)")
        data = r.read(max_size + 1)
    if len(data) > max_size:
        raise ValueError("the answer is too big")
    return data


def fetch_json(url, max_size=MAX_SMALL, timeout=30, headers=None):
    return json.loads(fetch_bytes(url, max_size, timeout, headers))


def git_blob_sha1(path):
    """The id git (and Hugging Face) gives a file: sha1 of "blob <size>\\0" and the bytes."""
    p = Path(path)
    h = hashlib.sha1(f"blob {p.stat().st_size}\0".encode())
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(PIECE), b""):
            h.update(chunk)
    return h.hexdigest()


class BadDownload(Exception):
    """The file arrived but isn't the one expected (size or SHA-256)."""


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(PIECE), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, dest, sha256=None, size=None, retries=3, progress=None, timeout=60, headers=None, git_sha1=None,
             max_size=MAX_FILE):
    """Downloads url to dest; -> dest. progress(got, total) is called now and then. sha256 (hex), git_sha1 (a git blob
    id) and size, when given, must match, else BadDownload. https only (check_url); never more than size or max_size."""
    check_url(url)
    dest = Path(dest)
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    want = (sha256 or "").lower().removeprefix("sha256:") or None
    last_err = None
    for attempt in range(max(1, retries)):
        have = part.stat().st_size if part.exists() else 0
        if size and have == int(size):  # all there already (the app closed before the rename): straight to the checks
            break
        if size and have > int(size):
            fs.delete(part)
        try:
            _fetch(url, part, size or None, progress, timeout, headers, max_size)
            break
        except BadDownload:
            fs.delete(part)
            raise
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code == 416:  # the range asked for isn't there (a .part that doesn't fit): start again from nothing
                fs.delete(part)
                continue
            time.sleep(min(8, 1.5 * (attempt + 1)))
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
    if git_sha1 and git_blob_sha1(part) != git_sha1.lower():
        fs.delete(part)
        raise BadDownload("the file doesn't match its published id")
    fs.move(part, dest)
    return dest


def _fetch(url, part, size, progress, timeout, headers, max_size=MAX_FILE):
    have = part.stat().st_size if part.exists() else 0
    h = dict(headers or {})
    if have:
        h["Range"] = f"bytes={have}-"
    cap = int(size) if size else int(max_size)
    with open_url(url, h, timeout) as r:
        if have and r.status != 206:  # the server sends it all again
            have = 0
        total = have + int(r.headers.get("Content-Length") or 0) or int(size or 0)
        if total > cap:
            raise BadDownload(f"bigger than expected ({total} > {cap})")
        got, last = have, 0.0
        with open(part, "ab" if have else "wb") as out:
            while True:
                chunk = r.read(PIECE)
                if not chunk:
                    break
                out.write(chunk)
                got += len(chunk)
                if got > cap:
                    raise BadDownload("bigger than expected")
                if progress and time.time() - last > 0.4:
                    last = time.time()
                    progress(got, total)
        if total and got < total:
            raise OSError("the download stopped early")


# ------------------------------------------------------------------------------ where the expected hashes come from
def github_asset(repo, tag, name):
    """(url, sha256 or None, size) of a release file on GitHub: GitHub's own digest of the asset, else the release's
    SHA256SUMS line for it. None as sha256 when the release publishes neither (the caller decides)."""
    rel = fetch_json(f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
                     headers={"Accept": "application/vnd.github+json"})
    assets = {a.get("name"): a for a in rel.get("assets") or []}
    a = assets.get(name)
    if not a:
        raise BadDownload(f"{name} is not in the {tag} release")
    d = (a.get("digest") or "").lower()
    sha = d[7:] if d.startswith("sha256:") else None
    if not sha and "SHA256SUMS" in assets:
        for line in fetch_bytes(assets["SHA256SUMS"]["browser_download_url"]).decode("utf-8", "replace").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1].lstrip("*") == name and len(parts[0]) == 64:
                sha = parts[0].lower()
    return a["browser_download_url"], sha, a.get("size") or None


def hf_files(repo):
    """Hugging Face model files: (commit, {name: {"sha256": … or None, "git_sha1": …, "size": …}}). Downloads then
    use resolve/<commit>/<name>, so the files are the ones these hashes describe."""
    info = fetch_json(f"https://huggingface.co/api/models/{repo}?blobs=true", max_size=4 << 20)
    files = {}
    for s in info.get("siblings") or []:
        lfs = s.get("lfs") or {}
        files[s["rfilename"]] = {"sha256": lfs.get("sha256"), "git_sha1": None if lfs else s.get("blobId"),
                                 "size": lfs.get("size") or s.get("size")}
    return info.get("sha") or "main", files
