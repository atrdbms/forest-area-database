import json,math,collections
from shapely.geometry import Polygon,MultiPolygon,shape,mapping
from shapely.ops import unary_union
nk=json.load(open('nk.json'))
oldj=json.load(open('/home/user/forest-area-database/rf-blocks/blocks.json'));old=oldj['features']
R=6371008.8
def ring_area(c):
    s=0
    for (x1,y1),(x2,y2) in zip(c,c[1:]+c[:1]):
        s+=math.radians(x2-x1)*(2+math.sin(math.radians(y1))+math.sin(math.radians(y2)))
    return abs(s*R*R/2)
def ha(g):
    ps=g.geoms if g.geom_type=='MultiPolygon' else [g]
    return sum(ring_area(list(p.exterior.coords)[:-1])-sum(ring_area(list(i.coords)[:-1]) for i in p.interiors) for p in ps)/1e4
by=collections.defaultdict(list)
for a,polys in nk:
    ps=[Polygon([r for t,r in rings if t=='o'][0],[r for t,r in rings if t=='i']).buffer(0) for rings in polys]
    by[a.get('BLOCK','').strip()].append((a,unary_union(ps)))
feats=[];names=set()
def rnd(g):
    m=mapping(g);
    def r(o):return [r(x) for x in o] if isinstance(o,(list,tuple)) and o and isinstance(o[0],(list,tuple)) else [round(o[0],6),round(o[1],6)]
    t=m['type'];c=r(m['coordinates'])
    if t=='Polygon':t,c='MultiPolygon',[c]
    return {'type':t,'coordinates':c}
def info(items):
    cs=sorted({a.get('COMP_NEW','').strip() for a,_ in items if a.get('COMP_NEW','').strip()},key=lambda x:(len(x),x))
    bs=sorted({a.get('BEAT','').strip() for a,_ in items if a.get('BEAT','').strip()})
    rg=sorted({a.get('RANGE','').strip() for a,_ in items if a.get('RANGE','').strip()})
    return cs,bs,rg
for f in old:
    n=f['properties']['name'];k='' if n.startswith('Unnamed') else n
    items=by.get(k,[])
    g=unary_union([shape(f['geometry']).buffer(0)]+[x for _,x in items]).buffer(0)
    cs,bs,rg=info(items)
    p=dict(f['properties']);p['ha']=round(ha(g),1);p['holes']=sum(len(q.interiors) for q in (g.geoms if g.geom_type=='MultiPolygon' else [g]))
    if k=='':p['name']='Unnamed block (compt 800)'
    p.update(compts=cs,beats=bs,ranges=rg)
    feats.append({'type':'Feature','properties':p,'geometry':rnd(g)});names.add(k)
fid=max(f['properties']['fid'] for f in old)+1
for k,items in by.items():
    if k in names:continue
    g=unary_union([x for _,x in items]).buffer(0);cs,bs,rg=info(items)
    feats.append({'type':'Feature','properties':{'fid':fid,'name':k,'div':items[0][0].get('NEW_DIV','').strip(),'ha':round(ha(g),1),'holes':0,'compts':cs,'beats':bs,'ranges':rg},'geometry':rnd(g)});fid+=1
for f,o in zip(feats,old+[None]*5):
    p=f['properties'];print(p['fid'],p['name'],o and o['properties']['ha'],p['ha'],len(p['compts']),p['beats'][:3])
json.dump({'type':'FeatureCollection','features':feats},open('/home/user/forest-area-database/rf-blocks/blocks.json','w'),separators=(',',':'))
