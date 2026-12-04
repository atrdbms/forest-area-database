import json,urllib.request,re,concurrent.futures as cf,time
def get(u):
    for i in range(6):
        try: return urllib.request.urlopen(u,timeout=60).read()
        except Exception as e:
            if i==5: raise
            time.sleep(2**i)
B='https://sentinel-cogs.s3.us-west-2.amazonaws.com/'
tiles=['P/KC','Q/KD','P/LC','Q/LD']
def lst(prefix):
    s=get(B+'?list-type=2&delimiter=/&prefix='+prefix).decode()
    return re.findall(r'<Prefix>([^<]*)</Prefix>',s)[1:]
jobs=[]
for t in tiles:
    for season in range(2018,2027):
        for (y,m) in [(season-1,12),(season,1),(season,2)]:
            jobs.append((t,season,f'sentinel-s2-l2a-cogs/44/{t}/{y}/{m}/'))
def scen(j):
    t,s,p=j; out=[]
    for sp in lst(p):
        name=sp.rstrip('/').split('/')[-1]
        try:
            d=json.loads(get(B+sp+name+'.json'))
            pr=d['properties']; out.append(dict(tile=t,season=s,prefix=sp,date=pr['datetime'][:10],cc=pr.get('eo:cloud_cover'),nd=pr.get('s2:nodata_pixel_percentage'),bbox=d.get('bbox')))
        except Exception as e: out.append(dict(tile=t,season=s,prefix=sp,err=str(e)))
    return out
res=[]
with cf.ThreadPoolExecutor(6) as ex:
    for r in ex.map(scen,jobs): res+=r
json.dump(res,open('scenes.json','w'))
print(len(res))
