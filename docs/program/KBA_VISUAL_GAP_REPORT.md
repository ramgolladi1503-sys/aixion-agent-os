# Wave 7 — KBA Genuine Visual Fidelity Comparison (Read-Only)

- **Workspace:** `/Users/madhuram/AixionLab/pilots/KBA-snapshot` (strictly read-only; **zero KBA files modified**)
- **Approved Concept References Inspected:**
  - `art/references/codex-clipboard-59fd88f1-1753-4be2-b31f-6d571470d41e.png` (golden volumetric arena, player facing net)
  - `art/references/codex-clipboard-5a0e0130-46f9-4009-8b21-26497dfb2111.png` (green-jersey jump smash cutout)
  - `art/references/codex-clipboard-a170aacc-7d2b-4d25-9707-1a122e211b48.png` (white-dress player lunge cutout)
  - `art/references/exec-52eb97c2-c16b-43f1-8771-21130c7801c1.png` (green-jersey lunge cutout)
- **Rendered Website Screenshots Inspected:**
  - `evidence/1440-000.jpg`, `evidence/390-000.jpg`, `evidence/attack-1440.jpg`, `evidence/lift-1440.jpg`, `evidence/champion-1440.jpg`, `evidence/court1440.jpg`

## Screen-by-Screen Visual Gap Matrix

| Screen / Capture | Composition & Layout | Photography & Cutout Realism | Depth, Lighting & Continuity | Typography & Contrast | Responsive / Scroll Notes | Decision |
| --- | --- | --- | --- | --- | --- | --- |
| **Hero (`1440-000.jpg`, `390-000.jpg`)** | Strong diagonal tension (`FEEL EVERY SHOT` left, shuttlecock right); clean mobile stacking at `390px` | 3D shuttlecock model looks clean but noticeably CGI compared to hero arena photo | **Gap (MEDIUM):** Dark-green gradient with flat white dot-grid floodlights lacks the volumetric golden atmosphere of `champion-1440.jpg` | Strong condensed bold italic headline + crisp chartreuse CTA pills | Clean at `1440px` and `390px`; no clipping | **NEEDS_POLISH** |
| **Phase 05 / Footwork (`lift-1440.jpg`)** | Clean horizontal lunge centering; net anchors right edge | Hyper-real player cutout (`codex-clipboard-a170aacc-...`) **clashes** with flat geometric bleachers | **Gap (HIGH):** Abrupt warm orange/brown synthetic backdrop; horizontal blurred shadow feels slightly detached/floating from forefoot | Crisp bottom-left copy; background marquee (`KBA / FEEL EVERY SHOT`) partially occluded cleanly behind athlete | Good spacing above bottom progress indicator | **FAIL_VISUAL_CONTINUITY** |
| **Phase 06 / Jump Smash (`attack-1440.jpg`)** | Dynamic mid-air pose (`codex-clipboard-5a0e0130-...`) well centered | Cutout sits like a **sticker** on flat purple vector bleachers and dot-matrix lights | **Gap (CRITICAL):** Violent purple/violet background whiplash clashes with green hero (`01`), orange (`05`), and gold volumetric (`07`) | **Gap (CRITICAL):** Lime eyebrow **`06 / JUMP SMASH`** renders **directly on top of** giant yellow marquee word **`SHOT`**, harming legibility | Bottom progress indicator clean | **FAIL_BLOCKING** |
| **Phase 07 / Champion (`champion-1440.jpg`)** | Iconic symmetrical lockup over golden arena (`codex-clipboard-59fd88f1-...`) | Seamless photographic integration & believable rim lighting | **BENCHMARK PASS:** Rich volumetric golden light shafts, atmospheric haze, dark obsidian bleachers | Centered `KBA` crest + crisp bottom-left CTA (`Start Your Journey`) | Balanced desktop framing | **PASS_BENCHMARK** |
| **Shot Explorer & Form (`court1440.jpg`)** | Clear split into warm off-white `CONTACT & ADMISSIONS` section below | Flat isometric 3D court diagram feels lower-craft than `champion-1440.jpg` | Abrupt shift from flat dark green to cream form section | **Gap (MEDIUM):** Harsh **orange focus outline** around `Rotate court` slider; legible form labels | Top-right `Replay shot` pill clips tightly against fixed header when scrolled | **NEEDS_POLISH** |

## Summary Acceptance Decision
- **Functional / Accessibility Status:** Previously passed (`booking.js`, `axe1440`, `axe390`).
- **Visual Fidelity Status:** **`NOT_ACCEPTED`**. `champion-1440.jpg` hits the target cinematic bar, while **`attack-1440.jpg`** (text collision + purple backdrop whiplash) and **`lift-1440.jpg`** (flat orange backdrop + cutout/shadow mismatch) fall materially short of the approved golden volumetric art direction.
- **Limitation:** Still screenshots were inspected directly; `.webm`/`.mp4` scrolling recordings were not frame-scrubbed in this pass.
