import numpy as np,geopandas as gpd
g=gpd.read_file('compt2.gpkg'); cid=np.load('cid.npy')
encl=np.array([False]+list(g.R_BLOCK=='ENCL'))
np.save('cid_forest.npy',np.where(encl[cid],0,cid).astype('int32')); print('ok')
