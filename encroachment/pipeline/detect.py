import numpy as np,json,scipy.ndimage as nd
Y=list(range(2018,2027))
cid=np.load('cid_forest.npy'); F=cid>0
N={y:np.load(f'ndvi/{y}.npy').astype('f4') for y in Y}
for y in Y: N[y][N[y]==-32768]=np.nan; N[y]/=1e4
H,W=cid.shape; b=50
def localmed(a):
    hb,wb=-(-H//b),-(-W//b); m=np.full((hb,wb),np.nan,'f4')
    A=np.where(F,a,np.nan)
    for i in range(hb):
        for j in range(wb):
            blk=A[i*b:(i+1)*b,j*b:(j+1)*b]; v=blk[~np.isnan(blk)]
            if v.size>200: m[i,j]=np.median(v)
    # fill nans with global median, smooth
    g=np.nanmedian(A); mm=np.where(np.isnan(m),g,m)
    wts=nd.uniform_filter((~np.isnan(m)).astype('f4'),5); val=nd.uniform_filter(np.where(np.isnan(m),0,m),5)
    sm=np.where(wts>0,val/np.maximum(wts,1e-6),g)
    return np.kron(sm,np.ones((b,b),'f4'))[:H,:W]
R={}
for y in Y: R[y]=N[y]/localmed(N[y]); print(y,'done',flush=True)
np.savez_compressed('rel.npz',**{str(y):R[y].astype('f2') for y in Y})
