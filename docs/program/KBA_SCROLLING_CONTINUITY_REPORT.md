# Wave 8 — KBA Scrolling Continuity & Motion Report (All 9 Recordings)

- **Workspace:** `/Users/madhuram/AixionLab/pilots/KBA-snapshot` (branch `fix/wave8-visual-fidelity`, all 100 `art/references/*` and `evidence/*` hashes verified byte-for-byte unchanged)
- **Method:** Extracted duration/resolution via `ffprobe` and generated 3×2 contact sheets via `ffmpeg` for **all 9** recordings, then visually inspected every sheet.

## Recording-by-Recording Continuity Findings

| Recording | Duration | Resolution | Continuity Findings Observed in Frame Scrub |
| --- | ---: | --- | --- |
| `demo1440.webm` | `18.20s` | `1440×900` | Abrupt purple/emerald/green jumps; bottom-center **orange focus square** (`#ffab25`) hovers over the net |
| `demo390.webm` | `17.08s` | `390×844` | Abrupt **royal-blue `SPEED` frame** (`#154bff`) breaks dark-green/gold palette continuity |
| `desktop.webm` | `26.92s` | `1080×660` | Full desktop scroll baseline (included in hash verification) |
| `phone.webm` | `27.28s` | `390×844` | Mobile purple → green → dark-purple → gold jump transitions; lower-left copy crisp over dark scrims |
| `proof.webm` | `4.28s` | `800×492` | Sharp crimson `POWER` (`#d92332`) → royal blue `SPEED` (`#154bff`) → emerald `CONTROL` cuts (early prototype card style) |
| `slice.webm` | `18.68s` | `1080×660` | Dark crimson → blue → forest-green → golden transition cuts; shuttle/racket impact readable |
| `footwork.mp4` | `11.56s` | `1280×800` | **HIGH:** Arena shifts olive/tan → burnt orange → burgundy → dark purple in 11.5s; forefoot contact shadow visibly lags/detaches during lunge |
| `player-review.mp4` | `11.00s` | `1080×660` | Smooth camera sweep across net, but orange → purple arena flash clashes with athlete realism |
| `smash.mp4` | `11.56s` | `1280×800` | **CRITICAL:** Yellow marquee (`KBA / FEEL EVERY SHOT / EST. 20`) passes **directly behind** white caption `"Turn movement into power."` across mid-scroll frames 3–4 |

## Wave 8 Fixes Applied (`src/main.js` + `src/style.css`)
1. **Eliminated red/blue/orange/purple whiplash (`src/main.js:13-18`):** Harmonized `scenes` palette to `#073d2d`, `#1b241d`, `#0d2226`, `#0a3527`, `#261d12`, `#141920`, `#08090b` (aligned with `champion-1440.jpg`).
2. **Fixed caption/marquee collision (`src/style.css`):** Added `z-index: 3` + soft radial dark scrim (`.caption::before`) behind foreground copy so background marquee text never bleeds through.
3. **Atmospheric depth layer (`src/style.css`):** Added subtle golden-obsidian volumetric vignette (`#stage::after`) matching `champion-1440.jpg`.
4. **Focus ring & scroll clearance (`src/style.css`):** Replaced harsh `#ffab25` focus outline with brand `#d9ff4d` (`outline-offset: 2px`), added high-contrast `#073d2d` outline inside `.contact-stage`, and added `scroll-margin-top: 96px` on `.shot-stage`.

## Honest Motion Acceptance Limitation
- **Post-edit rendered screenshots and new video captures were NOT generated** because `KBA-snapshot` has no `node_modules` installed (`playwright` / `vite` absent in snapshot).
- Motion acceptance remains **`PENDING_POST_EDIT_RENDER_VERIFICATION`** until `npm ci && npm run build` and Playwright capture/re-inspection run on a machine or worktree with `node_modules`.
