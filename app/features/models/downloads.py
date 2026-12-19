"""What the app downloads and from where: its updates, the voice model, the graphics card add-on."""
from appname import OLD_UPDATE_COPIES, asset_names

VOCAL_MODEL_URL = "https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx/resolve/main/htdemucs_ft_vocals_fp16weights.onnx"
VOCAL_MODEL_SHA256 = "0cbe651f535415c9d26a7bb614f7d322dd5a080fa0298f2e50f478030a994dce"
VOCAL_MODEL_SIZE = 165612636
ORT_GPU = "onnxruntime-gpu==1.24.4"  # the last line of builds made for CUDA 12, like the transcription's libraries


def update_file_names(version, key):
    """The release files this copy can update from, best first (when a release has no update feed): the file under
    its own name for that version (appname.asset_names), then the copies under 1.x's names."""
    if not key:
        return []
    return [n for n in (asset_names(version).get(key), *OLD_UPDATE_COPIES.get(key, ())) if n]


# Mac: once the app has closed, swap the app for the one in the new disk image and open it again. The new one may
# have another name (a 1.x app becoming 2.0's): it takes that name and the old one is removed. If the app's folder
# can't be written to, the disk image opens instead, for dragging into Applications.
MAC_UPDATE_SCRIPT = r"""#!/bin/bash
PID="$1"; APP="$2"; DMG="$3"
for i in $(seq 1 60); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
MNT=$(mktemp -d)
if ! hdiutil attach -nobrowse -quiet -mountpoint "$MNT" "$DMG"; then open "$DMG"; exit 1; fi
NEW=$(find "$MNT" -maxdepth 1 -name "*.app" -type d | head -1)
if [ -w "$(dirname "$APP")" ] && [ -n "$NEW" ] && [ -d "$NEW" ]; then
  # the app takes the new one's name
  DEST="$(dirname "$APP")/$(basename "$NEW")"
  rm -rf "$APP.old" && mv "$APP" "$APP.old" && ditto "$NEW" "$DEST" && rm -rf "$APP.old"
  [ -d "$DEST" ] || mv "$APP.old" "$APP"
  APP="$DEST"
  hdiutil detach -quiet "$MNT"
  xattr -dr com.apple.quarantine "$APP" 2>/dev/null
  open "$APP"
else
  hdiutil detach -quiet "$MNT"
  open "$DMG"
fi
"""
