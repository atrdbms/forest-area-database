import json,numpy as np,geopandas as gpd,rasterio.features as rf
from affine import Affine
G=json.load(open('grid.json')); T=Affine(G['R'],0,G['X0'],0,-G['R'],G['Y1'])
g=gpd.read_file('compt2.gpkg').to_crs(32644)
cid=rf.rasterize(((geom,i+1) for i,geom in enumerate(g.geometry)),out_shape=(G['H'],G['W']),transform=T,fill=0,dtype='int32')
np.save('cid.npy',cid); print((cid>0).sum()*0.04,'ha')
