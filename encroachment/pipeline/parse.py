import geopandas as gpd, fiona, sys, re
fiona.drvsupport.supported_drivers['KML']='rw'; fiona.drvsupport.supported_drivers['LIBKML']='rw'
D='/root/.claude/uploads/1464db7d-80f5-5cc1-8fdf-0b60dfb1de33/'
for n,f in [('range','e3a8b4ef-Range_layer.kml'),('section','37a752b5-Section_layer.kml'),('beat','e53a5ebb-beat_layer.kml'),('compt','a11b2fd2-Compartment_boundary_latest.kml')]:
    try: g=gpd.read_file(D+f, driver='LIBKML')
    except Exception as e: print(e); g=gpd.read_file(D+f)
    print(n,len(g),list(g.columns)[:20]); print(g.drop(columns='geometry').head(3).to_string()[:1500]); print(g.total_bounds, g.geom_type.value_counts().to_dict())
    g.to_file(f'{n}.gpkg')
