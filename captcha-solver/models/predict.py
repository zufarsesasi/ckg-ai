import sys, os, pickle
if len(sys.argv)<3: sys.exit('usage: python predict.py <model.pkl> <image> [image ...]')
MODEL,IMGS=sys.argv[1],sys.argv[2:]
sys.argv=['x',os.devnull]  # seg2 loads the dataset in argv[1] on import; predicting needs none
import seg2 as S
m=pickle.load(open(MODEL,'rb'))
for f in IMGS:
    P=m.predict_proba([S.feat(c) for c in S.crops(f)[0]])
    print(os.path.basename(f), ''.join(m.classes_[P.argmax(1)]), round(float(P.max(1).min()),2))
