"""manifest.json — 这一版数据里，哪些「可选图层文件」真的存在。

前端只请求 manifest 里列出的文件：没有的文件一个都不会去要，
所以控制台里不会出现 404，也不会出现一个点了没反应的图层开关。

可选文件（poi / infrastructure / military / wonders / trade / counties / resources）
都是按需才有的：中国的地图目前没有军事基地、世界奇迹、美国县级统计这些图层，
manifest 就不会列它们——列出来等于告诉前端去请求一个不存在的文件。
"""

from __future__ import annotations

import os

from ..core.paths import WEB_DATA
from ..core.store import write_web

# 前端可能按需请求的可选文件
OPTIONAL = ["poi", "infrastructure", "military", "wonders", "trade", "counties", "resources", "discoveries", "stories"]

REQUIRES = []
PRODUCES = ["manifest.json"]
RUN_LAST = True  # after every other builder, so it sees all the files they wrote


def build() -> None:
    present = [name for name in OPTIONAL if os.path.exists(os.path.join(str(WEB_DATA), f"{name}.json"))]
    write_web("manifest.json", {"optional": present})
    print(f"    optional layer files present: {', '.join(present) if present else '（无）'}")


if __name__ == "__main__":
    build()
