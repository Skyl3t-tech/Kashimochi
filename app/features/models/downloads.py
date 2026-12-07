"""What the app downloads and from where: its updates, the voice model, the graphics card add-on."""
from paths import BUILD_FLAVOUR

VOCAL_MODEL_URL = "https://huggingface.co/StemSplitio/htdemucs-ft-vocals-onnx/resolve/main/htdemucs_ft_vocals_fp16weights.onnx"
VOCAL_MODEL_SHA256 = "0cbe651f535415c9d26a7bb614f7d322dd5a080fa0298f2e50f478030a994dce"
VOCAL_MODEL_SIZE = 165612636
ORT_GPU = "onnxruntime-gpu==1.24.4"  # the last line of builds made for CUDA 12, like the transcription's libraries

UPDATE_FILES = {"win32": ("Kashimochi-Setup.exe",), "darwin": ("Kashimochi-mac.dmg",)}
# Macs that can't run the main Mac build (Intel, or macOS 12-13) get their own disk image (paths.BUILD_FLAVOUR), so
# each copy updates from the same kind
if BUILD_FLAVOUR in ("mac-intel", "mac-legacy"):
    UPDATE_FILES["darwin"] = (f"Kashimochi-{BUILD_FLAVOUR}.dmg",)
# Mac: once the app has closed, swap Kashimochi.app for the one in the new disk image and open it again.
# If the app's folder can't be written to, the disk image opens instead, for dragging into Applications.
MAC_UPDATE_SCRIPT = r"""#!/bin/bash
PID="$1"; APP="$2"; DMG="$3"
for i in $(seq 1 60); do kill -0 "$PID" 2>/dev/null || break; sleep 0.5; done
MNT=$(mktemp -d)
if ! hdiutil attach -nobrowse -quiet -mountpoint "$MNT" "$DMG"; then open "$DMG"; exit 1; fi
NEW="$MNT/Kashimochi.app"; [ -d "$NEW" ] || NEW="$MNT/Lyricards.app"
if [ -w "$(dirname "$APP")" ] && [ -d "$NEW" ]; then
  # the app takes its new name (Lyricards.app becomes Kashimochi.app)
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
