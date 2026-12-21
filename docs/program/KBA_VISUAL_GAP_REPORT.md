# Wave 6 — KBA Visual Gap Report (Read-Only)

- **Workspace:** `/Users/madhuram/AixionLab/pilots/KBA-snapshot` (read-only; KBA implementation **not** modified)
- **Raw Metrics:** `total_images=124`, `concept_images=12`, `rendered_screenshots=71`, `scrolling_videos=9`
- **Approved Concept References:** `art/references/` (`codex-clipboard-59fd88f1-...png`, `codex-clipboard-5a0e0130-...png`, `codex-clipboard-a170aacc-...png`, `exec-52eb97c2-...png`)
- **Rendered Evidence Captures:** `evidence/1440-*.jpg`, `evidence/390-*.jpg`, `attack-1440/390.jpg`, `champion-1440/390.jpg`, `court1440/390.jpg`, `lift-1440/390.jpg`, `rally-1440-*.jpg`
- **Scrolling Recordings (separate cinematic continuity evidence):** `evidence/desktop.webm`, `evidence/phone.webm`, `evidence/demo1440.webm`, `evidence/demo390.webm`, `evidence/proof.webm`, `evidence/footwork.mp4`, `evidence/player-review.mp4`

## Status Separation
- **Functional / Accessibility Checks:** Previously verified (`3/3` passed: `booking.js`, `axe1440`, `axe390`).
- **Owner / Visual Acceptance:** **`NOT_ACCEPTED` (`OWNER_CHECKLIST_OPEN` — 8 unchecked items in `OWNER_APPROVAL_CHECKLIST.md`)**.

## Honest Limitations
- Automated asset inventory confirms both concept references, multi-viewport screenshots (`1440px` and `390px`), and scrolling recordings are present.
- It does **not** perform pixel-level perceptual similarity or multimodal VLM scoring of lighting, photographic realism, typography weight, or scroll pacing. Those remain explicit human/creative-director acceptance checks under `OWNER_APPROVAL_CHECKLIST.md`.
- Note: 4 distinct concept reference PNGs exist in `art/references/` (a fifth approved concept artwork, if external to this snapshot, must be provided explicitly for 5-to-5 visual comparison).
