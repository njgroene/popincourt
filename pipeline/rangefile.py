"""A minimal read-only file object over HTTP range requests.

Used to query the Panoramax GeoParquet export remotely with pyarrow while keeping every request
on the pipeline ledger and under the 2 requests/second limit (DuckDB httpfs gives no such control).
"""
from __future__ import annotations

import io

from .common import http_get


class HttpRangeFile(io.RawIOBase):
    def __init__(self, url: str, tag: str, block: int = 4 << 20):
        self.url, self.tag, self.block = url, tag, block
        r = http_get(url, method="HEAD", tag=tag)
        r.raise_for_status()
        self.size = int(r.headers["Content-Length"])
        self.etag = r.headers.get("ETag")
        self.last_modified = r.headers.get("Last-Modified")
        self.pos = 0
        self._cache: list[tuple[int, bytes]] = []  # (start, data)
        self.fetched = 0

    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos

    def seek(self, off, whence=0):
        self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off
        return self.pos

    def _fetch(self, start: int, end: int) -> bytes:
        r = http_get(self.url, headers={"Range": f"bytes={start}-{end - 1}"}, tag=self.tag, timeout=300)
        if r.status_code != 206:
            raise RuntimeError(f"range request failed: {r.status_code}")
        self.fetched += len(r.content)
        return r.content

    def read(self, n=-1):
        if n < 0:
            n = self.size - self.pos
        start, end = self.pos, min(self.pos + n, self.size)
        if end <= start:
            return b""
        for s, d in self._cache:
            if s <= start and end <= s + len(d):
                self.pos = end
                return d[start - s:end - s]
        # small reads are widened to a block so footer/page-header probing is one request
        fend = min(max(end, start + self.block), self.size) if n < self.block else end
        data = self._fetch(start, fend)
        self._cache.append((start, data))
        if len(self._cache) > 8:
            self._cache.pop(0)
        self.pos = end
        return data[:end - start]

    def readinto(self, b):
        d = self.read(len(b))
        b[:len(d)] = d
        return len(d)
