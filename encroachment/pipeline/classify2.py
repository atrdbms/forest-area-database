import numpy as np,scipy.ndimage as nd,warnings;warnings.filterwarnings('ignore')
Y=list(range(2018,2027))
cid=np.load('cid_forest.npy'); F=cid>0
Rz=np.load('rel.npz'); R=np.stack([Rz[str(y)].astype('f4') for y in Y])
N=np.stack([np.load(f'ndvi/{y}.npy').astype('f4')/1e4 for y in Y]); N[N<-3]=np.nan; R[np.isnan(N)]=np.nan
water=np.nanmin(N,axis=0)<0.02
nearw=nd.binary_dilation(water,iterations=10)
F=F&~water
stable=(np.nanmin(R,axis=0)>=0.75)  # stable forest all years
ctx=nd.uniform_filter(stable.astype('f4'),31)  # ~600m window
np.save('ctx.npy',ctx.astype('f2'))
best=np.zeros(F.shape,'f4'); ly=np.zeros(F.shape,'i2')
for i in range(2,len(Y)-1):   # change year 2020..2025, >=2 before, >=2 after
    bef=np.nanmedian(R[:i],axis=0); aft=np.nanmedian(R[i:],axis=0); naft=np.nanmedian(N[i:],axis=0)
    frac=np.nanmean((R[i:]<=0.65)&(N[i:]<=0.30),axis=0)
    ok=F&(bef>=0.85)&(np.nanmin(R[:i],axis=0)>=0.7)&(aft<=0.6)&(naft<=0.28)&(frac>=0.75)&~(nearw&(naft<0.13))
    d=bef-aft; up=ok&(d>best); best[up]=d[up]; ly[up]=Y[i]
w=F&(ly==0)&(np.nanmedian(R[:-1],axis=0)>=0.9)&(np.nanmin(R[:-1],axis=0)>=0.75)&(R[-1]<=0.5)&(N[-1]<=0.25)&~(nearw&(N[-1]<0.13))
ly[w]=2026
ly[ctx<0.10]=0   # drop changes in farmland-mosaic context (crop rotation)
frac_all=np.nanmean((R<=0.6)&(N<=0.28),axis=0)
pre=F&(ly==0)&(frac_all>=0.85)&(R[0]<=0.6)&(N[0]<=0.28)&~(nearw)
np.save('lossyear.npy',ly); np.save('pre.npy',pre)
for y in Y[1:]: print(y,round((ly==y).sum()*0.04,1),'ha')
print('pre',round(pre.sum()*0.04))
