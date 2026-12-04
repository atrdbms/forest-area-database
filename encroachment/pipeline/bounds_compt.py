"""Replace the compartment layer in bounds.json. Usage: bounds_compt.py in.json out.json"""
import geopandas as gpd,json,sys
B=json.load(open(sys.argv[1]))
g=gpd.read_file('compt2.gpkg').to_crs(32644); g['geometry']=g.geometry.buffer(0).simplify(20,preserve_topology=True); g=g.to_crs(4326)
cols=['R_COMPT','R_BEAT','R_SECTION','R_RANGE','R_DIVISION','R_BLOCK','C_AREA']
js=json.loads(g[cols+['geometry']].to_json(drop_id=True))
def rnd(c): return [rnd(x) for x in c] if isinstance(c[0],list) else [round(c[0],5),round(c[1],5)]
for ft in js['features']: ft['geometry']['coordinates']=rnd(ft['geometry']['coordinates'])
B['compt']=js
s=json.dumps(B,separators=(',',':')); open(sys.argv[2],'w').write(s); print(len(js['features']),len(s))
