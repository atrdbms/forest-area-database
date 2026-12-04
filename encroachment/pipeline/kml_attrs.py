import geopandas as gpd,re
g=gpd.read_file('compt.gpkg')
def p(d):
    t=[x.strip() for x in re.sub('<[^>]+>','|',d).split('|')]; t=[x for x in t if x!='']
    o={}
    for k in ['R_DIVISION','R_RANGE','R_SECTION','R_BEAT','R_BLOCK','R_COMPT','C_AREA','PA','BUFFER','OPA']:
        if k in t:
            i=t.index(k); v=t[i+1] if i+1<len(t) else ''
            o[k]='' if v in ['R_DIVISION','R_RANGE','R_SECTION','R_BEAT','R_BLOCK','R_COMPT','C_AREA','PA','BUFFER','OPA'] else v
    return o
import pandas as pd
a=pd.DataFrame([p(d) for d in g.description]); g=pd.concat([g[['Name','geometry']],a],axis=1); g=gpd.GeoDataFrame(g,crs=4326)
print(g.drop(columns='geometry').head(8).to_string()); print(g.R_DIVISION.value_counts(), g.R_RANGE.value_counts())
g['area_ha_gis']=g.to_crs(32644).area/1e4; print(g.area_ha_gis.sum())
g.to_file('compt2.gpkg')
