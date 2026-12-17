"""Bounded, seekable HTTP byte-range input for an official public ZIP.

Reject servers that ignore Range, unexpected archive sizes and short responses.
Never store the temporary signed redirect URL in a manifest.
"""
import io
import re
import urllib.request
from collections import OrderedDict

class RangeFile(io.RawIOBase):
    def __init__(self,url,size,*,block_size=1024*1024,budget=950_000_000,cache_blocks=64):
        super().__init__()
        if size<=0 or block_size<=0 or budget<block_size or cache_blocks<1:
            raise ValueError("Invalid archive or transfer limits")
        self.url=url
        self.resolved_url=url
        self.size=int(size)
        self.block_size=block_size
        self.budget=budget
        self.cache_blocks=cache_blocks
        self.cache=OrderedDict()
        self.pos=0
        self.transferred=0
        self.etag=None

    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos

    def seek(self,offset,whence=io.SEEK_SET):
        if self.closed:raise ValueError("File is closed")
        if whence==io.SEEK_SET:p=offset
        elif whence==io.SEEK_CUR:p=self.pos+offset
        elif whence==io.SEEK_END:p=self.size+offset
        else:raise ValueError("Invalid whence")
        if p<0:raise ValueError("Negative seek")
        self.pos=p
        return p

    def block(self,index):
        if index in self.cache:
            self.cache.move_to_end(index)
            return self.cache[index]
        first=index*self.block_size
        last=min(first+self.block_size,self.size)-1
        length=last-first+1
        if length<=0: return b""
        if self.transferred+length>self.budget:
            raise RuntimeError("HTTP byte-range transfer budget exhausted")
        headers={"User-Agent":"AERIS official dataset reader/0.6","Range":f"bytes={first}-{last}","Accept-Encoding":"identity"}
        request=urllib.request.Request(self.resolved_url,headers=headers)
        with urllib.request.urlopen(request,timeout=90) as response:
            if response.status!=206:raise RuntimeError("Dataset server did not honor HTTP Range; full archive download refused")
            content_range=response.headers.get("Content-Range","")
            match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",content_range)
            if not match or tuple(map(int,match.groups()))!=(first,last,self.size):
                raise RuntimeError("Unexpected HTTP Content-Range")
            etag=response.headers.get("ETag")
            if self.etag is not None and etag!=self.etag:raise RuntimeError("Dataset object changed during range read")
            if self.etag is None:self.etag=etag
            payload=response.read(length+1)
            if len(payload)!=length:raise IOError("Short or oversized byte range")
            self.resolved_url=response.geturl()
        self.transferred+=length
        self.cache[index]=payload
        while len(self.cache)>self.cache_blocks:self.cache.popitem(last=False)
        return payload

    def read(self,size=-1):
        if self.closed:raise ValueError("File is closed")
        remaining=max(0,self.size-self.pos)
        count=remaining if size is None or size<0 else min(remaining,size)
        if count>self.budget:raise RuntimeError("Single read exceeds archive transfer budget")
        data=bytearray()
        while count:
            index,offset=divmod(self.pos,self.block_size)
            block=self.block(index)
            n=min(count,len(block)-offset)
            if n<=0:raise IOError("Unexpected end of archive")
            data.extend(block[offset:offset+n])
            self.pos+=n
            count-=n
        return bytes(data)

    def close(self):
        self.cache.clear()
        super().close()
