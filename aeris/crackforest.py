"""Non-commercial research: supervised crack-pixel segmentation on original CFD images."""
import argparse,csv,json,math,random,statistics
from pathlib import Path
from .benchmark import sha

SOURCE="https://github.com/cuilimeng/CrackForest-dataset"
COMMIT="ed57c2d96754e6c7d105805cd29aeeb3a799f267"

def load_mask(path):
    import numpy as np
    from scipy.io import loadmat
    g=loadmat(path,simplify_cells=True)["groundTruth"]
    if isinstance(g,(list,np.ndarray)):
        if len(g)!=1:raise ValueError("Unexpected number of ground-truth structures")
        g=g[0]
    m=np.asarray(g["Segmentation"])
    if m.ndim!=2 or not set(np.unique(m)).issubset({1,2,3,4}):raise ValueError("Unexpected ground-truth labels")
    return m

def features(img):
    import numpy as np
    from scipy.ndimage import gaussian_filter,gaussian_gradient_magnitude
    gray=img.astype(np.float32)/255
    channels=[gray]
    for sigma in (1,2,4,8):
        mean=gaussian_filter(gray,sigma)
        sd=np.sqrt(np.maximum(0,gaussian_filter(gray*gray,sigma)-mean*mean))
        channels.extend([gray-mean,sd,gaussian_gradient_magnitude(gray,sigma)])
    return np.stack(channels,axis=-1)

def measure(tp,fp,fn,tn):
    return {"precision":tp/(tp+fp) if tp+fp else 0.,"recall":tp/(tp+fn) if tp+fn else 0.,"f1":2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0.,"crack_iou":tp/(tp+fp+fn) if tp+fp+fn else 0.,"tp":tp,"fp":fp,"fn":fn,"tn":tn}

def run(root,out):
    import numpy as np
    from PIL import Image
    from sklearn.ensemble import RandomForestClassifier
    root,out=Path(root),Path(out);out.mkdir(parents=True,exist_ok=False)
    pairs=[]
    images={p.stem:p for p in (root/"image").glob("*.jpg")}
    masks={p.stem:p for p in (root/"groundTruth").glob("*.mat")}
    unannotated=sorted(set(images)-set(masks))
    if set(masks)-set(images):raise ValueError("Annotated image missing")
    for ident,mask in sorted(masks.items()):
        if ident=="042":continue # predeclared image/mask mismatch
        pairs.append((images[ident],mask))
    if len(pairs)!=117:raise ValueError(f"Expected 117 pairs after exclusion, got {len(pairs)}")
    hashes=[sha(i) for i,m in pairs]
    if len(set(hashes))!=len(hashes):raise ValueError("Exact duplicate source images require group split")
    random.Random(42).shuffle(pairs)
    train,test=pairs[:82],pairs[82:]
    manifest={"origin":"observed images with human annotations","source":SOURCE,"source_commit_expected":COMMIT,"license":"non-commercial research only; source README","seed":42,"excluded":["042: published image/mask mismatch"],"unannotated_images_excluded":unannotated,"train":[{"id":i.stem,"image_sha256":sha(i),"mask_sha256":sha(m)} for i,m in train],"test":[{"id":i.stem,"image_sha256":sha(i),"mask_sha256":sha(m)} for i,m in test],"label_rule":"class 2 positive; class 1 negative; classes 3/4 ignored","limitations":"Image-level random split; unknown nearby-scene dependence. Crack segmentation only, no pothole labels. Research-only evaluation; no raw images or weights redistributed."}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    def pair(i,m):
        with Image.open(i) as im:gray=np.asarray(im.convert("L"))
        mask=load_mask(m)
        if gray.shape!=mask.shape:raise ValueError("Image/mask dimensions differ: "+i.stem)
        return gray,mask
    rng=np.random.default_rng(42);xs=[];ys=[]
    for i,m in train:
        gray,mask=pair(i,m);f=features(gray).reshape(-1,13);labels=mask.ravel()
        for cls in (1,2):
            ix=np.flatnonzero(labels==cls)
            if len(ix):
                ix=rng.choice(ix,size=min(600,len(ix)),replace=False);xs.append(f[ix]);ys.append(np.full(len(ix),cls==2,dtype=np.uint8))
    X=np.concatenate(xs);Y=np.concatenate(ys)
    model=RandomForestClassifier(n_estimators=48,max_depth=14,min_samples_leaf=4,n_jobs=2,random_state=42)
    model.fit(X,Y)
    rows=[]
    for i,m in test:
        gray,mask=pair(i,m);valid=(mask==1)|(mask==2);truth=mask==2
        pred=model.predict(features(gray).reshape(-1,13)).reshape(mask.shape).astype(bool)
        # Fixed simple dark-pixel baseline, not optimized on test.
        baseline=gray<80
        for name,p in (("random_forest",pred),("dark_threshold_80",baseline)):
            tp=int(np.sum(valid & truth & p));fp=int(np.sum(valid & ~truth & p));fn=int(np.sum(valid & truth & ~p));tn=int(np.sum(valid & ~truth & ~p))
            rows.append(dict(image_id=i.stem,model=name,**measure(tp,fp,fn,tn)))
    with (out/"per_image.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    metrics={}
    for name in ("random_forest","dark_threshold_80"):
        subset=[r for r in rows if r["model"]==name]
        metrics[name]={"micro":measure(*(sum(r[k] for r in subset) for k in ("tp","fp","fn","tn"))),"macro_image_f1":statistics.mean(r["f1"] for r in subset)}
    result={"origin":"evaluation on original CrackForest annotations","train_images":len(train),"test_images":len(test),"training_pixels":len(Y),"metrics":metrics,"limitations":manifest["limitations"]}
    (out/"metrics.json").write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--dataset",required=True,type=Path);p.add_argument("--out",required=True,type=Path)
    a=p.parse_args();run(a.dataset,a.out)
