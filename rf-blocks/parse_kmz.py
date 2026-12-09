import re,json,collections
t=open('nk/doc.kml').read()
out=[]
for p in re.findall(r'<Placemark.*?</Placemark>',t,re.S):
    a=dict(re.findall(r'<td>([A-Za-z_]+)</td>\s*<td>([^<]*)</td>',p))
    polys=[]
    for poly in re.findall(r'<Polygon>.*?</Polygon>',p,re.S):
        rings=[]
        for tag in ('outerBoundaryIs','innerBoundaryIs'):
            for c in re.findall(r'<%s>.*?<coordinates>(.*?)</coordinates>'%tag,poly,re.S):
                rings.append((tag[0],[tuple(map(float,x.split(',')[:2])) for x in c.split()]))
        polys.append(rings)
    out.append((a,polys))
json.dump(out,open('nk.json','w'))
c=collections.Counter((a.get('BLOCK',''),a.get('NEW_DIV','')) for a,_ in out)
for k,v in sorted(c.items()):print(v,k)
print(collections.Counter(len(p) for _,p in out), sum(1 for _,p in out for r in p for t,_ in r if t=='i'))
