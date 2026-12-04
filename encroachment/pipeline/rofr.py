"""Mark detected patches that fall on RoFR patta land.

Usage: python rofr.py 2009.kml 2011.kml 2023.kml  (run from encroachment/)
Writes enc/rofr.json (parcel outlines + grant year only; holder names are
dropped so they are not published) and adds rofr fields to enc/patches.json.
A patch is reclassified as RoFR when >= 50% of its area lies on RoFR parcels.
"""
import json, re, sys, xml.etree.ElementTree as ET
from shapely.geometry import Polygon, shape, mapping
from shapely.ops import unary_union, transform
from shapely.validation import make_valid
import pyproj

NS = {'k': 'http://www.opengis.net/kml/2.2'}
UTM = pyproj.Transformer.from_crs(4326, 32644, always_xy=True).transform
THRESH = 0.5
MAX_HA = 10   # individual forest rights are capped at 4 ha; bigger parcels are
              # community claims or digitising errors, shown but not used to excuse clearings

def parcels(path, year):
    out = []
    for pm in ET.parse(path).getroot().iter('{%s}Placemark' % NS['k']):
        for ring in pm.iter('{%s}outerBoundaryIs' % NS['k']):
            txt = ring.find('.//k:coordinates', NS).text
            pts = [tuple(map(float, c.split(',')[:2])) for c in txt.split()]
            pts = [p for p in pts if 77 < p[0] < 81 and 15 < p[1] < 18]   # drop stray 0,0 vertices in the source
            if len(pts) >= 4:
                g = make_valid(Polygon(pts)).buffer(0)
                if not g.is_empty and g.area > 0:
                    out.append((year, g))
    return out

def main(files):
    allp = []
    for f in files:
        year = int(re.search(r'(20\d\d)', f).group(1))
        allp += parcels(f, year)
    has = [round(transform(UTM, g).area / 1e4, 2) for y, g in allp]
    feats = [{'type': 'Feature', 'properties': {'year': y, 'ha': h, **({'big': True} if h > MAX_HA else {})},
              'geometry': mapping(g.simplify(0.000005))} for (y, g), h in zip(allp, has)]
    print(sum(h > MAX_HA for h in has), 'parcels over', MAX_HA, 'ha not used for the check')
    allp = [p for p, h in zip(allp, has) if h <= MAX_HA]
    json.dump({'type': 'FeatureCollection', 'features': feats}, open('enc/rofr.json', 'w'), separators=(',', ':'))
    P = json.load(open('enc/patches.json'))
    utm = [(y, transform(UTM, g)) for y, g in allp]
    for p in P:
        g = transform(UTM, make_valid(shape(p['geom'])))
        hits = [(y, q) for y, q in utm if q.intersects(g)]
        ov = unary_union([q for _, q in hits]).intersection(g).area if hits else 0.0
        frac = ov / g.area if g.area else 0
        p['rofr_frac'] = round(frac, 2)
        p['rofr_years'] = sorted({y for y, _ in hits})
        p['rofr'] = frac >= THRESH
    json.dump(P, open('enc/patches.json', 'w'), separators=(',', ':'))
    print(len(allp), 'parcels;', sum(p['rofr'] for p in P), 'patches reclassified;',
          sum(0 < p['rofr_frac'] < THRESH for p in P), 'partial overlaps')
    for p in P:
        if p['rofr_frac'] > 0:
            print(p['id'], p['cls'], p['area'], p['rofr_frac'], p['rofr_years'])

if __name__ == '__main__':
    main(sys.argv[1:])
