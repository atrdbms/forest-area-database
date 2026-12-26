# Amrabad Tiger Reserve – Forest Area Database

Static website, served with GitHub Pages.

- `index.html` – Amrabad TR forest area site: compartment area register (613 compartments, read live from the "Area statement" Google Sheet each time the page opens, with a built-in copy as offline fallback), area map, data checks.
- `encroachment/` – satellite encroachment map: candidate clearing patches found by comparing Sentinel-2 imagery 2018–2026, with before/after image chips (`enc/chips/`) and the processing scripts (`pipeline/`).

Encroachment patches are candidates for ground verification, not confirmed encroachments.
- `rf-blocks/` – Reserve Forest block boundaries map (36 blocks from the Blocks KMZ: Amrabad, Achampet and Nagarjunsagar divisions). Click a block on the map or in the list to highlight its boundary; basemaps: Google Satellite, Google Satellite + labels, Esri satellite, street map. Data in `rf-blocks/blocks.json` (geometry, block name, division, area from the boundary).

Field verification on the encroachment page: officers press Verify on any area and enter what is on the ground. Entries go through the Beat Information Book saving script (`atr-dbms/bib/apps-script/Code.gs`) to the tab "Forest cover change (FCC) points" of the BIB records sheet, one row per verification. The page reads back only the latest finding, status, officer and date per area; occupant names and patta numbers stay in the sheet.
