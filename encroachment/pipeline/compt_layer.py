"""Build compt2.gpkg from the revised compartment KML (Dec 2026, adds Nagarjunasagar).
Usage: run in a work folder holding new.kml. Maps the KML fields to the R_* names the
site uses, marks village enclosures as R_BLOCK=ENCL, and writes newc.json: compartments
the previous layer did not cover, where the change check was run for the first time."""
import geopandas as gpd, json, pandas as pd
from shapely.geometry import shape
from shapely.ops import unary_union
g=gpd.read_file('new.kml')
g['geometry']=g.geometry.buffer(0)
g['DIVISION']=g.DIVISION.replace({'AmrabadAmrabad':'Amrabad'})
g.loc[(g.DIVISION=='')&(g.RANGE=='Domalapenta'),'DIVISION']='Amrabad'
encl=g.BLOCK.str.upper().isin(['ENCL','ENCLOSURE'])|(g.REMARKS.str.lower()=='enclosure')
old=json.load(open('bounds_old.json'))['compt']['features']
oldA={(f['properties']['R_RANGE'],f['properties']['R_COMPT']):f['properties']['C_AREA'] for f in old}
ha=g.to_crs(32644).area/1e4
def carea(i,r):
    if encl[i]: return str(round(ha[i]))
    k=(r.RANGE,str(r.COMP_NEW))
    if k in oldA and oldA[k] not in ('','0'): return oldA[k]
    return str(round(r.AREA)) if r.AREA and r.AREA>0 else str(round(ha[i]))
out=gpd.GeoDataFrame(dict(R_COMPT=g.COMP_NEW.astype(str),R_BEAT=g.BEAT,R_SECTION=g.SECTION,R_RANGE=g.RANGE,R_DIVISION=g.DIVISION,
  R_BLOCK=[('ENCL' if e else b) for e,b in zip(encl,g.BLOCK)],C_AREA=[carea(i,r) for i,r in g.iterrows()]),geometry=g.geometry,crs=4326)
out.to_file('compt2.gpkg')
ou=unary_union([shape(f['geometry']).buffer(0) for f in old]).buffer(0)
# compartments mostly outside the old layer = area the old check never covered
newc=[i for i,p in enumerate(out.geometry) if p.difference(ou).area>0.5*p.area]
json.dump(newc,open('newc.json','w'))
print(len(out),'encl',int(encl.sum()),'forest',int((~encl).sum()),'new',len(newc))
print(out.iloc[newc].groupby(['R_DIVISION','R_RANGE']).size())
print(out.iloc[newc].total_bounds)
