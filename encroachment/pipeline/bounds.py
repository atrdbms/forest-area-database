import geopandas as gpd,json
out={}
for n,f,cols,tol in [('range','range.gpkg',['RANGE','DIVISION'],60),('section','section.gpkg',['SECTION','RANGE','DIVISION'],40),('beat','beat.gpkg',['BEAT','SECTION','RANGE'],30),('compt','compt2.gpkg',['R_COMPT','R_BEAT','R_SECTION','R_RANGE','R_DIVISION','R_BLOCK','C_AREA'],20)]:
    g=gpd.read_file(f).to_crs(32644); g['geometry']=g.geometry.buffer(0).simplify(tol,preserve_topology=True); g=g.to_crs(4326)
    g=g[cols+['geometry']]
    js=json.loads(g.to_json(drop_id=True))
    for ft in js['features']:
        def rnd(c): return [rnd(x) for x in c] if isinstance(c[0],list) else [round(c[0],5),round(c[1],5)]
        ft['geometry']['coordinates']=rnd(ft['geometry']['coordinates'])
    out[n]=js
s=json.dumps(out,separators=(',',':')); open('bounds.json','w').write(s); print(len(s))
