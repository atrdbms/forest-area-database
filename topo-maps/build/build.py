import json,re,difflib,sys
snap=json.load(open(__import__('sys').argv[1]))[1:]
H={}  # (div,range,section,beat)
for r in snap: H[(r[3],r[4],r[5],r[6])]=1
units=list(H)
def norm(s):
    s=s.lower().replace('.jpg','')
    s=re.sub(r'_(range|section)(_\d+x\d+)?$','',s); s=re.sub(r'\s+(range|section|div)$','',s)
    s=re.sub(r'\s*(\d{4}t|a3t)$','',s.strip())
    s=re.sub(r'\s+([nsew])$',r'(\1)',s.strip())
    return re.sub(r'[^a-z0-9]','',s)
ALIAS={'chinapallysi':'chintapallysi','chitapallysii':'chintapallysii','cherkuru':'cherkur','bhudevipaya':'budevipaya',
 'gangadevigutta':'gangadevi','kakunithanda':'kakunutithanda','kasarajupally':'kasarajupalli','mallannagattu':'mallanagattu',
 'nallachelumula':'nallachelamala','ramaterdhampaya':'ramateerdham','thukinuthala':'tunikinuthala','mangalithandaguvalagutta':'mangalithanda',
 'nagarjunasagardiv':'nagarjunasagar','achampetdiv':'achampet','amrabaddiv':'amrabad'}
for k in list(ALIAS):
    if k.startswith('yeddulagudem'):pass
out=[];bad=[]
for fn in ['others.tsv','beats.tsv']:
  for line in open(fn):
    div,lvl,title,fid,size=line.rstrip('\n').split('\t')
    n=norm(title); n=ALIAS.get(n,n); n=n.replace('yeddulagudem','yeddulagundam')
    idx={'division':0,'range':1,'section':2,'beat':3}[lvl]
    cands=sorted({u[:idx+1] for u in units if u[0]==div and re.sub(r'[^a-z0-9]','',u[idx].lower())==n})
    if len(cands)!=1: bad.append((div,lvl,title,n,cands)); continue
    out.append(dict(l=lvl[0],p=list(cands[0]),t=title,id=fid,s=int(size)))
for b in bad: print('UNMATCHED',b,file=sys.stderr)
json.dump(out,open('topo.json','w'),separators=(',',':'),ensure_ascii=False)
print(len(out),'matched')
# coverage: units without a beat map
have={tuple(o['p']) for o in out}
for lv,i in (('range',2),('section',3),('beat',4)):
    miss=sorted({u[:i] for u in units} - have)
    print('no',lv,'map:',miss)
