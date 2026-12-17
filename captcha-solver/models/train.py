import sys, os, re, json, pickle, time, multiprocessing as mp, numpy as np
if len(sys.argv)!=3: sys.exit('usage: python train.py <dataset_dir> <output.pkl>')
OUT=sys.argv.pop()
import seg2 as S
from sklearn.svm import SVC
from sklearn.model_selection import KFold
pat=re.compile(r'^\d{4}(_v\d+)?\.(jpg|png)$'); B=lambda j: os.path.basename(S.fs[j])
idx=[j for j in range(len(S.fs)) if pat.match(B(j))]
def fit(ids, seed=0):
    rng=np.random.default_rng(seed); X=[];y=[]
    for j in ids:
        for c,ch in zip(S.C[j][0],S.labs[j]):
            for a in S.augment(c,rng): X.append(S.feat(a)); y.append(ch)
    return SVC(C=10,gamma='scale',probability=True,random_state=0,cache_size=300).fit(X,y)
folds=list(KFold(5,shuffle=True,random_state=0).split(idx))
def job(k):
    t=time.time()
    if k==5:
        pickle.dump(fit(idx),open(OUT,'wb')); out=[]
    else:
        tr,te=folds[k]; m=fit([idx[i] for i in tr]); out=[]
        for i in te:
            P=m.predict_proba([S.feat(c) for c in S.C[idx[i]][0]]); out.append((idx[i],''.join(m.classes_[P.argmax(1)]),float(P.max(1).min())))
    print('job',k,'done',round((time.time()-t)/60,1),'min',flush=True); return out
if __name__=='__main__':
    print("labeled images:",len(idx),flush=True)
    with mp.get_context('fork').Pool(4) as p: R=sum(p.map(job,[5,0,1,2,3,4],chunksize=1),[])
    n=len(R); ok={j:r==S.labs[j] for j,r,_ in R}
    print(f"CV captcha {sum(ok.values())}/{n}={sum(ok.values())/n:.1%} digit {sum(a==b for j,r,_ in R for a,b in zip(r,S.labs[j]))/(4*n):.1%}")
    for e in ('png','jpg'):
        q=[j for j in ok if S.fs[j].endswith(e)]; print(e,sum(ok[j] for j in q),len(q))
    for t in (.5,.6,.7,.8):
        a=[j for j,_,c in R if c>=t]; print(f"conf>={t}: answers {len(a)/n:.1%} precision {sum(ok[j] for j in a)}/{len(a)}={sum(ok[j] for j in a)/len(a):.1%}")
    print("misses:",sorted((B(j),r,round(c,2)) for j,r,c in R if not ok[j]))
