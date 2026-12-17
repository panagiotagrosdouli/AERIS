"""Retrieve original Ontario annual pavement CSVs and inventory their schema.

No guessed segment IDs, joins or labels. Raw data is not redistributed by CI.
"""
import argparse,csv,hashlib,io,json,urllib.request
from pathlib import Path
from .benchmark import sha

BASE="https://data.ontario.ca/dataset/01dfc06c-6ef0-4fd0-a010-8ba20e3c9d10/resource/"
URLS={2022:BASE+"64167bbb-8313-4574-ac07-861793b58916/download/2022_opendata.csv",2023:BASE+"3ebf51cf-f457-4a17-a297-2d9fe01c5dbe/download/2023_opendata.csv"}

def inventory(path):
    raw=Path(path).read_bytes()
    try:txt=raw.decode("utf-8-sig")
    except UnicodeDecodeError:txt=raw.decode("cp1252")
    if txt.lstrip().startswith("<"):raise ValueError("Expected CSV, got markup")
    dialect=csv.Sniffer().sniff(txt[:16000],delimiters=",;\t")
    rows=csv.reader(io.StringIO(txt),dialect)
    sample=[];widths={};total=0
    for row in rows:
        if not any(x.strip() for x in row):continue
        total+=1;widths[len(row)]=widths.get(len(row),0)+1
        if len(sample)<8:sample.append(row)
    if total<10:raise ValueError("Unexpectedly small CSV")
    return {"nonempty_rows":total,"field_count_histogram":widths,"first_rows":sample,"delimiter":dialect.delimiter}

def run(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    results={}
    for year,url in URLS.items():
        path=out/f"{year}.csv"
        req=urllib.request.Request(url,headers={"User-Agent":"AERIS pavement research/1.0"})
        with urllib.request.urlopen(req,timeout=90) as r,path.open("xb") as f:
            size=0
            while chunk:=r.read(1024*1024):
                size+=len(chunk)
                if size>100_000_000:raise ValueError("Download exceeds 100 MB")
                f.write(chunk)
        results[str(year)]={"url":url,"sha256":sha(path),"bytes":path.stat().st_size,**inventory(path)}
    result={"origin":"official observed pavement survey CSV","publisher":"Government of Ontario","license":"Open Government Licence – Ontario","years":results,"limitations":"Schema audit only. No temporal joins, model fitting or claim of untreated deterioration."}
    (out/"inventory.json").write_text(json.dumps(result,indent=2,ensure_ascii=True));print(json.dumps(result,indent=2));return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",required=True,type=Path);a=p.parse_args();run(a.out)
