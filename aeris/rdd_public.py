"""Download official RDD2022 country archives and run a bounded cross-domain detector experiment."""
import argparse,hashlib,json,random,shutil,urllib.request,urllib.error,zipfile,xml.etree.ElementTree as ET
from pathlib import Path,PurePosixPath
from .rdd import voc,prepare,CLASSES
from .benchmark import sha
from .http_zip import RangeFile

BASE="https://bigdatacup.s3.ap-northeast-1.amazonaws.com/2022/CRDDC2022/RDD2022/Country_Specific_Data_CRDDC2022/"
SOURCES={"Czech":"RDD2022_Czech.zip","China_Drone":"RDD2022_China_Drone.zip"}
REF="https://doi.org/10.6084/m9.figshare.21431547.v1"
WEIGHTS="https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt"

def fetch(url,path,limit=900_000_000):
    request=urllib.request.Request(url,headers={"User-Agent":"AERIS research dataset downloader/0.4"})
    with urllib.request.urlopen(request,timeout=120) as r,path.open("xb") as f:
        size=0
        while chunk:=r.read(1024*1024):
            size+=len(chunk)
            if size>limit: raise ValueError("Download exceeded limit")
            f.write(chunk)
    return sha(path)

FIGSHARE_API="https://api.figshare.com/v2/articles/21431547/versions/1"

def figshare_files():
    req=urllib.request.Request(FIGSHARE_API,headers={"User-Agent":"AERIS research/0.5","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=90) as r:
        raw=json.load(r)
    if not raw.get("files"): raise ValueError("No files listed by Figshare")
    return raw["files"]

def file_url(f):
    return f.get("downloadUrl") or f.get("download_url") or f"https://figshare.com/ndownloader/files/{int(f['id'])}"

def archive_for(country,root,local,cache):
    if local is not None:
        return Path(local),None,{"origin":"user-provided original archive","sha256":sha(local)}
    dest=root/SOURCES[country];url=BASE+SOURCES[country]
    try:
        return dest,None,{"url":url,"sha256":fetch(url,dest)}
    except (urllib.error.URLError,TimeoutError) as e:
        dest.unlink(missing_ok=True)
        error=str(e)
        print(f"Primary source unavailable for {country}: {error}; trying authors' Figshare",flush=True)
    if "files" not in cache:cache["files"]=figshare_files()
    files=cache["files"]
    exact=[f for f in files if f["name"].lower() in (SOURCES[country].lower(),country.lower()+".zip")]
    if len(exact)==1:
        f=exact[0]
        return dest,None,{"url":file_url(f),"sha256":fetch(file_url(f),dest),"primary_error":error,"figshare_id":f["id"]}
    whole=[f for f in files if f["name"].lower() in ("rdd2022.zip","rdd2022_released_through_crddc2022.zip")]
    if len(whole)!=1:raise RuntimeError("Figshare has no uniquely identifiable official RDD2022 ZIP; provide original country archives explicitly")
    f=whole[0]
    if "remote" not in cache:
        cache["remote"]=RangeFile(file_url(f),int(f["size"]))
    reader=cache["remote"]
    info={"url":file_url(f),"archive_name":f["name"],"archive_size_bytes":f["size"],"published_archive_md5":f.get("computed_md5"),"primary_error":error,"figshare_id":f["id"],"archive_scope":"partial HTTP Range; full-archive checksum not independently verified"}
    with zipfile.ZipFile(reader) as z:
        nested=[name for name in z.namelist() if PurePosixPath(name).name.lower() in (SOURCES[country].lower(),country.lower()+".zip")]
        if len(nested)>1:raise ValueError("Multiple matching nested archives")
        if nested:
            if z.getinfo(nested[0]).file_size>900_000_000:raise ValueError("Nested archive too large")
            with z.open(nested[0]) as member,dest.open("xb") as target:shutil.copyfileobj(member,target)
            return dest,None,{**info,"nested_path":nested[0],"nested_sha256":sha(dest)}
    return reader,country,info

def select(archive,root,n,seed,country=None):
    root.mkdir(parents=True,exist_ok=False)
    images=root/"images";xmls=root/"annotations"/"xmls"
    images.mkdir();xmls.mkdir(parents=True)
    stats={"unsupported_class":0,"missing_image":0,"invalid_annotation":0,"eligible":0,"inspected_annotations":0}
    chosen=[]
    with zipfile.ZipFile(archive) as z:
        names=sorted(name for name in z.namelist() if country is None or any(part.lower() in (country.lower(),('rdd2022_'+country).lower()) for part in PurePosixPath(name).parts))
        bystem={}
        for name in names:
            p=PurePosixPath(name)
            if p.suffix.lower() in (".jpg",".jpeg",".png") and "train" in [x.lower() for x in p.parts]:
                bystem.setdefault(p.stem,[]).append(name)
        candidates=[]
        annotations=[name for name in names if PurePosixPath(name).suffix.lower()==".xml" and "train" in [x.lower() for x in PurePosixPath(name).parts]]
        if isinstance(archive,RangeFile):
            random.Random(seed).shuffle(annotations)
            stats["selection_scope"]="randomized scan stopped after enough valid examples"
        else:stats["selection_scope"]="all annotations scanned"
        for name in annotations:
            stats["inspected_annotations"]+=1
            p=PurePosixPath(name)
            if p.suffix.lower()!=".xml" or "train" not in [x.lower() for x in p.parts]: continue
            if len(bystem.get(p.stem,[]))!=1:
                stats["missing_image"]+=1;continue
            if z.getinfo(name).file_size>1_000_000:
                stats["invalid_annotation"]+=1;continue
            try:
                raw=z.read(name);r=ET.fromstring(raw)
                classes={o.findtext("name") for o in r.findall("object")}
                if classes-set(CLASSES):
                    stats["unsupported_class"]+=1;continue
                probe=root/"probe.xml";probe.write_bytes(raw)
                voc(probe)
            except (ValueError,TypeError,AttributeError,ET.ParseError):
                stats["invalid_annotation"]+=1;continue
            candidates.append((name,bystem[p.stem][0],sorted(classes)))
            if isinstance(archive,RangeFile) and len(candidates)>=n:break
        stats["eligible"]=len(candidates)
        if len(candidates)<n: raise ValueError(f"Only {len(candidates)} valid annotated images, need {n}")
        rng=random.Random(seed)
        rng.shuffle(candidates)
        for i,(annotation,image,classes) in enumerate(candidates[:n]):
            stem=f"{i:06d}"
            dst=images/(stem+PurePosixPath(image).suffix.lower())
            label=xmls/(stem+".xml")
            if z.getinfo(image).file_size>20_000_000: raise ValueError("Image too large")
            dst.write_bytes(z.read(image));label.write_bytes(z.read(annotation))
            chosen.append({"image":image,"annotation":annotation,"image_sha256":sha(dst),"annotation_sha256":sha(label),"classes":classes})
        (root/"probe.xml").unlink(missing_ok=True)
    return {"stats":stats,"selected":chosen}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--train-n",type=int,default=192)
    p.add_argument("--val-n",type=int,default=96)
    p.add_argument("--epochs",type=int,default=3)
    p.add_argument("--device",default="cpu")
    p.add_argument("--czech-archive",type=Path)
    p.add_argument("--china-drone-archive",type=Path)
    a=p.parse_args()
    if min(a.train_n,a.val_n,a.epochs)<1: p.error("Positive experiment sizes required")
    root=a.out.resolve();root.mkdir(parents=True,exist_ok=False)
    manifest={"reference":REF,"origin":"real RDD2022 images and original annotations","status":"running","seed":42,"epochs":a.epochs,"image_size":320,"train_country":"Czech","validation_domain":"China_Drone","limitations":"Small fixed random subsets; cross-domain development evaluation, not an independent final test; excludes XMLs with unsupported classes or invalid boxes; not a geographically registered road survey."}
    def save(): (root/"manifest.json").write_text(json.dumps(manifest,indent=2))
    save()
    try:
        cache={}
        for country,split,n,local in (("Czech","train",a.train_n,a.czech_archive),("China_Drone","val",a.val_n,a.china_drone_archive)):
            archive,scope,source=archive_for(country,root,local,cache)
            manifest[split]={"archive":source,**select(archive,root/split,n,42,scope)}
            if "remote" in cache:manifest["partial_archive_bytes_transferred"]=cache["remote"].transferred
            save()
        if "remote" in cache:cache["remote"].close()
        data=prepare(root/"train",root/"val",root/"yolo")
        weights=root/"yolov8n.pt";manifest["weights"]={"url":WEIGHTS,"sha256":fetch(WEIGHTS,weights,50_000_000)};save()
        from ultralytics import YOLO
        import ultralytics,torch
        manifest["versions"]={"ultralytics":ultralytics.__version__,"torch":torch.__version__}
        model=YOLO(str(weights))
        model.train(data=str(data),epochs=a.epochs,imgsz=320,batch=8,workers=0,device=a.device,seed=42,deterministic=True,project=str(root),name="training",exist_ok=False,plots=False,amp=False,patience=0)
        best=root/"training"/"weights"/"best.pt"
        if not best.is_file(): raise RuntimeError("Training produced no best checkpoint")
        trained=YOLO(str(best))
        result=trained.val(data=str(data),split="val",imgsz=320,batch=8,workers=0,device=a.device,plots=False,project=str(root),name="validation")
        metrics={"origin":"evaluation on original RDD2022 annotations","train_images":a.train_n,"validation_images":a.val_n,"epochs":a.epochs,"map50":float(result.box.map50),"map50_95":float(result.box.map),"mean_precision":float(result.box.mp),"mean_recall":float(result.box.mr),"weights_sha256":sha(best),"speed_ms":{k:float(v) for k,v in result.speed.items()}}
        (root/"metrics.json").write_text(json.dumps(metrics,indent=2,allow_nan=False))
        manifest["status"]="completed";print(json.dumps(metrics,indent=2))
    except Exception:
        manifest["status"]="failed";raise
    finally: save()
if __name__=="__main__": main()
