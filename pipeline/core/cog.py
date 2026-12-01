"""Reading a cloud-optimised GeoTIFF over HTTP, one range request at a time.

ESA publishes the WorldCover land-cover map as 3°×3° tiles of 36,000×36,000
pixels — 67 MB a piece, 15 GB for China.  The tiles are *cloud-optimised*:
they carry a pyramid of reduced-resolution overviews, and a client may ask
for a byte range instead of the whole file.  Reading the 1/32 overview of a
tile costs about 300 kB of transfer and gives 300 m pixels — still an order
of magnitude finer than the 5.5 km grid this map draws on.

So the reader is a plain `read(offset, length)` callable (see
`pipeline/core/tiff.py`), and this module provides one that fetches byte
ranges over HTTP, with the retries a flaky network needs.

A range request to a remote blob store costs about a second whatever its
size, so the number of requests matters more than the number of bytes.  A
`prefetch()` reads one block (the file directories, say) and keeps it, so the
dozens of small reads that follow it are answered from memory.
"""

from __future__ import annotations

import time
import urllib.error
import urllib.request

#: ESA's public bucket of WorldCover tiles.  The files are the cloud-optimised
#: ones: they carry the pyramid of overviews this reader needs.
ESA_BLOB = "https://esa-worldcover.s3.eu-central-1.amazonaws.com"


class RangeError(RuntimeError):
    """A byte range could not be fetched."""


class HttpRangeFile:
    """A file on a server, read one byte range at a time."""

    def __init__(self, url: str, *, timeout: int = 120, retries: int = 3, size: int | None = None):
        self.url = url
        self.timeout = timeout
        self.retries = retries
        self.bytes_read = 0
        self.requests = 0
        self._size = size
        self._chunks: list[tuple[int, bytes]] = []  # (offset, bytes) blocks kept in memory

    @property
    def size(self) -> int:
        """The size of the file in bytes (asked for once)."""
        if self._size is None:
            req = urllib.request.Request(self.url, method="HEAD")
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                self._size = int(res.headers["Content-Length"])
        return self._size

    def read(self, offset: int, length: int) -> bytes:
        """The bytes [offset, offset+length) of the file."""
        if length <= 0:
            return b""
        for start, data in self._chunks:
            if offset >= start and offset + length <= start + len(data):
                at = offset - start
                return data[at : at + length]
        return self._fetch(offset, length)

    def prefetch(self, offset: int, length: int) -> bytes:
        """Read a block once and keep it, so the reads that follow are free.

        A cloud-optimised GeoTIFF keeps its directories in the first few
        kilobytes; one request for them replaces dozens of tiny ones.
        """
        data = self._fetch(offset, length)
        self._chunks.append((offset, data))
        return data

    def _fetch(self, offset: int, length: int) -> bytes:
        last: Exception | None = None
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(self.url, headers={"Range": f"bytes={offset}-{offset + length - 1}"})
                with urllib.request.urlopen(req, timeout=self.timeout) as res:
                    data = res.read()
                self.requests += 1
                self.bytes_read += len(data)
                if len(data) != length:
                    raise RangeError(f"请求 {length} 字节，得到 {len(data)} 字节")
                return data
            except urllib.error.HTTPError:
                raise  # a 4xx will not become a 2xx by trying again
            except (urllib.error.URLError, RangeError, OSError) as exc:  # network hiccups
                last = exc
                time.sleep(1.5 * (attempt + 1))
        raise RangeError(f"读取 {self.url} 的 [{offset}, {offset + length}) 失败：{last}")


def worldcover_tile_url(name: str) -> str:
    """The ESA file of one WorldCover 2021 v200 tile (e.g. "N36E099")."""
    return f"{ESA_BLOB}/v200/2021/map/ESA_WorldCover_10m_2021_v200_{name}_Map.tif"
