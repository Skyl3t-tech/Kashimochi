# 0001. Follow the shared App Framework

Date: 2026-12-07 · Status: accepted · Decided by: V

## Context
Kashimochi grew fast. Some things worked: one place for settings and defaults, checks on every push, version rules with written release notes, translation files, logs that explain failures, a test copy before delivering, long work in separate processes. Others hurt: two very large files (`server.py` over 5,000 lines, `app.js` over 2,700), features added without a shared interface skeleton, dead code and duplication found late, and bugs from operations stopped half-way (files Windows still held open). V also wants other developers and designers to be able to join later.

## Options
1. Keep going as is, fixing problems as they appear.
2. Rewrite the app on a new structure.
3. Adopt the shared App Framework step by step, behind guard rails, with no change in behaviour.

## Decision
Option 3, in phases A to F (see ARCHITECTURE.md).

## Consequences
- Phase A: `build/checks/ratchet.py` stops the large files growing and stops new direct file operations and raw colours. New code goes into new modules.
- Every release keeps working as before while the structure changes underneath.
- The microphone overhaul (phase F) comes after the split, as it depends on it.
