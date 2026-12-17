import io
import zipfile
import pytest
from aeris.http_zip import RangeFile

def test_zip_random_access(monkeypatch):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("Czech/train/hello.txt",b"actual archive bytes"*100)
        z.writestr("China_Drone/train/world.txt",b"second archive member")
    blob=b.getvalue()
    class Response(io.BytesIO):
        status=206
        def __init__(self,a,b):
            super().__init__(blob[a:b+1])
            self.headers={"Content-Range":f"bytes {a}-{b}/{len(blob)}","ETag":"test-version"}
        def geturl(self):return "https://example.invalid/archive"
    def opener(req,timeout):
        a,b=map(int,req.get_header("Range").split("=")[1].split("-"))
        return Response(a,b)
    monkeypatch.setattr("urllib.request.urlopen",opener)
    with RangeFile("https://example.invalid/archive",len(blob),block_size=64,budget=4096,cache_blocks=4) as remote:
        with zipfile.ZipFile(remote) as z:
            assert z.read("China_Drone/train/world.txt")==b"second archive member"
            assert z.read("Czech/train/hello.txt")==b"actual archive bytes"*100
        assert remote.transferred>0

def test_ignoring_range_is_rejected(monkeypatch):
    class Response(io.BytesIO):
        status=200
        headers={}
    monkeypatch.setattr("urllib.request.urlopen",lambda *a,**k:Response(b"data"))
    with RangeFile("https://example.invalid/archive",100,block_size=64,budget=1024) as f:
        with pytest.raises(RuntimeError,match="did not honor"):
            f.read(1)
