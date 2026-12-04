# Amrabad Tiger Reserve – Forest Area Database

Static website, served with GitHub Pages.

- `index.html` – Amrabad TR forest area site: compartment area register (613 compartments, read live from the "Area statement" Google Sheet each time the page opens, with a built-in copy as offline fallback), area map, data checks.
- `encroachment/` – satellite encroachment map: candidate clearing patches found by comparing Sentinel-2 imagery 2018–2026, with before/after image chips (`enc/chips/`) and the processing scripts (`pipeline/`).

Encroachment patches are candidates for ground verification, not confirmed encroachments.
