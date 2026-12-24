#!/bin/bash
# Builds build/<MAC_NAME>.app and a disk image. Used by .github/workflows/build.yml; can also be run by hand from
# the repository root: bash build/make_mac.sh [main|legacy|intel]
# The name, ids, icon and version come from app/appname.py and app/version.py (build/names.py); file names:
#   main    Apple Silicon, macOS 14 and newer (the current onnxruntime and PyAV need 14)  → <SLUG>-<version>-mac-arm64.dmg
#   legacy  Apple Silicon, macOS 12 and newer                                            → <SLUG>-<version>-mac-arm64-legacy.dmg
#   intel   Intel Macs, macOS 12 and newer (run it on an Intel Mac)                     → <SLUG>-<version>-mac-intel.dmg
#   legacy and intel use older onnxruntime (1.19.2) and PyAV (14.0.1), with wheels for older macOS versions;
#   macOS 12 is the floor: ffmpeg, deno and protobuf need it (ctranslate2 alone would go to 11).
# Needs: curl, unzip, clang (Xcode command line tools), the GitHub CLI (gh) to find the Python build,
#        and the dictionaries: build/downloads/lyricards-dicts.zip (ja.db, ko.db, zh.db).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
DL="$ROOT/build/downloads"
eval "$(python3 build/names.py sh)"   # KM_MAC_NAME, KM_INSTALL_SLUG, KM_MAC_DATA_FOLDER, KM_VERSION, KM_MAC_* …
APP="$ROOT/build/$KM_MAC_NAME.app"
C="$APP/Contents"
FLAVOUR="${1:-main}"
case "$FLAVOUR" in
  main)   ARCH=arm64;  MIN=14.0; DMG="$KM_MAC_ARM64" ;;
  legacy) ARCH=arm64;  MIN=12.0; DMG="$KM_MAC_ARM64_LEGACY" ;;
  intel)  ARCH=x86_64; MIN=12.0; DMG="$KM_MAC_INTEL" ;;
  *) echo "unknown build: $FLAVOUR"; exit 1 ;;
esac
if [ "$ARCH" = arm64 ]; then PBS=aarch64; FFA=arm64; DENO=aarch64; else PBS=x86_64; FFA=amd64; DENO=x86_64; fi
[ "$(uname -m)" = "$ARCH" ] || { echo "build $FLAVOUR needs a $ARCH Mac (this one is $(uname -m))"; exit 1; }
echo "Building $DMG: $ARCH, macOS $MIN+"
mkdir -p "$DL"
rm -rf "$APP" "$ROOT/build/$DMG" "$ROOT/build/dmg"
mkdir -p "$C/MacOS" "$C/Resources/tools"

# 1. Python 3.12: a relocatable build (python-build-standalone), with the app's packages in it.
#    Its bin/ becomes Contents/MacOS and its lib/ Contents/lib, so the app runs its own Python.
PYTGZ="$DL/python-$PBS.tar.gz"
if [ ! -f "$PYTGZ" ]; then
  ASSET=$(gh release view -R astral-sh/python-build-standalone --json assets -q '.assets[].name' \
          | grep -E "^cpython-3\.12\.[0-9]+\+[0-9]+-$PBS-apple-darwin-install_only\.tar\.gz$" | head -1)
  echo "Python: $ASSET"
  gh release download -R astral-sh/python-build-standalone --pattern "$ASSET" --output "$PYTGZ"
fi
rm -rf "$DL/python" && mkdir -p "$DL/python" && tar -xzf "$PYTGZ" -C "$DL/python" --strip-components 1
PIP=("$DL/python/bin/python3" -m pip --disable-pip-version-check)
if [ "$FLAVOUR" = main ]; then
  "${PIP[@]}" install --no-warn-script-location -r requirements.txt
else
  # the same packages, but with older onnxruntime/PyAV, and every compiled
  # package taken as the wheel made for macOS 12 (pip on a newer Mac would pick wheels that need the newer macOS)
  "${PIP[@]}" install --no-warn-script-location -r requirements.txt "onnxruntime==1.19.2" "av==14.0.1"
  SP="$DL/python/lib/python3.12/site-packages"
  "${PIP[@]}" freeze --all | grep -v -E '^(pip|setuptools|wheel)==' > "$DL/frozen.txt"
  # each package into its own folder, then merged: pip --target --upgrade replaces whole top folders, so packages
  # sharing one (PyObjCTools is in pyobjc-core and in the framework packages) would wipe each other's files
  mkdir -p "$DL/old-wheels"
  while IFS= read -r req; do
    rm -rf "$DL/one-wheel"
    if "${PIP[@]}" install --quiet --no-deps --only-binary=:all: --platform "macosx_${MIN%%.*}_0_$ARCH" \
      --python-version 3.12 --implementation cp --target "$DL/one-wheel" "$req" 2>/dev/null; then
      cp -R "$DL/one-wheel/." "$DL/old-wheels/"
    else
      echo "  $req: no macOS ${MIN} wheel (kept as installed)"
    fi
  done < "$DL/frozen.txt"
  rm -rf "$DL/one-wheel"
  # swap in what was found: remove the installed copy of each of those packages, then copy the macOS 12 one
  for di in "$DL/old-wheels"/*.dist-info; do
    name=$(sed -n 's/^Name: //p' "$di/METADATA" | head -1)
    "${PIP[@]}" uninstall -y -q "$name" > /dev/null 2>&1 || true
  done
  cp -R "$DL/old-wheels/." "$SP/"
  rm -rf "$DL/old-wheels"
fi
find "$DL/python" -name "__pycache__" -type d -prune -exec rm -rf {} +
rm -rf "$DL/python/lib/python3.12/test" "$DL/python/share" "$DL/python/include"
# keep only the interpreter in bin (the other scripts point at the build machine's paths)
find "$DL/python/bin" -mindepth 1 ! -name 'python3' ! -name 'python3.12' -delete
cp -a "$DL/python/bin/." "$C/MacOS/"
cp -a "$DL/python/lib" "$C/lib"

# 2. The launcher (the app's main program)
clang -O2 -arch "$ARCH" -mmacosx-version-min="$MIN" -DAPP_NAME="\"$KM_MAC_NAME\"" -DDATA_FOLDER="\"$KM_MAC_DATA_FOLDER\"" \
  -o "$C/MacOS/$KM_INSTALL_SLUG" build/mac/launcher.c

# 3. Tools: yt-dlp (macOS build), ffmpeg (static build from ffmpeg.martin-riedl.de), deno (yt-dlp uses it for YouTube):
#    the versions and SHA-256 pinned in build/tools.json (review 22 Dec point 12), checked by build/tool_pins.py
TK=$([ "$ARCH" = arm64 ] && echo arm64 || echo x64)
python3 build/tool_pins.py get yt-dlp-mac "$C/Resources/tools/yt-dlp"
python3 build/tool_pins.py get "ffmpeg-mac-$TK" "$DL/ffmpeg.zip"
rm -rf "$DL/ffmpeg" && unzip -o -q "$DL/ffmpeg.zip" -d "$DL/ffmpeg" && cp "$(find "$DL/ffmpeg" -type f -name ffmpeg | head -1)" "$C/Resources/tools/ffmpeg"
python3 build/tool_pins.py get "deno-mac-$TK" "$DL/deno.zip"
unzip -o -q "$DL/deno.zip" -d "$C/Resources/tools"
chmod +x "$C/Resources/tools/"*

# 4. Dictionaries, the app, icon, licences
unzip -o -q "$DL/lyricards-dicts.zip" -d "$C/Resources/dicts"
[ -f "$DL/kashimochi-dict-en.zip" ] && unzip -o -q "$DL/kashimochi-dict-en.zip" -d "$C/Resources/dicts"  # English (en.db)
cp -R app "$C/Resources/app"
find "$C/Resources/app" -name "__pycache__" -type d -prune -exec rm -rf {} +
cp LICENSE THIRD_PARTY_NOTICES.md "$C/Resources/"
cp "$KM_ICON_MAC" "$C/Resources/icon.icns"
python3 build/names.py plist build/mac/Info.plist "$C/Info.plist" "$MIN"
plutil -lint "$C/Info.plist"
[ "$FLAVOUR" = main ] || echo "mac-$FLAVOUR" > "$C/Resources/build.txt"   # so it updates from its own disk image

# 4b. Everything compiled inside must run on macOS $MIN: list any program or library built for a newer one
TOO_NEW=0
while IFS= read -r -d '' f; do
  file -b "$f" | grep -q "Mach-O" || continue
  v=$(otool -l "$f" 2>/dev/null | awk '/LC_BUILD_VERSION/{b=1} b&&/minos/{print $2; exit} /LC_VERSION_MIN_MACOSX/{m=1} m&&/version/{print $2; exit}')
  [ -n "$v" ] || continue
  if [ "$(printf '%s\n%s\n' "$MIN" "$v" | sort -V | tail -1)" != "$MIN" ] && [ "$v" != "$MIN" ]; then
    echo "  needs macOS $v: ${f#$C/}"; TOO_NEW=1
  fi
done < <(find "$C" -type f \( -perm -u+x -o -name "*.so" -o -name "*.dylib" \) -print0)
if [ "$TOO_NEW" = 1 ]; then echo "Some parts need a newer macOS than $MIN (listed above)"; [ "$FLAVOUR" = main ] || exit 1; fi

# 5. Check it starts: the packages load with the bundled Python
"$C/MacOS/python3" -s -c "import faster_whisper, ctranslate2, kiwipiepy, fugashi, jieba, pypinyin, fsrs, genanki, webview, onnxruntime, numpy, anki.collection, PyObjCTools.KeyValueCoding, AppKit, WebKit, webview.platforms.cocoa; print('packages ok')"
"$C/Resources/tools/ffmpeg" -version | head -1
"$C/Resources/tools/yt-dlp" --version
# the three languages: word splitting and dictionary lookups
(cd "$C/Resources/app" && "$C/MacOS/python3" -s -c "
import lang
for code, text in (('ja', '空に歌を歌う'), ('ko', '하늘에 노래를 불러요'), ('zh', '我们一起唱歌')):
    L = lang.get(code, '$C/Resources/dicts')
    words = [w for w in L.analyze(text)]
    print(code, len(words), 'pieces;', L.lookup(text[:2] if code != 'ko' else '노래')[:1])
")
# the engine starts and answers
T=$(mktemp -d)
LYRICARDS_ROOT="$C/Resources" LYRICARDS_DATA="$T/data" LYRICARDS_MODELS="$T/models" PYTHONPYCACHEPREFIX="$T/pyc" \
  "$C/MacOS/python3" -s "$C/Resources/app/server.py" 8799 > "$T/server.log" 2>&1 &
SP=$!
for i in $(seq 1 40); do curl -s -o /dev/null http://127.0.0.1:8799/ && break; sleep 1; done
curl -sf -X POST -H "X-Token: dev" -d '{}' http://127.0.0.1:8799/api/boot | head -c 150; echo
curl -sf -X POST -H "X-Token: dev" -d '{"lang":"ja","lemma":"歌"}' http://127.0.0.1:8799/api/word | head -c 300; echo
kill $SP || true

# 6. Sign for this Mac only (ad hoc: no Apple developer account), so macOS runs it once the person allows it
xattr -cr "$APP"
#    every program and library inside first, then the app itself
find "$C" -type f \( -perm -u+x -o -name "*.so" -o -name "*.dylib" \) -print0 | while IFS= read -r -d '' f; do
  # the app's main program is signed with the app below: signed on its own, it's taken for the whole app and
  # refused while anything inside is still unsigned (on Intel, nothing comes signed)
  [ "$f" = "$C/MacOS/$KM_INSTALL_SLUG" ] && continue
  if file -b "$f" | grep -q "Mach-O"; then codesign --force --sign - "$f"; fi
done
codesign --force --sign - "$APP"
codesign --verify --verbose "$APP" || echo "warning: the signature check reported a problem"

# 7. The disk image: the app and a shortcut to Applications
mkdir -p build/dmg && cp -a "$APP" build/dmg/ && ln -s /Applications build/dmg/Applications
# the app itself opens (a window on the build machine's screen) and keeps running
open "$APP" && sleep 25
if pgrep -f "$KM_MAC_NAME.app/Contents/MacOS/python3" > /dev/null; then echo "app ok: running"; else echo "app didn't stay open"; fi
screencapture -x build/mac-screenshot.png || true
if [ -n "${CI:-}" ] && [ -f build/mac-screenshot.png ]; then  # a small copy in the log, to look at without downloading
  sips -Z 1100 -s format jpeg -s formatOptions 70 build/mac-screenshot.png --out /tmp/shot.jpg > /dev/null && echo "SHOT-BEGIN" && base64 -i /tmp/shot.jpg && echo "SHOT-END"
fi
tail -20 "$HOME/Library/Application Support/$KM_MAC_DATA_FOLDER/data/log.txt" 2>/dev/null || true
pkill -f "$KM_MAC_NAME.app/Contents/MacOS/python3" || true
sleep 2
# (GitHub's Macs sometimes answer "Resource busy" while the disk is still being scanned: tried again after a while)
for try in 1 2 3 4; do
  hdiutil create -volname "$KM_MAC_NAME" -srcfolder build/dmg -ov -format UDZO "build/$DMG" && break
  [ "$try" = 4 ] && exit 1
  sleep $((try * 15))
done
echo "Built build/$DMG"
