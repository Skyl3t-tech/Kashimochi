#!/bin/bash
# The programs the Android app runs (spec §2 tools): ffmpeg and ffprobe (FFmpeg 7.1.1 with LAME 3.100 for the mp3
# clips, GPL build: the app is GPL-3.0; the release links this script as the build options, report C) and qjs
# (QuickJS-NG, MIT: yt-dlp's JavaScript runtime for YouTube). arm64-v8a, API 24, NDK r28+ (16 KB pages by default,
# and -z max-page-size=16384 asked anyway). They ship as lib*.so so Android puts them in the native-library folder, the
# only place an app may start programs from (proven in the proof app).
#
#   bash android/tools/build_natives.sh <out folder>        (the workflow caches the result by this file's hash)
set -euo pipefail
OUT=$(realpath -m "$1")
NDK=${ANDROID_NDK_LATEST_HOME:-${ANDROID_NDK_HOME:-}}
API=24
FFMPEG=7.1.1
LAME=3.100
QJS=${QJS_TAG:-v0.10.1}
TC=$NDK/toolchains/llvm/prebuilt/linux-x86_64
CC=$TC/bin/aarch64-linux-android$API-clang
W=$(mktemp -d)
PREFIX=$W/prefix
mkdir -p "$OUT" "$PREFIX"
LDF="-Wl,-z,max-page-size=16384"
echo "NDK $NDK; ffmpeg $FFMPEG, lame $LAME, quickjs-ng $QJS"

# ---- LAME (static), for ffmpeg's mp3 encoder
cd "$W"
curl -fsSL --retry 4 -o lame.tgz "https://sourceforge.net/projects/lame/files/lame/$LAME/lame-$LAME.tar.gz/download"
tar xzf lame.tgz
cd "lame-$LAME"
CC=$CC AR=$TC/bin/llvm-ar RANLIB=$TC/bin/llvm-ranlib CFLAGS="-O2 -fPIC" ./configure --host=aarch64-linux-android \
  --prefix="$PREFIX" --disable-shared --enable-static --disable-frontend --disable-gtktest >/dev/null
make -j"$(nproc)" >/dev/null 2>&1 || { make 2>&1 | tail -n 40; exit 1; }
make install >/dev/null

# ---- FFmpeg (static programs; only what the app uses: no network, no devices, no players)
cd "$W"
curl -fsSL --retry 4 -o ffmpeg.tar.xz "https://ffmpeg.org/releases/ffmpeg-$FFMPEG.tar.xz"
tar xJf ffmpeg.tar.xz
cd "ffmpeg-$FFMPEG"
./configure --prefix="$PREFIX" --target-os=android --arch=aarch64 --cpu=armv8-a --enable-cross-compile \
  --cc="$CC" --cxx="$CC++" --ar="$TC/bin/llvm-ar" --nm="$TC/bin/llvm-nm" --ranlib="$TC/bin/llvm-ranlib" \
  --strip="$TC/bin/llvm-strip" --sysroot="$TC/sysroot" --enable-pic --enable-gpl --enable-version3 \
  --enable-libmp3lame --enable-zlib --disable-autodetect --disable-network --disable-doc --disable-ffplay \
  --disable-debug --disable-avdevice --disable-indevs --disable-outdevs --enable-static --disable-shared \
  --extra-cflags="-I$PREFIX/include -O2" --extra-ldflags="-L$PREFIX/lib $LDF" --extra-libs="-lm" >/dev/null \
  || { tail -n 60 ffbuild/config.log; exit 1; }
make -j"$(nproc)" >/dev/null 2>&1 || make 2>&1 | grep -E "error|Error" | head -n 40
cp ffmpeg "$OUT/libffmpeg.so"
cp ffprobe "$OUT/libffprobe.so"

# ---- QuickJS-NG (qjs)
cd "$W"
curl -fsSL --retry 4 -o qjs.tgz "https://github.com/quickjs-ng/quickjs/archive/refs/tags/$QJS.tar.gz"
mkdir qjs && tar xzf qjs.tgz -C qjs --strip-components=1
cmake -S qjs -B qjs-build -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" -DANDROID_ABI=arm64-v8a \
  -DANDROID_PLATFORM=android-$API -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DCMAKE_EXE_LINKER_FLAGS="$LDF" >/dev/null
# the program's target is qjs_exe (target qjs is the library); older tags: build everything
cmake --build qjs-build --target qjs_exe -j"$(nproc)" >/dev/null 2>&1 || cmake --build qjs-build -j"$(nproc)" >/dev/null
QJS_BIN=$(find qjs-build -maxdepth 2 -type f -name qjs -perm -u+x | head -n 1)
[ -n "$QJS_BIN" ] || { echo "qjs not built"; find qjs-build -maxdepth 2 -type f -perm -u+x; exit 1; }
cp "$QJS_BIN" "$OUT/libqjs.so"

"$TC/bin/llvm-strip" "$OUT"/lib*.so
echo "$FFMPEG lame-$LAME quickjs-ng-$QJS" > "$OUT/VERSIONS.txt"
ls -l "$OUT"
for f in "$OUT"/lib*.so; do
  echo "== $(basename "$f"): $("$TC/bin/llvm-readelf" -lW "$f" | awk '/LOAD/{print $NF}' | sort -u | tr '\n' ' ')"
  "$TC/bin/llvm-readelf" -dW "$f" | grep NEEDED || true
done
