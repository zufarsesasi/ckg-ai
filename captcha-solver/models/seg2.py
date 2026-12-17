import sys, glob, os, numpy as np, cv2
from sklearn.svm import SVC
from sklearn.model_selection import KFold
from skimage.feature import hog as skhog
D=sys.argv[1]; THR=int(sys.argv[2]) if len(sys.argv)>2 else 50
fs=sorted(f for f in glob.glob(D+'/*.*') if os.path.isfile(f)); labs=[os.path.basename(f).split('.')[0].split('_')[0] for f in fs]
K=np.ones((2,2),np.uint8)
def runs(col):
    r=[];s=None
    for i,c in enumerate(list(col)+[0]):
        if c>0 and s is None: s=i
        if c==0 and s is not None: r.append([s,i]); s=None
    return r
def segment(m):
    col=m.sum(0); r=[x for x in runs(col) if col[x[0]:x[1]].sum()>15]; forced=len(r)!=4
    while len(r)>4:
        ink=[col[a:b].sum() for a,b in r]; i=int(np.argmin(ink))
        if ink[i] < 0.3*np.median(ink): del r[i]; continue
        gaps=[r[i+1][0]-r[i][1] for i in range(len(r)-1)]; i=int(np.argmin(gaps))
        r[i]=[r[i][0],r[i+1][1]]; del r[i+1]
    while len(r)<4:
        i=int(np.argmax([b-a for a,b in r])); a,b=r[i]
        lo,hi=a+(b-a)//4, b-(b-a)//4; cut=lo+int(np.argmin(col[lo:hi])) if hi>lo else (a+b)//2
        r[i:i+1]=[[a,cut],[cut,b]]
    return r, forced
def crop(g,m,a,b):
    sub=m[:,a:b]; ys=np.where(sub.sum(1)>0)[0]
    y0,y1=(ys[0],ys[-1]+1) if len(ys) else (0,50)
    c=g[max(0,y0-2):y1+2, max(0,a-2):b+2].astype(np.float32)
    h,w=c.shape; s=max(h,w); pad=np.zeros((s,s),np.float32)
    pad[(s-h)//2:(s-h)//2+h,(s-w)//2:(s-w)//2+w]=c
    return cv2.resize(pad,(28,28))
def feat(c): return np.concatenate([skhog(c,orientations=9,pixels_per_cell=(4,4),cells_per_block=(2,2)), c.ravel()/255*0.3])
def crops(path):
    im=cv2.imread(path); g=255-cv2.medianBlur(im.min(axis=2),3)
    m=cv2.morphologyEx((g>THR).astype(np.uint8),cv2.MORPH_OPEN,K)
    r,forced=segment(m); return [crop(g,m,a,b) for a,b in r], forced
def augment(c, rng):
    out=[c]
    for _ in range(6):
        M=cv2.getRotationMatrix2D((14,14),rng.uniform(-10,10),rng.uniform(0.9,1.1))
        M[:,2]+=rng.uniform(-2,2,2); out.append(cv2.warpAffine(c,M,(28,28)))
    return out
C=[crops(f) for f in fs]
if __name__=='__main__':
    rng=np.random.default_rng(0); res={}; conf={}
    for tr,te in KFold(5,shuffle=True,random_state=0).split(fs):
        X=[];y=[]
        for j in tr:
            for c,ch in zip(C[j][0],labs[j]):
                for a in augment(c,rng): X.append(feat(a)); y.append(ch)
        m=SVC(C=10,gamma='scale',probability=True,random_state=0).fit(X,y)
        for j in te:
            P=m.predict_proba([feat(c) for c in C[j][0]])
            p=''.join(m.classes_[P.argmax(1)]); res[j]=p; conf[j]=P.max(1).min()
    ok={j:res[j]==labs[j] for j in res}
    n=len(fs); print(f"THR={THR} captcha acc {sum(ok.values())}/{n}={sum(ok.values())/n:.1%}  digit acc {sum(sum(a==b for a,b in zip(res[j],labs[j])) for j in res)/(4*n):.1%}")
    for name,idx in [("natural4",[j for j in res if not C[j][1]]),("forced",[j for j in res if C[j][1]]),("PNG",[j for j in res if fs[j].endswith('png')]),("JPG",[j for j in res if fs[j].endswith('jpg')])]:
        print(f"  {name}: {sum(ok[j] for j in idx)}/{len(idx)}")
    for t in [0.0,0.4,0.5,0.6,0.7]:
        ans=[j for j in res if conf[j]>=t]; print(f"  reject<{t}: answers {len(ans)/n:.0%}, precision {sum(ok[j] for j in ans)/max(1,len(ans)):.1%}")
    print("misses:",[(os.path.basename(fs[j]),res[j]) for j in res if not ok[j]])
