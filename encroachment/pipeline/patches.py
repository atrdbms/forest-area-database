import warnings;warnings.filterwarnings('ignore')
import numpy as np,json,scipy.ndimage as nd,geopandas as gpd,rasterio.features as rf
from affine import Affine
from shapely.geometry import shape,mapping
from pyproj import Transformer
G=json.load(open('grid.json')); T=Affine(G['R'],0,G['X0'],0,-G['R'],G['Y1'])
Y=list(range(2018,2027))
ly=np.load('lossyear.npy'); pre=np.load('pre.npy'); cid=np.load('cid_forest.npy')
Rz=np.load('rel.npz'); R={y:Rz[str(y)].astype('f4') for y in Y}
N={y:np.load(f'ndvi/{y}.npy').astype('f4')/1e4 for y in Y}
g=gpd.read_file('compt2.gpkg'); ctx=np.load('ctx.npy').astype('f4')
tr=Transformer.from_crs(32644,4326,always_xy=True)
MIN=10
out=[]
for kind,mask in [('loss',ly>0)]:
    lab,n=nd.label(mask,structure=np.ones((3,3)))
    sl=nd.find_objects(lab)
    for k,s in enumerate(sl,1):
        m=lab[s]==k; npx=m.sum()
        if npx<MIN: continue
        ys=ly[s][m] if kind=='loss' else None
        c=np.bincount(cid[s][m]); ci=c.argmax()
        row=g.iloc[ci-1] if ci>0 else None
        rr,cc=np.nonzero(m); r0=rr.mean()+s[0].start; c0=cc.mean()+s[1].start
        x,y=T*(c0+0.5,r0+0.5); lon,lat=tr.transform(x,y)
        d=dict(kind=kind,area_ha=round(npx*0.04,2),lat=round(lat,5),lon=round(lon,5),
               compt=row.R_COMPT if row is not None else '',beat=row.R_BEAT if row is not None else '',section=row.R_SECTION if row is not None else '',
               range=row.R_RANGE if row is not None else '',division=row.R_DIVISION if row is not None else '',block=row.R_BLOCK if row is not None else '',
               ndvi=[round(float(np.nanmean(N[y][s][m])),3) for y in Y])
        if kind=='loss':
            vals,cnt=np.unique(ys,return_counts=True); d['year']=int(vals[cnt.argmax()]); d['first_year']=int(ys.min())
            d['ctx']=round(float(ctx[s][m].mean()),2)
            d['drop']=round(float(np.nanmean(R[2018][s][m]-R[2026][s][m])),3)
        # polygon
        sub=np.zeros(m.shape,'u1'); sub[m]=1
        st=T*Affine.translation(s[1].start,s[0].start)
        geoms=[shape(gm) for gm,v in rf.shapes(sub,mask=sub==1,transform=st)]
        from shapely.ops import unary_union,transform as stf
        u=unary_union(geoms).simplify(10)
        u=stf(lambda a,b,z=None:tr.transform(a,b),u)
        d['geom']=mapping(u)
        out.append(d)
L=[d for d in out if d['kind']=='loss']; P=[d for d in out if d['kind']=='pre']
for d in L:
    d['score']=round(d['area_ha']*max(d['drop'],0),2); d['conf']='High' if (d['ctx']>=0.35 and d['drop']>=0.5) else 'Medium'
L.sort(key=lambda d:-d['score'])
for i,d in enumerate(L,1): d['id']=f'E{i:03d}'
for i,d in enumerate(sorted(P,key=lambda d:-d['area_ha']),1): d['id']=f'P{i:03d}'
json.dump(out,open('patches.json','w'))
import collections
print(len(L),len(P),collections.Counter(d['year'] for d in L))
for d in L[:15]: print(d['id'],d['year'],d['area_ha'],d['drop'],d['range'],d['beat'],d['compt'],d['lat'],d['lon'],d['ndvi'])
