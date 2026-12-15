"""Patch the sherpa-onnx Android wheels so their bundled onnxruntime cannot collide with
onnxruntime-android (the AAR) in one process.

Why: sherpa-onnx-core ships ORT 1.28.2 as sherpa_onnx/lib/libonnxruntime.so (SONAME
libonnxruntime.so). Chaquopy only pre-loads DT_NEEDED libraries found under chaquopy/lib/ in
a wheel, so _sherpa_onnx's NEEDED "libonnxruntime.so" is resolved by bionic by soname: it
gets the AAR's ORT 1.32.0 (already loaded, or found in nativeLibraryDir), which exports
only OrtGetApiBase@@VERS_1.32.0, not the VERS_1.28.2 that sherpa needs.

Fix: rename sherpa's copy to NEW (same length, so the ELF is edited in place in .dynstr:
no layout change, 16 KB alignment untouched), set its SONAME to NEW, point every sherpa
DT_NEEDED (and the matching DT_VERNEED file name) to NEW, and move the file to
chaquopy/lib/NEW so Chaquopy loads it by absolute path before _sherpa_onnx.

Usage: python patch_sherpa.py <dir with the two original wheels> <output dir>
"""

import base64
import hashlib
import os
import struct
import sys
import zipfile

OLD = b"libonnxruntime.so"
NEW = b"libonnxrt_sher.so"
assert len(OLD) == len(NEW)
SRC_LIB = "sherpa_onnx/lib/libonnxruntime.so"
DST_LIB = "chaquopy/lib/" + NEW.decode()


def patch_elf(data, name):
    data = bytearray(data)
    assert data[:4] == b"\x7fELF" and data[4] == 2 and data[5] == 1, name
    shoff, = struct.unpack_from("<Q", data, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x3A)

    def sh(i):
        return struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shentsize)

    shstr_off = sh(shstrndx)[4]
    dynstr = None
    for i in range(shnum):
        s = sh(i)
        nm = data[shstr_off + s[0]:data.index(b"\0", shstr_off + s[0])]
        if nm == b".dynstr":
            dynstr = (s[4], s[5])
    assert dynstr, f"{name}: no .dynstr"
    off, size = dynstr
    seg = data[off:off + size]
    n = seg.count(b"\0" + OLD + b"\0")
    seg = seg.replace(b"\0" + OLD + b"\0", b"\0" + NEW + b"\0")
    data[off:off + size] = seg
    print(f"  {name}: {n} .dynstr string(s) {OLD.decode()} -> {NEW.decode()}")
    return bytes(data), n


def record_line(path, blob):
    h = base64.urlsafe_b64encode(hashlib.sha256(blob).digest()).rstrip(b"=").decode()
    return f"{path},sha256={h},{len(blob)}"


def rewrite(src, dst):
    print(f"{os.path.basename(src)}:")
    with zipfile.ZipFile(src) as zin:
        items = [(i, zin.read(i.filename)) for i in zin.infolist()]
    out, record_name = [], None
    for info, blob in items:
        fn = info.filename
        if fn.endswith(".dist-info/RECORD"):
            record_name = fn
            continue
        if fn.endswith("/"):
            continue
        if fn.endswith(".so"):
            blob, n = patch_elf(blob, fn)
            assert n >= 1, f"{fn}: nothing patched"
        if fn == SRC_LIB:
            fn = DST_LIB
        out.append((fn, info, blob))
    lines = [record_line(fn, blob) for fn, _, blob in out] + [f"{record_name},,"]
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for fn, info, blob in out:
            zi = zipfile.ZipInfo(fn, info.date_time)
            zi.external_attr = info.external_attr
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, blob)
        zout.writestr(zipfile.ZipInfo(record_name, items[0][0].date_time),
                      "\n".join(lines) + "\n")


def main(src_dir, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    wheels = sorted(f for f in os.listdir(src_dir) if f.endswith(".whl"))
    assert len(wheels) == 2, wheels
    for w in wheels:
        rewrite(os.path.join(src_dir, w), os.path.join(out_dir, w))


if __name__ == "__main__":
    main(*sys.argv[1:3])
