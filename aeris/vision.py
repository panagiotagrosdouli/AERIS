"""Run an actual local model over an authorized recorded video."""
import argparse,json,math
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video",required=True,type=Path)
    p.add_argument("--model",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--stride",type=int,default=5)
    p.add_argument("--confidence",type=float,default=0.4)
    a=p.parse_args()
    if not a.video.is_file() or not a.model.is_file(): p.error("video and model must be local files")
    if a.stride<1 or not 0<a.confidence<1: p.error("invalid stride or confidence")
    import cv2
    from ultralytics import YOLO
    model=YOLO(str(a.model))
    if model.task!="detect": p.error("object detection model required")
    cap=cv2.VideoCapture(str(a.video))
    try:
        if not cap.isOpened(): raise RuntimeError("Cannot open video")
        fps=cap.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps<=0: raise RuntimeError("Unknown FPS")
        frame=0
        with a.output.open("x",encoding="utf-8") as out:
            while True:
                ok,img=cap.read()
                if not ok: break
                if frame%a.stride==0:
                    result=model.predict(img,conf=a.confidence,verbose=False)[0]
                    boxes=[{"class":result.names[int(b.cls.item())],"confidence":float(b.conf.item()),"xyxy":b.xyxy[0].tolist()} for b in result.boxes]
                    out.write(json.dumps({"frame":frame,"video_time_s":frame/fps,"detections":boxes})+"\n")
                frame+=1
        if frame==0: raise RuntimeError("No readable frames")
        print(f"Read {frame} frames")
    finally: cap.release()
if __name__=="__main__": main()
