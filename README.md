# Amrabad Tiger Reserve – Forest Area Database

Static website, served with GitHub Pages.

- `index.html` – Amrabad TR forest area site: compartment area register (613 compartments, read live from the "Area statement" Google Sheet each time the page opens, with a built-in copy as offline fallback), area map, data checks.
- `encroachment/` – satellite encroachment map: candidate clearing patches found by comparing Sentinel-2 imagery 2018–2026, with before/after image chips (`enc/chips/`) and the processing scripts (`pipeline/`).

Encroachment patches are candidates for ground verification, not confirmed encroachments.
- `rf-blocks/` – Reserve Forest block boundaries map (36 blocks from the Blocks KMZ: Amrabad, Achampet and Nagarjunsagar divisions). Click a block on the map or in the list to highlight its boundary; basemaps: Google Satellite, Google Satellite + labels, Esri satellite, street map. Data in `rf-blocks/blocks.json` (geometry, block name, division, area from the boundary).

Field verification on the encroachment page: officers press Verify on any area and enter what is on the ground. Entries go through the Beat Information Book saving script (`atr-dbms/bib/apps-script/Code.gs`) to the tab "Forest cover change (FCC) points" of the BIB records sheet, one row per verification. The page reads back only the latest finding, status, officer and date per area; occupant names and patta numbers stay in the sheet.

Village survey maps: `survey/survey.json` holds the parcels of 106 village survey maps with their survey numbers, and `survey/survey.js` draws them as the layer "Village survey numbers" on the area map, the encroachment map and the RoFR map (atr-rofr loads it from here). A parcel with survey number 0 or blank is not valid.

Beat wise balance encroachment (`encroachment/enc/balance.json`, `balance_map.json`): occupied land inside the forest compartments, less RoFR pattas, less valid survey numbers. All of these files are made by `encroachment/pipeline/survey.py FOLDER_WITH_KMZ_FILES`; run it again when new village maps come or when the cultivation, clearing or RoFR data change. The weekly alerts are not in the balance.
