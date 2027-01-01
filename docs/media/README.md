# README media

- `current-workspace.png`: actual deployed workspace captured after the verified ribbon-orb release on 2026-12-31, at 1440×900; see `../ORB_VERIFICATION.md`.
- `opsledger-walkthrough.mp4`: 90-second, 1920×1080 derivative of the owner-provided `OpsLedger-Walkthrough-4K.mp4`. H.264/AAC with the supplied caption track and fast-start metadata. Original 4K file is unchanged and excluded from Git because it exceeds the normal 100 MB file limit.
- `frames/*.jpg`: seven stills extracted from the supplied walkthrough; no generated product screens.

The source video identifies itself as an animated interface concept with illustrative orders and no real payments. Its sample identities, order IDs and visual details differ from the deployed build. README captions preserve that distinction. Existing brand assets are referenced directly from `frontend/public/brand/`.

Frame selection from the 90-second source (approximately): workspace 4.5s, order context 13.5s, policy evidence 22.5s, human approval 31.5s, order ledger 40.5s, payment recovery 58.5s and untrusted input 76.5s. Images are 1280×720 JPEGs. No new music or other audio was added.
# Ledger catalog assets (2027-01-02)

`frontend/public/products/*.webp` contains eight original AI-generated illustrative
catalog photos, created with the built-in image-generation tool and optimized to
384px WebP (43,882 bytes total). They depict the existing fixture product types only;
they are not photographs of actual branded inventory. Prompt set: one single unbranded
mechanical keyboard, headphones, USB-C dock, ergonomic chair, portable SSD, desk lamp,
webcam and laptop stand; consistent three-quarter elevated view, pale warm-grey studio
background, softbox lighting, no text/logos/people/props. Product names and fixtures
were preserved. Images have explicit dimensions, descriptive alt text, lazy loading
and an accessible fallback. Originals remain in the local Codex generated-images store.
