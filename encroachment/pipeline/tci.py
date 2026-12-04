import json,numpy as np,rasterio,os,sys,datetime
from rasterio.windows import from_bounds
from rasterio.warp import reproject,Resampling,calculate_default_transform
from affine import Affine
from PIL import Image
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_MAX_RETRY='8',GDAL_HTTP_RETRY_DELAY='2',CURL_CA_BUNDLE='/root/.ccr/ca-bundle.crt')
B='https://sentinel-cogs.s3.us-west-2.amazonaws.com/'
G=json.load(open('grid.json')); R=40
X0,Y1=G['X0'],G['Y1']; W=G['W']*G['R']//R; H=G['H']*G['R']//R; X1=X0+W*R; Y0=Y1-H*R
sc=json.load(open('scenes.json'))
def best(tile,season):
    c=[x for x in sc if x['tile']==tile and x['season']==season and x.get('cc') is not None and x['cc']<3 and (x.get('nd') or 0)<5]
    if not c: c=[x for x in sc if x['tile']==tile and x['season']==season and x.get('cc') is not None and (x.get('nd') or 0)<5]
    c.sort(key=lambda x:x['cc']+abs((datetime.date.fromisoformat(x['date'])-datetime.date(season,1,15)).days)/30)
    return c[0]
for season in [int(a) for a in sys.argv[1:]]:
    out=np.zeros((3,H,W),'u1'); used=[]
    for tile in ['P/KC','Q/KD','P/LC','Q/LD']:
        x=best(tile,season); used.append(x['date']+' '+tile)
        with rasterio.open('/vsicurl/'+B+x['prefix']+'TCI.tif') as s:
            L,Bt,Rt,T=s.bounds; bl=max(L,X0);bb=max(Bt,Y0);br=min(Rt,X1);bt=min(T,Y1)
            win=from_bounds(bl,bb,br,bt,s.transform); h=int(round((bt-bb)/R)); w=int(round((br-bl)/R))
            a=s.read(window=win,out_shape=(3,h,w),resampling=Resampling.average)
        r0=int(round((Y1-bt)/R)); c0=int(round((bl-X0)/R)); hh=min(h,H-r0); ww=min(w,W-c0)
        sub=out[:,r0:r0+hh,c0:c0+ww]; a=a[:,:hh,:ww]; m=(a.sum(0)>0)&(sub.sum(0)==0)
        sub[:,m]=a[:,m]
    np.save(f'tci_{season}.npy',out)
    # reproject to 3857
    src_T=Affine(R,0,X0,0,-R,Y1)
    dT,dw,dh=calculate_default_transform('EPSG:32644','EPSG:3857',W,H,X0,Y0,X1,Y1)
    dst=np.zeros((3,dh,dw),'u1')
    for i in range(3): reproject(out[i],dst[i],src_transform=src_T,src_crs='EPSG:32644',dst_transform=dT,dst_crs='EPSG:3857',resampling=Resampling.bilinear,src_nodata=0,dst_nodata=0)
    # contrast stretch
    f=dst.astype('f4'); v=f[:,f.sum(0)>0]; lo=np.percentile(v,1,axis=1)[:,None,None]; hi=np.percentile(v,99,axis=1)[:,None,None]
    f=np.clip((f-lo)/(hi-lo),0,1)**0.9*255
    img=Image.fromarray(np.moveaxis(f.astype('u1'),0,-1)); img.save(f'base_{season}.jpg',quality=72,optimize=True)
    json.dump(dict(transform=list(dT)[:6],w=dw,h=dh,used=used),open(f'base_{season}.json','w'))
    print(season,used,dw,dh,os.path.getsize(f'base_{season}.jpg'),flush=True)
