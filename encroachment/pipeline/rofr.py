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

def parcels(path, year):
    out = []
    for pm in ET.parse(path).getroot().iter('{%s}Placemark' % NS['k']):
        for ring in pm.iter('{%s}outerBoundaryIs' % NS['k']):
            txt = ring.find('.//k:coordinates', NS).text
            pts = [tuple(map(float, c.split(',')[:2])) for c in txt.split()]
            if len(pts) >= 4:
                g = make_valid(Polygon(pts))
                if not g.is_empty:
                    out.append((year, g))
    return out

def main(files):
    allp = []
    for f in files:
        year = int(re.search(r'(20\d\d)', f).group(1))
        allp += parcels(f, year)
    feats = [{'type': 'Feature', 'properties': {'year': y, 'ha': round(transform(UTM, g).area / 1e4, 2)},
              'geometry': mapping(g.simplify(0.000005))} for y, g in allp]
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
