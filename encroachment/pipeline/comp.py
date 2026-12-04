import json,numpy as np,rasterio,geopandas as gpd,os,sys,concurrent.futures as cf,time
from rasterio.windows import from_bounds
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_MAX_RETRY='8',GDAL_HTTP_RETRY_DELAY='2',CURL_CA_BUNDLE='/root/.ccr/ca-bundle.crt',GDAL_HTTP_MULTIRANGE='YES',GDAL_HTTP_MERGE_CONSECUTIVE_RANGES='YES')
B='https://sentinel-cogs.s3.us-west-2.amazonaws.com/'
g=gpd.read_file('compt2.gpkg').to_crs(32644)
x0,y0,x1,y1=g.total_bounds; R=20
X0=np.floor((x0-500)/R)*R; Y1=np.ceil((y1+500)/R)*R; X1=np.ceil((x1+500)/R)*R; Y0=np.floor((y0-500)/R)*R
W=int((X1-X0)/R); H=int((Y1-Y0)/R); print(W,H,flush=True)
json.dump(dict(X0=X0,Y1=Y1,W=W,H=H,R=R),open('grid.json','w'))
sc=json.load(open('scenes.json'))
NS=int(sys.argv[1]) if len(sys.argv)>1 else 4
def readband(url,b):
    with rasterio.open('/vsicurl/'+url) as s:
        L,Bt,Rt,T=s.bounds
        bl=max(L,X0);bb=max(Bt,Y0);br=min(Rt,X1);bt=min(T,Y1)
        if br<=bl or bt<=bb: return None
        win=from_bounds(bl,bb,br,bt,s.transform).round_offsets().round_lengths()
        h=int(round((bt-bb)/R)); w=int(round((br-bl)/R))
        a=s.read(1,window=win,out_shape=(h,w),resampling=rasterio.enums.Resampling.average if s.res[0]<R else rasterio.enums.Resampling.nearest)
        r0=int(round((Y1-bt)/R)); c0=int(round((bl-X0)/R))
        return a,r0,c0
def scene(x):
    p=B+x['prefix']
    for i in range(3):
        try:
            red=readband(p+'B04.tif',4); 
            if red is None: return None
            nir=readband(p+'B8A.tif',0); scl=readband(p+'SCL.tif',0)
            a,r0,c0=red; h,w=a.shape
            n=nir[0][:h,:w].astype('f4'); rr=a[:h,:w].astype('f4'); s=scl[0][:h,:w]
            # baseline offset for processing baseline >=4 (2022-01-25+)
            off=0  # bucket data already harmonized (earthsearch:boa_offset_applied)
            n=n-off; rr=rr-off
            ok=np.isin(s,[4,5,6,7])&(n+rr>0)&(a[:h,:w]>0)
            nd=np.where(ok,(n-rr)/(n+rr+1e-6),np.nan).astype('f4')
            return nd,r0,c0
        except Exception as e:
            print('retry',x['prefix'],e,flush=True); time.sleep(5)
    return None
os.makedirs('ndvi',exist_ok=True)
for season in range(2018,2027):
    if os.path.exists(f'ndvi/{season}.npy'): continue
    t0=time.time(); stack=[]
    sel=[]
    for tile in ['P/KC','Q/KD','P/LC','Q/LD']:
        c=[x for x in sc if x['tile']==tile and x['season']==season and x.get('cc') is not None and (x.get('nd') or 0)<60]
        import datetime
        def dd(x):
            d=datetime.date.fromisoformat(x['date']); t=datetime.date(season,1,15); return abs((d-t).days)
        c=[x for x in c if x['cc']<10]; c.sort(key=dd); sel+=c[:NS]
    layers=[]
    with cf.ThreadPoolExecutor(3) as ex:
        for r in ex.map(scene,sel):
            if r is None: continue
            nd,r0,c0=r; L=np.full((H,W),np.nan,'f2'); hh=min(nd.shape[0],H-r0); ww=min(nd.shape[1],W-c0); L[r0:r0+hh,c0:c0+ww]=nd[:hh,:ww]; layers.append(L); del nd,r
    med=np.full((H,W),np.nan,'f4'); cnt=np.zeros((H,W),'i2')
    for a in range(0,H,400):
        st=np.stack([L[a:a+400] for L in layers]).astype('f4')
        med[a:a+400]=np.nanmedian(st,axis=0); cnt[a:a+400]=np.sum(~np.isnan(st),axis=0)
    del layers
    np.save(f'ndvi/{season}.npy',np.where(np.isnan(med),-32768,np.round(med*10000)).astype('i2'))
    print(season,[ (x['tile'],x['date'],x['cc']) for x in sel],'valid',np.mean(cnt>0),'mincnt',np.percentile(cnt,5),round(time.time()-t0),flush=True)
    json.dump(sel,open(f'ndvi/{season}_scenes.json','w'))
