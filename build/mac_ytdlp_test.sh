#!/bin/bash
# How long yt-dlp's two builds for the Mac take to answer: the one file (unpacks itself at each run) and the folder.
set -e
T=$(mktemp -d); cd "$T"
B=https://github.com/yt-dlp/yt-dlp/releases/download/2026.12.12
curl -sL -o one "$B/yt-dlp_macos"; curl -sL -o dir.zip "$B/yt-dlp_macos.zip"
chmod +x one; mkdir dir; unzip -q dir.zip -d dir; ls -l dir; du -sh dir one
t() { /usr/bin/time -p "$@" 2>&1 | tr '\n' ' '; echo; }
for i in 1 2 3 4; do echo "one file, run $i:"; t ./one --version; done
for i in 1 2 3 4; do echo "folder, run $i:"; t ./dir/yt-dlp_macos --version; done
