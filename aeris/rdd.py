"""Prepare explicit RDD2022 Pascal VOC train/validation sets and train a real YOLO detector."""
import argparse
import hashlib
import json
import math
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

CLASSES=("D00","D10","D20","D40")

def voc(xml):
    root=ET.parse(xml).getroot()
    w=float(root.findtext("size/width"))
    h=float(root.findtext("size/height"))
    if not math.isfinite(w+h) or min(w,h)<=0: raise ValueError("Invalid image dimensions")
    lines=[]
    for obj in root.findall("object"):
        name=obj.findtext("name")
        if name not in CLASSES: raise ValueError(f"Unexpected class {name}; review taxonomy")
        box=obj.find("bndbox")
        x1,y1,x2,y2=[float(box.findtext(k)) for k in ("xmin","ymin","xmax","ymax")]
        if not (0<=x1<x2<=w and 0<=y1<y2<=h): raise ValueError(f"Invalid box: {xml}")
        lines.append(f"{CLASSES.index(name)} {(x1+x2)/(2*w):.8f} {(y1+y2)/(2*h):.8f} {(x2-x1)/w:.8f} {(y2-y1)/h:.8f}")
    return lines

def prepare(train,val,out):
    out=Path(out).resolve()
    out.mkdir(parents=True,exist_ok=False)
    seen=set()
    manifest=[]
    for split,src in (("train",Path(train)),("val",Path(val))):
        (out/"images"/split).mkdir(parents=True)
        (out/"labels"/split).mkdir(parents=True)
        imgs=sorted(p for p in (src/"images").iterdir() if p.suffix.lower() in (".jpg",".jpeg",".png"))
        if not imgs: raise ValueError(f"No images in {src}")
        for i,img in enumerate(imgs):
            xml=src/"annotations"/"xmls"/(img.stem+".xml")
            if not xml.is_file(): raise ValueError(f"Missing annotation: {xml}")
            digest=hashlib.sha256(img.read_bytes()).hexdigest()
            if digest in seen: raise ValueError(f"Duplicate image across/in split: {img}")
            seen.add(digest)
            lines=voc(xml)
            name=f"{i:07d}_{img.stem}"
            shutil.copyfile(img,out/"images"/split/(name+img.suffix.lower()))
            (out/"labels"/split/(name+".txt")).write_text("\n".join(lines)+("\n" if lines else ""))
            manifest.append(dict(split=split,source_image=str(img.resolve()),source_annotation=str(xml.resolve()),image_sha256=digest,annotation_sha256=hashlib.sha256(xml.read_bytes()).hexdigest(),objects=len(lines)))
    (out/"dataset.json").write_text(json.dumps(manifest,indent=2))
    # JSON is a valid YAML subset; avoids unescaped paths.
    (out/"data.yaml").write_text(json.dumps(dict(path=str(out),train="images/train",val="images/val",names=dict(enumerate(CLASSES))),indent=2))
    return out/"data.yaml"

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    prep=sub.add_parser("prepare")
    for arg in ("train","val","out"): prep.add_argument("--"+arg,required=True,type=Path)
    train=sub.add_parser("train")
    for arg in ("data","weights","out"): train.add_argument("--"+arg,required=True,type=Path)
    train.add_argument("--epochs",type=int,default=50)
    train.add_argument("--device",default="cpu")
    train.add_argument("--seed",type=int,default=42)
    a=p.parse_args()
    if a.action=="prepare":
        print(prepare(a.train,a.val,a.out))
    else:
        if not a.data.is_file() or not a.weights.is_file() or a.epochs<1 or a.out.exists(): p.error("Existing input files, positive epochs and a new output directory required")
        from ultralytics import YOLO
        model=YOLO(str(a.weights.resolve()))
        if model.task!="detect": p.error("Object detection weights required")
        model.train(data=str(a.data.resolve()),epochs=a.epochs,device=a.device,seed=a.seed,project=str(a.out.resolve().parent),name=a.out.name,exist_ok=False)
        # Ultralytics writes actual training curves, weights and validation metrics.
if __name__=="__main__": main()
