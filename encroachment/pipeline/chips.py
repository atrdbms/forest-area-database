import json,numpy as np,rasterio,os,datetime,concurrent.futures as cf,warnings;warnings.filterwarnings('ignore')
from rasterio.windows import from_bounds
from rasterio.warp import transform as wtr
from PIL import Image,ImageDraw
from shapely.geometry import shape
from shapely.ops import transform as stf
from pyproj import Transformer
os.environ.update(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR',CPL_VSIL_CURL_ALLOWED_EXTENSIONS='.tif',GDAL_HTTP_MAX_RETRY='8',GDAL_HTTP_RETRY_DELAY='2',CURL_CA_BUNDLE='/root/.ccr/ca-bundle.crt')
B='https://sentinel-cogs.s3.us-west-2.amazonaws.com/'
sc=json.load(open('scenes.json'))
tf=Transformer.from_crs(4326,32644,always_xy=True)
def cands(tile,season):
    c=[x for x in sc if x['tile']==tile and x['season']==season and x.get('cc') is not None and x['cc']<5 and (x.get('nd') or 0)<40]
    c.sort(key=lambda x:x['cc']+abs((datetime.date.fromisoformat(x['date'])-datetime.date(season,1,15)).days)/20)
    return c
import sys
P=json.load(open(os.environ['CHIP_INPUT'])) if os.environ.get('CHIP_INPUT') else [d for d in json.load(open('patches.json')) if d['kind']=='loss' or (d['kind']=='pre' and int(d['id'][1:])<=int(sys.argv[1]) if len(sys.argv)>1 else 0)]
os.makedirs('chips',exist_ok=True)
def one(d):
    g=stf(lambda a,b,z=None:tf.transform(a,b),shape(d['geom'])); x0,y0,x1,y1=g.bounds
    cx,cy=(x0+x1)/2,(y0+y1)/2; half=max(600,(max(x1-x0,y1-y0))/2+300)
    bb=(cx-half,cy-half,cx+half,cy+half)
    x_,_=tf.transform(d['lon'],d['lat']); tile=('Q/' if d['lat']>16.2 else 'P/')+('L' if x_>305000 else 'K')+('D' if d['lat']>16.2 else 'C')
    order=[tile]+[t for t in ['P/KC','Q/KD','P/LC','Q/LD'] if t!=tile]
    for yr in [2018,2026]:
        fn=f"chips/{d['id']}_{yr}.jpg"
        if os.path.exists(fn): continue
        for x in [c for t in order for c in cands(t,yr)]:
            try:
                with rasterio.open('/vsicurl/'+B+x['prefix']+'TCI.tif') as s:
                    w=from_bounds(*bb,s.transform); a=s.read(window=w,out_shape=(3,240,240),boundless=True,fill_value=0)
                if (a.sum(0)==0).mean()>0.05: continue
                f=a.astype('f4'); lo=np.percentile(f,1); hi=np.percentile(f,99.5); f=np.clip((f-lo)/(hi-lo+1e-6),0,1)**0.85*255
                im=Image.fromarray(np.moveaxis(f.astype('u1'),0,-1)); dr=ImageDraw.Draw(im)
                sc_=240/(2*half)
                for poly in (g.geoms if hasattr(g,'geoms') else [g]):
                    pts=[((px-bb[0])*sc_,(bb[3]-py)*sc_) for px,py in poly.exterior.coords]
                    dr.line(pts+[pts[0]],fill=(255,230,0),width=1)
                im.save(fn,quality=78); d.setdefault('chipdates',{})[yr]=x['date']; break
            except Exception as e: print('err',d['id'],e)
    return d['id'],d.get('chipdates')
with cf.ThreadPoolExecutor(6) as ex:
    res=dict(ex.map(one,P))
json.dump(res,open('chips/dates.json','w')); print(len(os.listdir('chips')))
