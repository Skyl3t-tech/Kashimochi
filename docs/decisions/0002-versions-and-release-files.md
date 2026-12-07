# 0002. Version numbers and release files

Date: 2026-12-06 · Status: accepted · Decided by: V

## Context
The in-app updater compares the first three numbers of the version. Older versions look for fixed file names (1.4 for Lyricards-Setup.exe / Lyricards-mac.dmg, 1.5 accepts both names, 1.6 and later use the Kashimochi names).

## Decision
- Fewer than 10 small fixes: x.x.N. A fundamental change: x.N. 2.0 is the web or Android version.
- Never renumber to 0.x.
- Release when at least 5 fixes are queued, always with a changelog written for the GitHub release box (the updater shows it).
- Every release also carries the old file names (Lyricards-Setup.exe, Lyricards-mac.dmg), added by build.yml or aliases.yml, so older copies update by themselves.

## Consequences
- Release file names never change without keeping alias copies.
- CHANGELOG.md has an "Unreleased" section filled as changes are made.
