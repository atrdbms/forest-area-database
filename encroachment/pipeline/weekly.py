"""Weekly encroachment alert check for Amrabad TR.

Run from the encroachment/ folder:  python pipeline/weekly.py [--date YYYY-MM-DD]

What it does
  1. Finds Sentinel-2 L2A scenes (tiles 44PKC, 44QKD, 44PLC, 44QLD, public
     AWS bucket sentinel-cogs) taken since the last run. The L tiles cover the
     eastern Nagarjunasagar division.
  2. Builds three greenness (NDVI) pictures on a 20 m grid, each divided by the
     median of the surrounding forest so seasonal leaf fall cancels out:
       now        - the new scenes
       recent     - clear scenes 15 to 90 days earlier
       last year  - clear scenes within 30 days of the same date a year ago
  3. Flags forest pixels that were forest in BOTH references and are bare now.
     A patch must be bare in two separate clear looks (two scenes this week, or
     this week and a later week) before it raises an alarm; seen once it is kept
     as 'pending'. Pixels inside village enclosures, existing fields
     (enc/cultivation.json), farmland-dominated surroundings and already known
     patches are skipped, because harvest there looks like clearing.
     Every new patch is checked against the RoFR patta parcels: half or more
     on patta land -> status 'rofr' (green, no alarm); less -> rofr_frac kept
     and shown as 'part RoFR'. Very dark pixels are treated as fire scars, not
     clearings.
  4. Joins flagged pixels into patches of 0.5 to 20 ha and writes them to
     enc/alerts.json with before/after image chips in enc/alerts/.
  5. Re-checks alerts from earlier runs: still bare -> confirmed,
     green again -> dropped.
Cloud: pixels marked cloud, cirrus or shadow by the Sentinel-2 scene
classification are ignored, so in the monsoon most weeks give no answer.
"""
import argparse, datetime as dt, json, os, re, sys, time, urllib.request
import concurrent.futures as cf
import numpy as np
import scipy.ndimage as nd
import rasterio
from rasterio.windows import from_bounds
from rasterio.enums import Resampling
from rasterio import features as rf
from affine import Affine
from pyproj import Transformer
from shapely.geometry import shape, mapping, Point
from shapely.ops import unary_union, transform as stf
from PIL import Image, ImageDraw

os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',
                  GDAL_HTTP_MAX_RETRY='8', GDAL_HTTP_RETRY_DELAY='2',
                  GDAL_HTTP_MULTIRANGE='YES', GDAL_HTTP_MERGE_CONSECUTIVE_RANGES='YES')
if os.path.exists('/root/.ccr/ca-bundle.crt'):
    os.environ['CURL_CA_BUNDLE'] = '/root/.ccr/ca-bundle.crt'

BUCKET = 'https://sentinel-cogs.s3.us-west-2.amazonaws.com/'
TILES = ['P/KC', 'Q/KD', 'P/LC', 'Q/LD']
R = 20                      # grid resolution, m
PX_HA = R * R / 1e4
MIN_PX, MAX_PX = 13, 500    # 0.52 ha .. 20 ha
OUT = os.environ.get('WEEKLY_OUT', 'enc/alerts.json')     # test runs write elsewhere
CHIPS = os.environ.get('WEEKLY_CHIPS', 'enc/alerts')
TEST_KNOWN = os.environ.get('WEEKLY_TEST_KNOWN') == '1'   # test: do not mask known patches
TO_UTM = Transformer.from_crs(4326, 32644, always_xy=True)
TO_LL = Transformer.from_crs(32644, 4326, always_xy=True)


def log(*a):
    print(*a, flush=True)


def get(url):
    for i in range(6):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except Exception:
            if i == 5:
                raise
            time.sleep(2 ** i)


# ---------------------------------------------------------------- scenes
def list_scenes(tile, months):
    out = []
    for y, m in months:
        s = get(f'{BUCKET}?list-type=2&delimiter=/&prefix=sentinel-s2-l2a-cogs/44/{tile}/{y}/{m}/').decode()
        for sp in re.findall(r'<Prefix>([^<]*)</Prefix>', s)[1:]:
            mm = re.search(r'_(\d{8})_', sp)
            if mm:
                out.append(dict(tile=tile, prefix=sp, date=dt.datetime.strptime(mm.group(1), '%Y%m%d').date()))
    return out


def scene_meta(x):
    name = x['prefix'].rstrip('/').split('/')[-1]
    try:
        p = json.loads(get(BUCKET + x['prefix'] + name + '.json'))['properties']
        x['cc'] = p.get('eo:cloud_cover', 100)
        x['nd'] = p.get('s2:nodata_pixel_percentage', 0) or 0
    except Exception as e:
        x['cc'], x['nd'] = 100, 100
        log('meta failed', x['prefix'], e)
    return x


def months_between(a, b):
    out, y, m = [], a.year, a.month
    while (y, m) <= (b.year, b.month):
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


# ---------------------------------------------------------------- grid & masks
def build_grid(bounds):
    feats = [f for f in bounds['compt']['features']]
    polys = [stf(lambda a, b, z=None: TO_UTM.transform(a, b), shape(f['geometry']).buffer(0)) for f in feats]
    x0, y0, x1, y1 = unary_union(polys).bounds
    X0 = np.floor((x0 - 500) / R) * R; Y1 = np.ceil((y1 + 500) / R) * R
    X1 = np.ceil((x1 + 500) / R) * R; Y0 = np.floor((y0 - 500) / R) * R
    G = dict(X0=X0, Y1=Y1, W=int((X1 - X0) / R), H=int((Y1 - Y0) / R))
    G['T'] = Affine(R, 0, X0, 0, -R, Y1)
    cid = rf.rasterize(((p, i + 1) for i, p in enumerate(polys)), out_shape=(G['H'], G['W']),
                       transform=G['T'], fill=0, dtype='int32')
    encl = np.array([False] + [f['properties'].get('R_BLOCK') == 'ENCL' for f in feats])
    return G, feats, polys, cid, encl


def burn(G, geoms, dilate=0):
    geoms = [g for g in geoms if not g.is_empty]
    if not geoms:
        return np.zeros((G['H'], G['W']), bool)
    m = rf.rasterize(((g, 1) for g in geoms), out_shape=(G['H'], G['W']), transform=G['T'],
                     fill=0, dtype='uint8', all_touched=True).astype(bool)
    return nd.binary_dilation(m, iterations=dilate) if dilate else m


def ll_geoms(objs):
    out = []
    for o in objs:
        g = stf(lambda a, b, z=None: TO_UTM.transform(a, b), shape(o).buffer(0))
        out.append(g if not g.is_empty and np.all(np.isfinite(g.bounds)) else shape({'type': 'Polygon', 'coordinates': []}))
    return out


# ---------------------------------------------------------------- reading
def read_band(G, url, out_res=R):
    X0, Y1, W, H = G['X0'], G['Y1'], G['W'], G['H']
    X1, Y0 = X0 + W * R, Y1 - H * R
    with rasterio.open('/vsicurl/' + url) as s:
        L, Bt, Rt, T = s.bounds
        bl, bb, br, bt = max(L, X0), max(Bt, Y0), min(Rt, X1), min(T, Y1)
        if br <= bl or bt <= bb:
            return None
        win = from_bounds(bl, bb, br, bt, s.transform).round_offsets().round_lengths()
        h, w = int(round((bt - bb) / R)), int(round((br - bl) / R))
        rs = Resampling.average if s.res[0] < R else Resampling.nearest
        a = s.read(1, window=win, out_shape=(h, w), resampling=rs)
    r0, c0 = int(round((Y1 - bt) / R)), int(round((bl - X0) / R))
    full = np.zeros((H, W), a.dtype)
    hh, ww = min(h, H - r0), min(w, W - c0)
    full[r0:r0 + hh, c0:c0 + ww] = a[:hh, :ww]
    return full


def read_scene(G, x):
    """Returns NDVI (nan where cloud/no data) and red reflectance, on the grid."""
    p = BUCKET + x['prefix']
    for i in range(3):
        try:
            red = read_band(G, p + 'B04.tif')
            if red is None:
                return None
            nir = read_band(G, p + 'B8A.tif')
            scl = read_band(G, p + 'SCL.tif')
            blue = read_band(G, p + 'B02.tif')
            # scene classification misses thin cloud, haze and many shadows, so also
            # drop very bright blue (cloud/haze) and very low infrared (shadow, water)
            bad = np.isin(scl, [0, 1, 2, 3, 8, 9, 10, 11]) | (blue > 1300) | (nir < 1000)
            bad = nd.binary_dilation(bad, iterations=6)       # ~120 m round cloud edges
            ok = ~bad & (red > 0) & (nir > 0)
            r, n = red.astype('f4'), nir.astype('f4')
            ndvi = np.where(ok, (n - r) / (n + r + 1e-6), np.nan).astype('f4')
            return ndvi, np.where(ok, r, np.nan).astype('f4')
        except Exception as e:
            log('retry', x['prefix'], e)
            time.sleep(5)
    return None


def composite(G, scenes, latest_wins=False):
    """Median (or latest valid) NDVI and red over scenes."""
    nds, reds = [], []
    with cf.ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda s: read_scene(G, s), scenes))
    for s, r in sorted(zip(scenes, res), key=lambda t: t[0]['date']):
        if r is not None:
            nds.append(r[0]); reds.append(r[1])
    if not nds:
        return None, None
    if latest_wins:
        ndvi = np.full_like(nds[0], np.nan); red = np.full_like(nds[0], np.nan)
        for a, b in zip(nds, reds):
            v = ~np.isnan(a); ndvi[v] = a[v]; red[v] = b[v]
        return ndvi, red
    with np.errstate(all='ignore'):
        return np.nanmedian(np.stack(nds), 0), np.nanmedian(np.stack(reds), 0)


def relative(ndvi, forest, b=50):
    """NDVI divided by the median NDVI of forest in the surrounding ~1 km."""
    H, W = ndvi.shape
    hb, wb = -(-H // b), -(-W // b)
    A = np.where(forest, ndvi, np.nan)
    m = np.full((hb, wb), np.nan, 'f4')
    for i in range(hb):
        for j in range(wb):
            v = A[i * b:(i + 1) * b, j * b:(j + 1) * b]
            v = v[~np.isnan(v)]
            if v.size > 200:
                m[i, j] = np.median(v)
    g = np.nanmedian(A) if np.any(~np.isnan(A)) else 0.6
    wts = nd.uniform_filter((~np.isnan(m)).astype('f4'), 5)
    val = nd.uniform_filter(np.where(np.isnan(m), 0, m), 5)
    sm = np.where(wts > 0, val / np.maximum(wts, 1e-6), g)
    return ndvi / np.kron(sm, np.ones((b, b), 'f4'))[:H, :W]


# ---------------------------------------------------------------- chips
def chip(scene, geom_utm, fn):
    x0, y0, x1, y1 = geom_utm.bounds
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    half = max(600, max(x1 - x0, y1 - y0) / 2 + 300)
    bb = (cx - half, cy - half, cx + half, cy + half)
    try:
        with rasterio.open('/vsicurl/' + BUCKET + scene['prefix'] + 'TCI.tif') as s:
            a = s.read(window=from_bounds(*bb, s.transform), out_shape=(3, 240, 240), boundless=True, fill_value=0)
    except Exception as e:
        log('chip failed', fn, e)
        return False
    f = a.astype('f4'); lo, hi = np.percentile(f, 1), np.percentile(f, 99.5)
    f = np.clip((f - lo) / (hi - lo + 1e-6), 0, 1) ** 0.85 * 255
    im = Image.fromarray(np.moveaxis(f.astype('u1'), 0, -1)); dr = ImageDraw.Draw(im)
    k = 240 / (2 * half)
    for poly in (geom_utm.geoms if hasattr(geom_utm, 'geoms') else [geom_utm]):
        pts = [((px - bb[0]) * k, (bb[3] - py) * k) for px, py in poly.exterior.coords]
        dr.line(pts + [pts[0]], fill=(255, 230, 0), width=2)
    core = np.moveaxis(a[:, 60:180, 60:180], 0, -1)
    cloudy = (core.min(-1) > 170).mean() + (core.max(-1) < 25).mean()
    if cloudy > 0.15:
        return False
    im.save(fn, quality=78)
    return True


def tile_for(lat, lon):
    x, _ = TO_UTM.transform(lon, lat)
    band, row = ('Q', 'D') if lat > 16.2 else ('P', 'C')
    col = 'L' if x > 305000 else 'K'     # the K and L tiles meet at easting 300-310 km
    return f'{band}/{col}{row}'


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--date', help='run as if today were this date (YYYY-MM-DD)')
    args = ap.parse_args()
    today = dt.date.fromisoformat(args.date) if args.date else dt.date.today()

    state = json.load(open(OUT)) if os.path.exists(OUT) else {'alerts': [], 'runs': []}
    last = {t: dt.date.fromisoformat(d) for t, d in state.get('last_scene', {}).items()}
    os.makedirs(CHIPS, exist_ok=True)

    # 1. scenes
    months = months_between(today - dt.timedelta(days=95), today) + \
        months_between(today - dt.timedelta(days=400), today - dt.timedelta(days=330))
    allsc = []
    for t in TILES:
        allsc += list_scenes(t, sorted(set(months)))
    allsc = [x for x in allsc if x['date'] <= today]
    with cf.ThreadPoolExecutor(8) as ex:
        allsc = list(ex.map(scene_meta, allsc))
    allsc = [x for x in allsc if x['nd'] < 60]

    new = []
    for t in TILES:
        since = last.get(t, today - dt.timedelta(days=8))
        new += [x for x in allsc if x['tile'] == t and x['date'] > since]
    if not new:
        log('no new Sentinel-2 image since the last check; nothing to do')
        return
    usable = [x for x in new if x['cc'] < 70]
    run = dict(date=today.isoformat(), scenes=[dict(tile=x['tile'].replace('/', ''), date=x['date'].isoformat(),
                                                   cloud=round(x['cc'])) for x in sorted(new, key=lambda s: s['date'])])
    log('new scenes', run['scenes'])

    for t in TILES:
        ds = [x['date'] for x in new if x['tile'] == t]
        if ds:
            state.setdefault('last_scene', {})[t] = max(ds).isoformat()

    for a in state['alerts']:
        a['new'] = False

    if not usable:
        run['result'] = 'no_clear_image'
        log('no usable scene this week')
        finish(state, run, today)
        return

    # 2. grid, masks
    bounds = json.load(open('enc/bounds.json'))
    G, feats, polys, cid, encl = build_grid(bounds)
    forest = (cid > 0) & ~encl[cid]
    known = burn(G, ll_geoms([p['geom'] for p in json.load(open('enc/patches.json'))]), dilate=2)
    if TEST_KNOWN:
        known[:] = False
    rf_all = [f for f in json.load(open('enc/rofr.json'))['features'] if not f['properties'].get('big')] \
        if os.path.exists('enc/rofr.json') else []
    rofr_geoms = ll_geoms([f['geometry'] for f in rf_all])
    rofr_years = [f['properties']['year'] for f in rf_all]
    ok = [not g.is_empty for g in rofr_geoms]
    rofr_geoms = [g for g, k in zip(rofr_geoms, ok) if k]
    rofr_years = [y for y, k in zip(rofr_years, ok) if k]
    rofr = burn(G, rofr_geoms)
    old = burn(G, ll_geoms([a['geom'] for a in state['alerts']]), dilate=2)
    # existing fields (WorldCover 2021, see cultivation.py): their crops are sown and
    # harvested every year, which looks like clearing, so changes inside them are skipped
    fields = burn(G, ll_geoms([c['geom'] for c in json.load(open('enc/cultivation.json'))])) \
        if os.path.exists('enc/cultivation.json') else np.zeros_like(forest)

    # 3. composites
    d_now = max(x['date'] for x in usable)
    def pick(lo, hi, n=3):
        out = []
        for t in TILES:
            c = [x for x in allsc if x['tile'] == t and lo <= x['date'] <= hi and x['cc'] < 20]
            c.sort(key=lambda x: x['cc']); out += c[:n]
        return out
    ref_recent = pick(d_now - dt.timedelta(days=90), d_now - dt.timedelta(days=15))
    ly = d_now - dt.timedelta(days=365)
    ref_ly = pick(ly - dt.timedelta(days=30), ly + dt.timedelta(days=30))
    log('now', [(x['tile'], str(x['date']), x['cc']) for x in usable])
    log('recent ref', [(x['tile'], str(x['date']), x['cc']) for x in ref_recent])
    log('last-year ref', [(x['tile'], str(x['date']), x['cc']) for x in ref_ly])

    nows = []
    with cf.ThreadPoolExecutor(4) as ex:
        for x, res in zip(usable, ex.map(lambda sc: read_scene(G, sc), usable)):
            if res is not None:
                nows.append((x, res[0], res[1]))
    nd_rec, _ = composite(G, ref_recent) if ref_recent else (None, None)
    nd_ly, _ = composite(G, ref_ly) if ref_ly else (None, None)
    if not nows or nd_rec is None or nd_ly is None:
        run['result'] = 'no_reference'
        finish(state, run, today)
        return
    fm = forest & ~known & ~rofr
    r_rec, r_ly = relative(nd_rec, fm), relative(nd_ly, fm)
    nbare = np.zeros(forest.shape, 'i1'); ngreen = np.zeros(forest.shape, 'i1'); nfire = np.zeros(forest.shape, bool)
    rs = []
    for day in sorted({x['date'] for x, _, _ in nows}):   # the two tiles overlap: one date = one look
        b_day = np.zeros(forest.shape, bool); g_day = np.zeros(forest.shape, bool)
        for x, ndv, red in [n for n in nows if n[0]['date'] == day]:
            rr = relative(ndv, fm); rs.append(rr)
            with np.errstate(invalid='ignore'):
                bare = (rr <= 0.6) & (ndv <= 0.30) & (ndv >= 0.05)
                dark = bare & (red < 600)            # charred ground is very dark: fire scar
                b_day |= bare & ~dark; nfire |= dark
                g_day |= rr > 0.75
        nbare += b_day; ngreen += g_day
    with np.errstate(all='ignore'):
        r_now = np.nanmedian(np.stack(rs), 0)
    del rs
    seen = forest & ~np.isnan(r_now)
    run['checked_pct'] = round(100 * seen.sum() / max(forest.sum(), 1))
    log('forest seen through cloud: %d%%' % run['checked_pct'])

    after_c = sorted([x for x, _, _ in nows], key=lambda x: (x['cc'], -x['date'].toordinal()))
    before_c = sorted(ref_recent, key=lambda x: x['cc']) + sorted(ref_ly, key=lambda x: x['cc'])
    def chips_for(d, geom_utm):
        t = tile_for(d['lat'], d['lon'])
        for key, cands, name in [('before', before_c, 'before'), ('after', after_c, 'after')]:
            for sc in sorted(cands, key=lambda x: x['tile'] != t):
                if chip(sc, geom_utm, f"{CHIPS}/{d['id']}_{name}.jpg"):
                    d[key] = sc['date'].isoformat(); break

    # 4. re-check earlier alerts and pending candidates
    keep = []; promoted = 0
    for a in state['alerts']:
        g = ll_geoms([a['geom']])[0]
        m = burn(G, [g])
        v = r_now[m]; v = v[~np.isnan(v)]
        if v.size >= max(5, 0.5 * m.sum()):
            med = float(np.median(v))
            if med <= 0.6:
                if a['status'] == 'pending':     # second clear look, still bare: raise the alarm
                    a['status'] = 'new'; a['new'] = True; promoted += 1
                    chips_for(a, g)
                elif a['status'] == 'new':
                    a['status'] = 'confirmed'; a['confirmed'] = d_now.isoformat()
                a['last_seen'] = d_now.isoformat()
            elif med > 0.75:
                log('dropping', a['id'], 'green again'); continue
        if a['status'] == 'pending' and (d_now - dt.date.fromisoformat(a['first_seen'])).days > 35:
            continue                               # never seen clearly again: forget it
        keep.append(a)
    state['alerts'] = keep

    # 5. new candidates: forest in both references, bare now
    with np.errstate(invalid='ignore'):
        # last year at this season it must have been really green (not dry grass)
        intact = forest & (r_rec >= 0.85) & (r_ly >= 0.85)
        ctx = nd.uniform_filter(intact.astype('f4'), 31)      # share of intact forest within ~300 m
        # a clearing is local; when much of the surrounding forest turned bare at once
        # (leaf fall, dry grass, a big fire) it is a landscape change, not an encroachment
        wide = nd.uniform_filter((intact & (nbare > 0)).astype('f4'), 31) / np.maximum(ctx, 1e-3)
        base = intact & ~known & ~old & ~fields & (nd_rec >= 0.4) & (nd_ly >= 0.42) & (ngreen == 0) & (ctx >= 0.3) & (wide <= 0.08)
    cp = [(p, f['properties']) for p, f in zip(polys, feats)]
    big = 0; found = []
    for status, flag in [('new', base & (nbare >= 2)), ('pending', base & (nbare == 1))]:
        lab, n = nd.label(flag, structure=np.ones((3, 3)))
        for k, sl in enumerate(nd.find_objects(lab), 1):
            m = lab[sl] == k; npx = int(m.sum())
            if npx < MIN_PX:
                continue
            if npx > MAX_PX:
                big += 1; continue
            st = G['T'] * Affine.translation(sl[1].start, sl[0].start)
            geom = unary_union([shape(g) for g, v in rf.shapes(m.astype('u1'), mask=m, transform=st)]).simplify(10)
            c = geom.centroid
            lon, lat = TO_LL.transform(c.x, c.y)
            props = next((pr for p, pr in cp if p.contains(c)), {})
            drop = float(np.nanmean(r_rec[sl][m] - r_now[sl][m]))
            # RoFR patta check: share of the patch on patta parcels
            hits = [(y, q) for y, q in zip(rofr_years, rofr_geoms) if q.intersects(geom)]
            ov = unary_union([q for _, q in hits]).intersection(geom).area / geom.area if hits and geom.area else 0.0
            found.append(dict(area=round(npx * PX_HA, 2), lat=round(lat, 5), lon=round(lon, 5), drop=round(drop, 2),
                              compt=props.get('R_COMPT', ''), beat=props.get('R_BEAT', ''), section=props.get('R_SECTION', ''),
                              range=props.get('R_RANGE', ''), utm=geom, status=status,
                              rofr=ov >= 0.5, rofr_frac=round(ov, 2), rofr_years=sorted({y for y, _ in hits}),
                              geom=mapping(stf(lambda a, b, z=None: TO_LL.transform(a, b), geom))))
    found.sort(key=lambda d: (d['status'] != 'new', -d['area'] * d['drop']))
    run['fire_patches'] = int(nd.label(nfire & base)[1])
    run['large_skipped'] = big
    seq = 1 + sum(1 for a in state['alerts'] if a['id'].startswith('A' + d_now.strftime('%Y%m%d')))
    for d in found:
        d['id'] = f"A{d_now.strftime('%Y%m%d')}-{seq:02d}"; seq += 1
        if d['rofr']:   # mostly on RoFR patta land: legal cultivation, shown green, no alarm
            d['status'] = 'rofr'
        d.update(first_seen=d_now.isoformat(), last_seen=d_now.isoformat(), new=d['status'] == 'new')
        if d['status'] != 'pending':
            chips_for(d, d['utm'])
        del d['utm']
        state['alerts'].append(d)
    run['result'] = 'ok'
    run['new_alerts'] = sum(d['status'] == 'new' for d in found) + promoted
    run['rofr_alerts'] = sum(d['status'] == 'rofr' for d in found)
    run['pending'] = sum(a['status'] == 'pending' for a in state['alerts'])
    run['image_date'] = d_now.isoformat()
    log('new alerts', run['new_alerts'], '(promoted', promoted, ') rofr', run['rofr_alerts'], 'pending', run['pending'],
        'fire', run['fire_patches'], 'large skipped', big)
    finish(state, run, today)


def finish(state, run, today):
    state['updated'] = today.isoformat()
    state['runs'] = ([run] + state.get('runs', []))[:26]
    json.dump(state, open(OUT, 'w'), separators=(',', ':'))
    log('wrote', OUT, len(state['alerts']), 'alerts')


if __name__ == '__main__':
    main()
