"""Run COLMAP photogrammetry on real, authorized overlapping photographs."""
import argparse,json,shutil,subprocess
from pathlib import Path
from .benchmark import sha

def run(images,out,cpu):
    images,out=Path(images).resolve(),Path(out).resolve()
    if not images.is_dir(): raise ValueError("Image directory required")
    if images==out or images in out.parents: raise ValueError("Output must be outside image directory")
    photos=sorted(p for p in images.rglob("*") if p.is_file() and p.suffix.lower() in (".jpg",".jpeg",".png",".tif",".tiff"))
    if len(photos)<3: raise ValueError("At least three overlapping photographs required")
    colmap=shutil.which("colmap")
    if not colmap: raise RuntimeError("Install COLMAP and ensure it is on PATH")
    out.mkdir(parents=True,exist_ok=False)
    (out/"sparse").mkdir()
    database=out/"features.db"
    commands=[
      [colmap,"feature_extractor","--database_path",str(database),"--image_path",str(images),"--SiftExtraction.use_gpu","0" if cpu else "1"],
      [colmap,"exhaustive_matcher","--database_path",str(database),"--SiftMatching.use_gpu","0" if cpu else "1"],
      [colmap,"mapper","--database_path",str(database),"--image_path",str(images),"--output_path",str(out/"sparse")]
    ]
    manifest={"origin":"photogrammetry_from_supplied_images","images":[{"name":str(p.relative_to(images)),"sha256":sha(p)} for p in photos],"commands":commands,"status":"running"}
    def save(): (out/"manifest.json").write_text(json.dumps(manifest,indent=2))
    save()
    try:
        for i,cmd in enumerate(commands):
            with (out/f"colmap-{i}.log").open("w") as log:
                subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
        models=sorted(p for p in (out/"sparse").iterdir() if p.is_dir() and (p/"points3D.bin").is_file())
        if not models: raise RuntimeError("No reconstructed sparse model")
        outputs=[]
        for i,model in enumerate(models):
            ply=out/f"model-{i}.ply"
            with (out/f"analysis-{i}.txt").open("w") as log:
                subprocess.run([colmap,"model_analyzer","--path",str(model)],stdout=log,stderr=subprocess.STDOUT,check=True)
            subprocess.run([colmap,"model_converter","--input_path",str(model),"--output_path",str(ply),"--output_type","PLY"],check=True)
            outputs.append(ply.name)
        manifest.update(status="completed",point_clouds=outputs)
        return outputs
    except Exception:
        manifest["status"]="failed"
        raise
    finally: save()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--cpu",action="store_true")
    a=p.parse_args()
    print(json.dumps(run(a.images,a.out,a.cpu),indent=2))
if __name__=="__main__": main()
