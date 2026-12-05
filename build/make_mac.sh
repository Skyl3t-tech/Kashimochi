#!/bin/bash
# Builds build/Lyricards.app and build/Lyricards-mac.dmg on a Mac with Apple Silicon (arm64).
# Used by .github/workflows/build.yml; can also be run by hand from the repository root: bash build/make_mac.sh
# Needs: curl, unzip, clang (Xcode command line tools), the GitHub CLI (gh) to find the Python build,
#        and the dictionaries: build/downloads/lyricards-dicts.zip (ja.db, ko.db, zh.db).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
DL="$ROOT/build/downloads"
APP="$ROOT/build/Lyricards.app"
C="$APP/Contents"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' app/server.py)
mkdir -p "$DL"
rm -rf "$APP" "$ROOT/build/Lyricards-mac.dmg" "$ROOT/build/dmg"
mkdir -p "$C/MacOS" "$C/Resources/tools"

# 1. Python 3.12: a relocatable build (python-build-standalone), with the app's packages in it.
#    Its bin/ becomes Contents/MacOS and its lib/ Contents/lib, so the app runs its own Python.
if [ ! -f "$DL/python.tar.gz" ]; then
  ASSET=$(gh release view -R astral-sh/python-build-standalone --json assets -q '.assets[].name' \
          | grep -E '^cpython-3\.12\.[0-9]+\+[0-9]+-aarch64-apple-darwin-install_only\.tar\.gz$' | head -1)
  echo "Python: $ASSET"
  gh release download -R astral-sh/python-build-standalone --pattern "$ASSET" --output "$DL/python.tar.gz"
fi
rm -rf "$DL/python" && mkdir -p "$DL/python" && tar -xzf "$DL/python.tar.gz" -C "$DL/python" --strip-components 1
"$DL/python/bin/python3" -m pip install --no-warn-script-location --disable-pip-version-check -r requirements.txt
find "$DL/python" -name "__pycache__" -type d -prune -exec rm -rf {} +
rm -rf "$DL/python/lib/python3.12/test" "$DL/python/share" "$DL/python/include"
# keep only the interpreter in bin (the other scripts point at the build machine's paths)
find "$DL/python/bin" -mindepth 1 ! -name 'python3' ! -name 'python3.12' -delete
cp -a "$DL/python/bin/." "$C/MacOS/"
cp -a "$DL/python/lib" "$C/lib"

# 2. The launcher (the app's main program)
clang -O2 -arch arm64 -mmacosx-version-min=12.0 -o "$C/MacOS/Lyricards" build/mac/launcher.c

# 3. Tools: yt-dlp (macOS build), ffmpeg (static arm64 build from ffmpeg.martin-riedl.de), deno (yt-dlp uses it for YouTube)
curl -fsSL -o "$C/Resources/tools/yt-dlp" "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_macos"
curl -fsSL -o "$DL/ffmpeg.zip" "https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release/ffmpeg.zip"
unzip -o -q "$DL/ffmpeg.zip" -d "$DL/ffmpeg" && cp "$(find "$DL/ffmpeg" -type f -name ffmpeg | head -1)" "$C/Resources/tools/ffmpeg"
curl -fsSL -o "$DL/deno.zip" "https://github.com/denoland/deno/releases/latest/download/deno-aarch64-apple-darwin.zip"
unzip -o -q "$DL/deno.zip" -d "$C/Resources/tools"
chmod +x "$C/Resources/tools/"*

# 4. Dictionaries, the app, icon, licences
unzip -o -q "$DL/lyricards-dicts.zip" -d "$C/Resources/dicts"
cp -R app "$C/Resources/app"
find "$C/Resources/app" -name "__pycache__" -type d -prune -exec rm -rf {} +
cp LICENSE THIRD_PARTY_NOTICES.md "$C/Resources/"
cp build/mac/icon.icns "$C/Resources/icon.icns"
sed "s/@VERSION@/$VERSION/g" build/mac/Info.plist > "$C/Info.plist"

# 5. Check it starts: the packages load with the bundled Python
"$C/MacOS/python3" -s -c "import faster_whisper, ctranslate2, kiwipiepy, fugashi, jieba, pypinyin, fsrs, genanki, webview, onnxruntime, numpy; print('packages ok')"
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
  if file -b "$f" | grep -q "Mach-O"; then codesign --force --sign - "$f"; fi
done
codesign --force --sign - "$APP"
codesign --verify --verbose "$APP" || echo "warning: the signature check reported a problem"

# 7. The disk image: the app and a shortcut to Applications
mkdir -p build/dmg && cp -a "$APP" build/dmg/ && ln -s /Applications build/dmg/Applications
# the app itself opens (a window on the build machine's screen) and keeps running
open "$APP" && sleep 25
if pgrep -f "Lyricards.app/Contents/MacOS/python3" > /dev/null; then echo "app ok: running"; else echo "app didn't stay open"; fi
screencapture -x build/mac-screenshot.png || true
if [ -n "${CI:-}" ]; then  # what the app is doing: its network connections and where its main thread is
  P=$(pgrep -f "Lyricards.app/Contents/MacOS/python3" | head -1 || true)
  if [ -n "$P" ]; then lsof -nP -a -p "$P" -i 2>/dev/null || true; sample "$P" 2 -mayDie 2>/dev/null | sed -n '/Call graph/,/Total number/p' | head -60 || true; fi
fi
if [ -n "${CI:-}" ] && [ -f build/mac-screenshot.png ]; then  # a small copy in the log, to look at without downloading
  sips -Z 1100 -s format jpeg -s formatOptions 70 build/mac-screenshot.png --out /tmp/shot.jpg > /dev/null && echo "SHOT-BEGIN" && base64 -i /tmp/shot.jpg && echo "SHOT-END"
fi
tail -20 "$HOME/Library/Application Support/Lyricards/data/log.txt" 2>/dev/null || true
pkill -f "Lyricards.app/Contents/MacOS/python3" || true
sleep 2
hdiutil create -volname "Lyricards" -srcfolder build/dmg -ov -format UDZO "build/Lyricards-mac.dmg"
echo "Built build/Lyricards-mac.dmg"
