"""Existing cultivation and settlements inside forest compartments.

Run from encroachment/:  python pipeline/cultivation.py
Source: ESA WorldCover 2021 v200 (10 m land cover, public AWS bucket), classes
40 cropland and 50 built-up. Kept: pixels inside forest compartments (village
enclosures excluded) that are not on RoFR patta parcels and not already one of
the detected change patches. Areas of 0.5 ha or more become polygons, with
their compartment and the share that touches RoFR land, in enc/cultivation.json.
These openings were already there before the 2018-2026 change check started,
which is why that check does not flag them.
"""
import json, os
import numpy as np, scipy.ndimage as nd, rasterio
from rasterio import features as rf
from rasterio.windows import from_bounds
from shapely.geometry import shape, mapping
from shapely.ops import unary_union, transform as stf
from pyproj import Geod, Transformer

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif')
if os.path.exists('/root/.ccr/ca-bundle.crt'):
    os.environ['CURL_CA_BUNDLE'] = '/root/.ccr/ca-bundle.crt'
WC = '/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N15E078_Map.tif'
GEOD = Geod(ellps='WGS84')
TO_UTM = Transformer.from_crs(4326, 32644, always_xy=True)
MIN_HA = 0.5

def ha(g):
    return abs(GEOD.geometry_area_perimeter(g)[0]) / 1e4

B = json.load(open('enc/bounds.json'))
feats = B['compt']['features']
polys = [shape(f['geometry']).buffer(0) for f in feats]
encl = [f['properties'].get('R_BLOCK') == 'ENCL' for f in feats]
x0, y0, x1, y1 = unary_union(polys).bounds
with rasterio.open(WC) as s:
    win = from_bounds(x0, y0, x1, y1, s.transform).round_offsets().round_lengths()
    lc = s.read(1, window=win)
    T = s.window_transform(win)
H, W = lc.shape
print('worldcover window', lc.shape, flush=True)

def burn(geoms):
    geoms = [g for g in geoms if not g.is_empty]
    if not geoms:
        return np.zeros((H, W), bool)
    return rf.rasterize(((g, 1) for g in geoms), out_shape=(H, W), transform=T, fill=0, dtype='uint8').astype(bool)

cid = rf.rasterize(((p, i + 1) for i, p in enumerate(polys)), out_shape=(H, W), transform=T, fill=0, dtype='int32')
forest = (cid > 0) & ~np.array([False] + encl)[cid]
rofr_f = [f for f in json.load(open('enc/rofr.json'))['features'] if not f['properties'].get('big')] if os.path.exists('enc/rofr.json') else []
rofr_g = [shape(f['geometry']).buffer(0) for f in rofr_f]
rofr = burn(rofr_g)
known = burn([shape(p['geom']).buffer(0) for p in json.load(open('enc/patches.json'))])

out = []
for kind, cls in [('crop', 40), ('built', 50)]:
    m = forest & (lc == cls) & ~rofr & ~known
    m = nd.binary_opening(m, iterations=1)
    lab, n = nd.label(m, structure=np.ones((3, 3)))
    sizes = nd.sum(m, lab, range(1, n + 1))
    keep = np.isin(lab, np.nonzero(sizes * 0.01 >= MIN_HA * 0.8)[0] + 1)
    lab2 = np.where(keep, lab, 0).astype('int32')
    for g, v in rf.shapes(lab2, mask=lab2 > 0, transform=T, connectivity=8):
        geom = shape(g).simplify(0.00005).buffer(0)
        a = ha(geom)
        if a < MIN_HA:
            continue
        c = geom.representative_point()
        i = next((k for k, p in enumerate(polys) if not encl[k] and p.contains(c)), None)
        pr = feats[i]['properties'] if i is not None else {}
        near = [q for q in rofr_g if q.distance(geom) < 0.0002]   # ~20 m
        out.append(dict(kind=kind, area=round(a, 2), lat=round(c.y, 5), lon=round(c.x, 5),
                        compt=pr.get('R_COMPT', ''), beat=pr.get('R_BEAT', ''), section=pr.get('R_SECTION', ''),
                        range=pr.get('R_RANGE', ''), next_to_rofr=bool(near),
                        geom=json.loads(json.dumps(mapping(geom), default=float))))
# merge pieces of the same blob split by rf.shapes holes etc. are rare; sort by size
out.sort(key=lambda d: -d['area'])
for i, d in enumerate(out, 1):
    d['id'] = f"C{i:04d}"
def rnd(c):
    return [rnd(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 5), round(c[1], 5)]
for d in out:
    d['geom']['coordinates'] = rnd(d['geom']['coordinates'])
json.dump(out, open('enc/cultivation.json', 'w'), separators=(',', ':'))
for k in ['crop', 'built']:
    s = [d for d in out if d['kind'] == k]
    print(k, len(s), round(sum(d['area'] for d in s), 1), 'ha;', sum(d['next_to_rofr'] for d in s), 'next to RoFR')
import collections
r = collections.defaultdict(float)
for d in out:
    r[d['range']] += d['area']
print({k: round(v) for k, v in r.items()})
print(os.path.getsize('enc/cultivation.json'), 'bytes')
