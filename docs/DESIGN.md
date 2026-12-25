# Design

How KM's interface is built, for designers and developers. It follows the App Framework's UI/UX skeleton
(framework/app-framework.md §2, framework/ui-ux.md); this page says where KM stands against it.

## Look

Soft, round and bright, like mochi. Six flavours (Sakura, the default, Matcha, Yuzu, Ube, Sora, Kinako), each light
or dark (Kurogoma, black sesame), plus a custom accent colour, roundness and text size, all in Settings › Look.

## Design tokens

- **Source:** `app/web/tokens/tokens.json`. Edit only this file, then run `python build/tokens.py`.
- **Generated:** `app/web/tokens/tokens.css` (the CSS variables, loaded before `app.css` and `css/*.css`) and
  `app/web/tokens/palettes.js` (the flavours for the Settings swatches). The checks fail when they're out of date.
- **Primitives:** named colours by family and lightness (`sakura-62`, `kurogoma-8`, `status-41`, `white-100`).
- **Semantic names** (what components use): `accent`, `accent-2` (tint), `accent-ink` (accent text on light),
  `on-accent`, `on-status`, `bg`, `surface`, `surface-2`, `surface-3`, `text`, `text-2`, `text-3`, `line`, `good`/`good-2`,
  `warn`/`warn-2`, `bad`/`bad-2`; shapes `round`, `radius`, `radius-m`, `radius-s`, `shadow`; fonts `font`,
  `font-display`, `ko`, `ja`, `zh`; `scale` (text size).
- **Themes:** `light` holds the default values (Sakura); each flavour overrides some of them; `dark` and each flavour's
  dark accent; `custom` for a chosen accent colour. Applied with `data-palette`, `data-theme` and `data-custom` on
  `<html>` (`applyTheme()` in app.js).
- **Rule:** no raw colours in the CSS or the scripts. 165 remain in `app.css` and `css/` and 43 in the scripts (counted by
  `build/checks/ratchet.py`, which only lets the counts go down); each one moved to a semantic token lowers them.

## Component gallery

`app/web/gallery.html`: every shared piece in its states, with the flavour, light/dark and roundness switchable.
Open it at `/gallery.html` while KM runs, or straight from the file. `.github/workflows/gallery.yml` screenshots it in
all 12 flavour × light/dark combinations when the look changes (artifact "gallery").

Shared pieces (CSS classes in `app.css`, page styles in `css/`):

| Kind | Classes |
|---|---|
| Actions | `.btn` (`primary`, `tonal`, `danger`, `small`, `big`, disabled), `.icon-btn` (`on`, disabled), `.chip` (`on`), `.seg` |
| Inputs | `.input` (text, select, textarea), `.field` with label, `.switch`, `.check` (`on`), range slider |
| Layout | `.page`, `.hero`, `.card`, `.section-title`, `.list`/`.list-row`, `.word-row`, `.setting`, `.row`, `.stack` |
| Feedback | `.tag` (`accent`, `good`, `warn`, `bad`), `.progress` (`indet`), `.spin`, `.busy-note` (floating), `.toast` (`bad`), `.empty`, `.status-bar`, `.proc-row` |
| Overlays | `.scrim` + `.sheet` (`wide`), `.menu`, `.vlook-pop` (a panel opened from a button: echo, lyrics look, takes…) |

- **Mochi's messages:** `MOCHI_CHEERS` in `app/web/parts/mochi.js`, two lists (study, sing), about 10 more every 2 or 3 releases spread over both (V, 2026-12-07), each translated in every interface language. Short, kind, never a nudge to do more. At start Mochi says two, one after the other: one of each, or (half the time) both about what the last opening was mostly about (75 % of its time in Study or in Karaoke).
- **Rule: expandable banners** (V, 2026-12-07). A banner that can open shows only its title, with a small **+**
  button in its top-right corner; pressing it opens the banner and the same button becomes **−** to close it again.
  Use `xbanner(id, title, body)` (`app/web/parts/xbanner.js`): it draws the banner, handles the button and remembers
  on this computer whether each banner is open. Inside, keep it short: one line per item (icon, name, one sentence).
- **Rule: popups and menus stay inside the window.** `fitPop()` in `app.js` fits every `.vlook-pop` and `.menu` when it
  appears, when its content changes size and when the window is resized: a popup that would be cut off above its
  button opens below it (or the other way), one that would go past a side moves in, and one taller than the room it
  has scrolls inside. A new popup or menu gets one of these classes (or calls `fitPop(el)`) instead of placing itself.

Not yet as the framework asks: components are CSS classes with markup repeated in each page, not functions in one
place; hover, focus and pressed states aren't shown in the gallery (only on interaction); `.input` disabled has no
distinct look.

## Shell

KM's shell differs from the framework's: a left navigation with two sections (Study, Karaoke) switched at the top of it,
the page in the middle, side panels inside some pages, and the player at the bottom (a mini player on other pages).
There's no top bar; search lives in the Library. The window has a minimum size (980 × 640) and **no narrow
layout** on computers; phones, including the Android app, get their own (`css/phone.css`).

Pages open with `go(page, params)`; there are no routes in the address yet (`#/library`), so a page can't be linked
to or opened directly in tests.

## Pages against the screen templates

A first pass, read from the code: "yes" where the page has that state, "?" where it needs checking on screen. Common to
all: a page draws once its data has arrived (the previous page stays until then), and API errors show as toasts.

| Page (`go(…)`) | Template | Empty | Error | Loading | Notes |
|---|---|---|---|---|---|
| `home` | List | yes | toast | – | Working on, Continue |
| `library` | List | yes | toast | – | Processing panel, filters, tags |
| `song` (audio) / video page | Detail + Workspace | yes | yes (status bar) | yes (status bar) | the largest page |
| `sreview` | Detail | yes | toast | yes (AI line) | Review the song / video |
| `review` | Workspace | ? | toast | – | card review |
| `decks`, `deck` | List, Detail | yes | toast | ? | |
| `stats` | Detail | yes | ? | – | Progress |
| `settings` | Settings | – | toast | step lines | hand-written, not generated from a schema |
| `clipper` | Workspace | yes | toast | ? | video clips |
| `karaoke` | List | yes | toast | yes | Karaoke home |
| `sing` | Workspace | ? | toast | ? | the karaoke player |
| `studio` | Workspace | ? | toast | ? | |
| `kqueue`, `kplaylists`, `kplaylist` | List | yes | toast/? | – | queue and playlists |
| `ktakes`, `kstudio`, `kpractice` | List | yes | toast | – | takes, studio home, practice home |
| setup tour | Setup | – | – | – | to become Mochi's first-run guide (1.9) |

To do as pages move into modules (phase C): give each page its four states explicitly, a route, and the shared
components.

- Mochi's look and moves live in parts/mochi-anim.js (mochiFigure(mood): idle, joy, surprised, cheer, sign) and css/mochi.css; his colours are the --mochi-* tokens. Keep him an original character.
- Work in progress: a label like "Checking" ends with busy()'s animated dots on the baseline, never the … character (some fonts draw it mid-line).
- Scroll bars stay inside their box, clear of rounded corners (app.css sets it once for every scroll bar; don't restyle them per box).
- A song's menu is the same from its card and from inside the song, in each mode (Study: library card and the song's ⋯; Karaoke: Sing-page card and the singing screen's ⋯). Both come from parts/song-menu.js: add an option there, never to one of them.
- The hidden attribute always hides (app.css [hidden] rule): no per-class [hidden] fixes needed.

## Choices, buttons and movement (V, 25 Dec 2026)

- Pick one: a pill bar (`.seg`) with its background; the pill glides to the choice. Pick several: separate chips (`.chips`), no bar.
- A button's label never ends in "…" and is never cut: it goes on two lines instead.
- Each page's main action leans to the mouse (`data-tu="magnetic"`).
- What's deleted goes to the horizon (`rowGoes`, parts/song-rows.js); a list with an order is moved by a handle (`data-grip`), with arrows for the same; on a touch screen a row is swiped for its buttons, and its ⋯ opens the same ones.
- A main page says what it's for behind a small ? at its top right (parts/page-help.js, `HELP`).
