"""Add change patches found in newly covered compartments (newc.json) to the
published list, numbered after the existing ones. Usage: post_new_area.py enc/patches.json
(run in the work folder after rast, cid_forest, detect, classify2, patches)."""
# keep detected patches that lie in compartments the old layer did not cover; number them after the existing ones
import json,sys
from shapely.geometry import shape,Point
from shapely.ops import unary_union,transform
from shapely.validation import make_valid
import geopandas as gpd,pyproj
OLD=json.load(open(sys.argv[1]))
g=gpd.read_file('compt2.gpkg'); newc=set(json.load(open('newc.json')))
oldg=unary_union([make_valid(shape(p['geom'])) for p in OLD]).buffer(0)
UTM=pyproj.Transformer.from_crs(4326,32644,always_xy=True).transform
R=[make_valid(shape(f['geometry'])).buffer(0) for f in json.load(open('rofr.json'))['features'] if not f['properties'].get('big')]
Ry=[f['properties']['year'] for f in json.load(open('rofr.json'))['features'] if not f['properties'].get('big')]
Ru=[transform(UTM,q) for q in R]
out=[]
for d in json.load(open('patches.json')):
    if d['kind']!='loss': continue
    pt=Point(d['lon'],d['lat']); geom=make_valid(shape(d['geom'])).buffer(0)
    idx=[i for i in g.sindex.query(geom) if g.geometry.iloc[i].intersects(geom)]
    if not idx: continue
    best=max(idx,key=lambda i:g.geometry.iloc[i].intersection(geom).area)
    if best not in newc or geom.intersects(oldg): continue
    gu=transform(UTM,geom); hits=[(y,q) for y,q in zip(Ry,Ru) if q.intersects(gu)]
    ov=unary_union([q for _,q in hits]).intersection(gu).area if hits else 0.0
    fr=round(ov/gu.area,2) if gu.area else 0
    y=d['year']; cls='older' if y<=2021 else 'middle' if y<=2023 else 'recent'
    out.append(dict(year=y,cls=cls,conf=d['conf'],area=d['area_ha'],lat=d['lat'],lon=d['lon'],compt=d['compt'],beat=d['beat'],section=d['section'],
        range=d['range'],division=d['division'],block=d['block'],ndvi=d['ndvi'],drop=d['drop'],score=d['score'],geom=d['geom'],
        rofr_frac=fr,rofr_years=sorted({y for y,_ in hits}),rofr=fr>=0.5))
out.sort(key=lambda d:-d['score'])
n=len(OLD)
for i,d in enumerate(out,n+1): d['id']=f'E{i:03d}'
out=[{'id':d.pop('id'),**d} for d in out]
json.dump(out,open('newpatches.json','w'))
import collections
print(len(out),collections.Counter((d['division'],d['range']) for d in out),collections.Counter(d['cls'] for d in out),sum(d['rofr'] for d in out))
for d in out[:20]: print(d['id'],d['year'],d['area'],d['conf'],d['range'],d['compt'],d['lat'],d['lon'],d['rofr_frac'])
