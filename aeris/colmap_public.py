"""Sparse reconstruction of actual photographs from the official COLMAP sample archive."""
import argparse,json,urllib.request,zipfile,shutil,re
from pathlib import Path,PurePosixPath
from .benchmark import sha
from .reconstruction import run

URL="https://github.com/colmap/colmap/releases/download/3.11.1/south-building.zip"

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);p.add_argument("--images",type=int,default=32)
    a=p.parse_args()
    if not 3<=a.images<=128:p.error("Choose 3–128 photos")
    root=a.out.resolve();root.mkdir(parents=True,exist_ok=False)
    archive=root/"south-building.zip"
    req=urllib.request.Request(URL,headers={"User-Agent":"AERIS research photogrammetry"})
    with urllib.request.urlopen(req,timeout=120) as r,archive.open("xb") as f:
        size=0
        while chunk:=r.read(1024*1024):
            size+=len(chunk)
            if size>800_000_000:raise ValueError("Archive exceeds limit")
            f.write(chunk)
    images=root/"photos";images.mkdir()
    with zipfile.ZipFile(archive) as z:
        names=sorted(n for n in z.namelist() if PurePosixPath(n).suffix.lower() in (".jpg",".jpeg",".png") and "images" in PurePosixPath(n).parts)
        if len(names)<a.images:raise ValueError(f"Only {len(names)} image files")
        selected=names[:a.images]
        for i,n in enumerate(selected):
            if z.getinfo(n).file_size>40_000_000:raise ValueError("Image too large")
            with z.open(n) as src,(images/f"{i:04d}{PurePosixPath(n).suffix.lower()}").open("xb") as dst:shutil.copyfileobj(src,dst)
    (root/"source.json").write_text(json.dumps({"url":URL,"sha256":sha(archive),"selected":selected,"site":"UNC Chapel Hill South Building","origin":"real public sample photographs","limitations":"Infrastructure photogrammetry demonstration; not road surface or metric georegistered reconstruction."},indent=2))
    run(images,root/"reconstruction",True)
    result=[]
    for f in sorted((root/"reconstruction").glob("analysis-*.txt")):
        print(f.read_text())
        result.append({"analysis":f.name,"text":f.read_text()})
    (root/"metrics.json").write_text(json.dumps({"origin":"photogrammetry from real photographs","input_images":len(selected),"models":result},indent=2))
if __name__=="__main__":main()
