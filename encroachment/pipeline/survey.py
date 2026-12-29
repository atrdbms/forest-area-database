"""Village survey maps: the survey-number layer and the beat-wise balance encroachment.

Run from encroachment/:  python pipeline/survey.py FOLDER_WITH_KMZ_FILES
Needs: shapely>=2, pyproj, numpy, rasterio. Run it again after cultivation.py or rofr.py, or when new village maps come.

A parcel is valid when it has a survey number. Blank or 0 (roads, streams, village sites, "NA", "Not visible") is not valid.
Beat-wise, inside the forest compartments (village enclosures left out), every piece of land counted once:
  occupied = existing cultivation and built-up (cultivation.json) + clearings (patches.json) + fields on RoFR pattas
  balance  = occupied - RoFR pattas - land in valid survey numbers (outside the pattas)
  nomap    = the part of the balance where no village survey map was given, so survey numbers could not be checked
"big" = the part of the survey-number land that lies in numbers of 100 ha or more, half or more inside the forest
compartments. These look like the forest block itself written in the village record, so the page can count them as balance.

Writes ../survey/survey.json (layer for all three sites), enc/balance.json (table), enc/balance_map.json (balance land).
Coordinates are whole numbers of 0.00001 degree, each point as the difference from the one before it.
"""
import glob, html, json, os, re, sys, zipfile
import xml.etree.ElementTree as ET
import numpy as np, pyproj, rasterio, shapely
from collections import defaultdict
from rasterio import features as rf
from rasterio.windows import from_bounds
from shapely import make_valid
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

if os.path.exists('/root/.ccr/ca-bundle.crt'):
    os.environ['CURL_CA_BUNDLE'] = '/root/.ccr/ca-bundle.crt'
os.environ['GDAL_DISABLE_READDIR_ON_OPEN'] = 'EMPTY_DIR'
WC = '/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N15E078_Map.tif'
N = '{http://www.opengis.net/kml/2.2}'
BIG_HA, BIG_SHARE = 100, 0.5
FWD = pyproj.Transformer.from_crs(4326, 32644, always_xy=True)
INV = pyproj.Transformer.from_crs(32644, 4326, always_xy=True)
utm = lambda g: shapely.transform(g, lambda a: np.column_stack(FWD.transform(a[:, 0], a[:, 1])))
deg = lambda g: shapely.transform(g, lambda a: np.column_stack(INV.transform(a[:, 0], a[:, 1])))
ha = lambda g: g.area / 1e4


def poly(g):
    g = make_valid(g)
    if g.geom_type == 'GeometryCollection':
        g = unary_union([x for x in g.geoms if 'Polygon' in x.geom_type])
    return g


def parcels(folder):
    out = []
    order = lambda p: int(re.match(r'\d+', os.path.basename(p))[0])
    for f in sorted(glob.glob(os.path.join(folder, '*.kmz')), key=order):
        z = zipfile.ZipFile(f)
        root = ET.fromstring(z.read(next(n for n in z.namelist() if n.lower().endswith('.kml'))))
        for pm in root.iter(N + 'Placemark'):
            pg = []
            for p in pm.iter(N + 'Polygon'):
                rings = [[tuple(map(float, t.split(',')[:2])) for t in c.text.split()] for c in p.iter(N + 'coordinates')]
                if rings and len(rings[0]) > 3:
                    pg.append(poly(Polygon(rings[0], [r for r in rings[1:] if len(r) > 3])))
            if not pg:
                continue
            c = re.findall(r'<td>([^<]*)</td>', pm.findtext(N + 'description') or '')
            c = c[len(c) % 2:]
            a = {k: html.unescape(v).strip() for k, v in zip(c[::2], c[1::2])}
            no = a.get('Parcel_num', '').replace('\\', '/').rstrip('/')
            out.append(dict(village=a.get('V_Name') or pm.findtext(N + 'name'), mandal=a.get('NEWMAND4', ''), file=os.path.basename(f)[:-4],
                            no='' if no in ('0', '') else no, note=a.get('Remarks', ''), g=utm(unary_union(pg))))
    return out


def pack(g, tol):
    """Polygon(s) in UTM -> [[ring, hole, ...], ...], each ring [x0, y0, dx, dy, ...] in 0.00001 degree."""
    g = deg(g.simplify(tol))
    res = []
    for p in getattr(g, 'geoms', [g]):
        if p.geom_type != 'Polygon' or p.is_empty:
            continue
        rs = []
        for r in [p.exterior, *p.interiors]:
            q = np.round(np.asarray(r.coords)[:-1, :2] * 1e5).astype(int)
            q = q[np.r_[True, np.any(np.diff(q, axis=0) != 0, axis=1)]]
            if len(q) >= 3:
                rs.append(np.vstack([q[:1], np.diff(q, axis=0)]).ravel().tolist())
            elif r is p.exterior:
                break
        if rs:
            res.append(rs)
    return res


def main(folder):
    S = parcels(folder)
    F = json.load(open('enc/bounds.json'))['compt']['features']
    R = [poly(shape(f['geometry'])) for f in json.load(open('enc/rofr.json'))['features'] if not f['properties'].get('big')]
    beats, enclosures = defaultdict(list), []
    for f in F:
        q, g = f['properties'], utm(poly(shape(f['geometry'])))
        if q.get('R_BLOCK') == 'ENCL':
            enclosures.append(g)
        else:
            beats[(q['R_DIVISION'], q['R_RANGE'], q['R_SECTION'], q['R_BEAT'])].append(g)
    beats = {k: unary_union(v) for k, v in beats.items()}
    forest = unary_union(list(beats.values()))
    rofr = unary_union([utm(g) for g in R])

    # fields on RoFR pattas: cultivation.json leaves them out, so they are read again from the same land-cover map
    b = unary_union([shape(f['geometry']).envelope for f in F]).bounds
    with rasterio.open(WC) as s:
        w = from_bounds(*b, s.transform).round_offsets().round_lengths()
        lc, T = s.read(1, window=w), s.window_transform(w)
    m = rf.rasterize(((g, 1) for g in R), out_shape=lc.shape, transform=T, fill=0, dtype='uint8', all_touched=True).astype(bool) & np.isin(lc, [40, 50])
    on_rofr = unary_union([utm(shape(g)) for g, _ in rf.shapes(m.astype('uint8'), mask=m, transform=T)]).intersection(rofr)
    seen = [utm(poly(shape(x['geom']))) for n in ('cultivation', 'patches') for x in json.load(open(f'enc/{n}.json'))]
    occ = unary_union(seen + [on_rofr])

    G = np.array([s['g'] for s in S], dtype=object)
    shapely.prepare(forest)
    touch = shapely.intersects(forest, G)
    inside = np.zeros(len(S))
    inside[touch] = shapely.area(shapely.intersection(G[touch], forest)) / 1e4
    size = shapely.area(G) / 1e4
    big = np.array([bool(s['no']) for s in S]) & (size >= BIG_HA) & (inside >= BIG_SHARE * size)
    ok = np.array([bool(s['no']) for s in S])
    small_u, big_u, cover = unary_union(G[ok & ~big]), unary_union(G[big]), unary_union(G)

    rows, maps = [], []
    for (dv, rg, sc, bt), g in sorted(beats.items(), key=lambda t: t[0]):
        o = occ.intersection(g)
        rest = o.difference(rofr)
        in_small = rest.intersection(small_u)
        left = rest.difference(small_u)
        in_big = left.intersection(big_u)
        bal = left.difference(big_u)
        r = dict(division=dv, range=rg, section=sc, beat=bt, forest=ha(g), covered=ha(g.intersection(cover)), occupied=ha(o),
                 rofr=ha(o.intersection(rofr)), survey=ha(in_small) + ha(in_big), big=ha(in_big), balance=ha(bal), nomap=ha(bal.difference(cover)))
        rows.append({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})
        for kind, x in ((0, bal), (1, in_big)):
            x = poly(x)
            pg = pack(unary_union([p for p in getattr(x, 'geoms', [x]) if p.area > 200]), 3) if not x.is_empty else []
            if pg:
                maps.append([len(rows) - 1, kind, pg])
    dump = lambda o, f: json.dump(o, open(f, 'w'), separators=(',', ':'), ensure_ascii=False)
    dump(dict(villages=len({s['file'] for s in S}), numbers=int(ok.sum()), blank=int((~ok).sum()), big_ha=BIG_HA, beats=rows), 'enc/balance.json')
    dump(maps, 'enc/balance_map.json')
    V, vi, P = [], {}, []
    for s, a, i, bg in zip(S, size, inside, big):
        if s['file'] not in vi:
            vi[s['file']] = len(V)
            V.append([s['village'], s['mandal'], []])
        at = np.round(np.array(deg(s['g'].representative_point()).coords[0]) * 1e5).astype(int).tolist()
        P.append([vi[s['file']], s['no'], s['note'], round(a, 2), round(i, 2), int(bg), at, pack(s['g'], 1)])
    P = [p for p in P if p[7]]
    for f, i in vi.items():   # village outline, small gaps between parcels closed
        V[i][2] = [[p[0]] for p in pack(unary_union([s['g'] for s in S if s['file'] == f]).buffer(15).buffer(-15), 10)]
    dump(dict(villages=V, parcels=P), '../survey/survey.json')
    t = {k: round(sum(r[k] for r in rows), 1) for k in ('forest', 'covered', 'occupied', 'rofr', 'survey', 'big', 'balance', 'nomap')}
    print(len(rows), 'beats', t, 'check', round(t['occupied'] - t['rofr'] - t['survey'] - t['balance'], 2))
    print(len(P), 'parcels', int(big.sum()), 'big;', *[f'{f} {os.path.getsize(f)}' for f in ('../survey/survey.json', 'enc/balance.json', 'enc/balance_map.json')])


if __name__ == '__main__':
    main(sys.argv[1])
