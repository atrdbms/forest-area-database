// Lists the RF_NOTIFICATIONS Drive folder as JSON for the RF BLOCKS page.
// Deploy: Extensions/Apps Script > Deploy > New deployment > Web app,
// Execute as: Me, Who has access: Anyone. Paste the /exec URL into DOCS_API in rf-blocks/index.html.
const ROOT = '1GNA_ZpLi0tjfBgxaP6yDDTflWk4cjGrW';
const SKIP = ['thumbs.db', 'desktop.ini', '.ds_store'];

function doGet() {
  const cache = CacheService.getScriptCache();
  let body = cache.get('list');
  if (!body) {
    body = JSON.stringify(listRoot());
    if (body.length < 90000) cache.put('list', body, 300); // 5-minute cache
  }
  return ContentService.createTextOutput(body).setMimeType(ContentService.MimeType.JSON);
}

function filesOf(folder) {
  const out = [], it = folder.getFiles();
  while (it.hasNext()) {
    const f = it.next(), n = f.getName();
    if (SKIP.indexOf(n.toLowerCase()) >= 0 || f.isTrashed()) continue;
    out.push({ id: f.getId(), name: n, type: f.getMimeType(), size: f.getSize() });
  }
  return out;
}

function listRoot() {
  const root = DriveApp.getFolderById(ROOT);
  const folders = [], it = root.getFolders();
  while (it.hasNext()) {
    const fo = it.next();
    if (fo.isTrashed()) continue;
    folders.push({ id: fo.getId(), name: fo.getName(), files: filesOf(fo) });
  }
  return { updated: new Date().toISOString(), root: ROOT, files: filesOf(root), folders: folders };
}
