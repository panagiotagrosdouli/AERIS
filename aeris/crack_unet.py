"""Small U-Net crack segmentation experiment on original, research-only CrackForest.

Keep the prior 35-image development evaluation set; tune only on 17 of the
original 82 training images. The previously examined evaluation set is not
a fresh independent test. No images, masks or weights are published by CI.
"""
import argparse,csv,json,random,statistics
from pathlib import Path
from .crackforest import SOURCE,COMMIT,load_mask,measure
from .benchmark import sha

def split_pairs(root):
    root=Path(root)
    images={p.stem:p for p in (root/"image").glob("*.jpg")}
    masks={p.stem:p for p in (root/"groundTruth").glob("*.mat")}
    if set(masks)-set(images):raise ValueError("Missing annotated images")
    pairs=[(images[k],masks[k]) for k in sorted(masks) if k!="042"]
    if len(pairs)!=117 or len({sha(i) for i,m in pairs})!=117:raise ValueError("Expected 117 distinct annotated images")
    random.Random(42).shuffle(pairs)
    return pairs[:65],pairs[65:82],pairs[82:]

def network():
    import torch
    from torch import nn
    def block(a,b):return nn.Sequential(nn.Conv2d(a,b,3,padding=1),nn.GroupNorm(4,b),nn.ReLU(),nn.Conv2d(b,b,3,padding=1),nn.GroupNorm(4,b),nn.ReLU())
    class UNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.a=block(1,8);self.b=block(8,16);self.c=block(16,32)
            self.pool=nn.MaxPool2d(2)
            self.up1=nn.ConvTranspose2d(32,16,2,stride=2);self.d=block(32,16)
            self.up2=nn.ConvTranspose2d(16,8,2,stride=2);self.e=block(16,8)
            self.out=nn.Conv2d(8,1,1)
        def forward(self,x):
            a=self.a(x);b=self.b(self.pool(a));c=self.c(self.pool(b))
            d=self.d(torch.cat([self.up1(c),b],1))
            return self.out(self.e(torch.cat([self.up2(d),a],1)))
    return UNet()

def run(root,out,epochs=8):
    import numpy as np
    import torch
    import torch.nn.functional as F
    from PIL import Image
    if not 1<=epochs<=100:raise ValueError("Invalid epochs")
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    train,val,test=split_pairs(root)
    torch.manual_seed(42);torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    rng=np.random.default_rng(42)
    size=(240,160)
    def load(pair):
        i,m=pair
        with Image.open(i) as im:
            gray=im.convert("L")
            mask=load_mask(m)
            if (gray.height,gray.width)!=mask.shape:raise ValueError("Image/mask dimensions differ")
            x=np.array(gray.resize(size,Image.Resampling.BILINEAR),dtype=np.float32)/255
        return torch.from_numpy(x)[None,None],mask
    def training(pair):
        x,m=load(pair)
        # Keep label 2 at downsampling via area pooling; ignored pixels contribute no loss.
        y=torch.from_numpy((m==2).astype(np.float32))[None,None]
        v=torch.from_numpy(((m==1)|(m==2)).astype(np.float32))[None,None]
        y=F.adaptive_max_pool2d(y,(size[1],size[0]))
        v=F.adaptive_avg_pool2d(v,(size[1],size[0]))
        return x,y,(v==1)|(y==1)
    batches=[training(pair) for pair in train]
    pos=sum(float((y*v).sum()) for x,y,v in batches);neg=sum(float(((1-y)*v).sum()) for x,y,v in batches)
    if pos<=0 or neg<=0:raise ValueError("Missing training class")
    weight=torch.tensor(min(20.,neg/pos),dtype=torch.float32)
    model=network();opt=torch.optim.AdamW(model.parameters(),lr=.001)
    manifest={"origin":"observed images with human annotations","source":SOURCE,"source_commit_expected":COMMIT,"license":"non-commercial research only","seed":42,"epochs":epochs,"input_size_wh":size,"train_pos_weight":float(weight),"train":[{"id":i.stem,"image_sha256":sha(i),"mask_sha256":sha(m)} for i,m in train],"validation":[{"id":i.stem,"image_sha256":sha(i),"mask_sha256":sha(m)} for i,m in val],"evaluation":[{"id":i.stem,"image_sha256":sha(i),"mask_sha256":sha(m)} for i,m in test],"limitations":"Previously examined evaluation split; unknown scene dependence; reduced-resolution inputs and approximate training labels. Validation selects epoch and threshold. No pothole labels, road georegistration or commercial use."}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    def evaluate(pairs,thresholds):
        model.eval();results={t:[] for t in thresholds}
        with torch.no_grad():
            for pair in pairs:
                x,m=load(pair)
                logits=F.interpolate(model(x),size=m.shape,mode="bilinear",align_corners=False)[0,0]
                prob=logits.sigmoid().numpy()
                valid=(m==1)|(m==2);truth=m==2
                for t in thresholds:
                    p=prob>=t
                    vals=[int(np.sum(valid & q)) for q in (truth&p,~truth&p,truth&~p,~truth&~p)]
                    results[t].append(dict(image_id=pair[0].stem,**measure(*vals)))
        return results
    best=None;history=[]
    for epoch in range(1,epochs+1):
        model.train();losses=[]
        for start in range(0,len(batches),4):
            # Shuffle image indices once per epoch.
            if start==0:order=rng.permutation(len(batches))
            subset=[batches[i] for i in order[start:start+4]]
            x,y,v=(torch.cat([r[j] for r in subset],0) for j in range(3))
            if rng.random()<.5:x,y,v=(q.flip(-1) for q in (x,y,v))
            opt.zero_grad()
            logits=model(x)
            bce=(F.binary_cross_entropy_with_logits(logits,y,pos_weight=weight,reduction="none")*v).sum()/v.sum().clamp_min(1)
            p=logits.sigmoid()*v
            dice=1-(2*(p*y).sum()+1)/((p.sum()+(y*v).sum())+1)
            loss=bce+dice;loss.backward();opt.step();losses.append(float(loss.detach()))
        res=evaluate(val,[.3,.5,.7,.85])
        scores={t:statistics.mean(r["f1"] for r in rows) for t,rows in res.items()}
        threshold=max(scores,key=lambda t:(scores[t],t))
        history.append(dict(epoch=epoch,loss=statistics.mean(losses),validation_macro_f1=scores[threshold],threshold=threshold))
        if best is None or scores[threshold]>best[0]:
            best=(scores[threshold],epoch,threshold,{k:v.detach().clone() for k,v in model.state_dict().items()})
    model.load_state_dict(best[3])
    rows=evaluate(test,[best[2]])[best[2]]
    for name,data in (("per_image.csv",rows),("training.csv",history)):
        with (out/name).open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    result={"origin":"evaluation on original CrackForest annotations","train_images":len(train),"validation_images":len(val),"evaluation_images":len(test),"selected_epoch":best[1],"selected_threshold":best[2],"validation_macro_f1":best[0],"model_parameters":sum(p.numel() for p in model.parameters()),"micro":measure(*(sum(r[k] for r in rows) for k in ("tp","fp","fn","tn"))),"macro_image_f1":statistics.mean(r["f1"] for r in rows),"torch_version":torch.__version__,"limitations":manifest["limitations"]}
    (out/"metrics.json").write_text(json.dumps(result,indent=2,allow_nan=False));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--dataset",required=True,type=Path);p.add_argument("--out",required=True,type=Path);p.add_argument("--epochs",type=int,default=8)
    a=p.parse_args();run(a.dataset,a.out,a.epochs)
