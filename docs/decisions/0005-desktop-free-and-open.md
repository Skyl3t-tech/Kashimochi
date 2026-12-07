# 0005. The desktop app stays free and open source

Date: 2026-12-07 · Status: accepted · Decided by: V

## Context
V's development and monetization principles: the core of each app, everything that runs on the user's own machine, is free forever, and anything released for free never becomes paid. Paid parts, if any, are what costs money to run (sync, relay, accounts, cloud AI) or real convenience (store apps, use away from home).

## Decision
The Kashimochi desktop app stays free and open source under GPL-3.0. This settles the roadmap's open question about the desktop version after 2.0.

## Consequences
- Paid parts can only be separate services or modules written entirely by V. Code under GPL/AGPL (including FFmpeg and the `anki` package) can't go into closed parts, and outside contributions would need a contributor agreement. To check with a lawyer before charging.
- Whether the 2.0 web companion is free or paid is decided before it's released, since once free it stays free.
