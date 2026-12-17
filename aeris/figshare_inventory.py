"""Inspect the authors' official versioned dataset metadata without downloading images."""
import json
from .rdd_public import figshare_files
if __name__=="__main__":
    print(json.dumps([{k:f.get(k) for k in ("name","id","size","downloadUrl","computed_md5")} for f in figshare_files()],indent=2))
