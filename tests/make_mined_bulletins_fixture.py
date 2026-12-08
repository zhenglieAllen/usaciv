"""Regenerate tests/fixtures/mined_bulletins.json — what the miner reads out of the 2025 bulletins.

    python3.12 tests/make_mined_bulletins_fixture.py

Only rerun this on purpose (a deliberate change to the rules, or a new year of
bulletins); test_bulletin_metrics compares the live code against the committed
file. The file pins the *numbers* the rules read — it says nothing about
whether they are right: that is what `pipeline/config/provinces.json` (the
figures a person wrote down and checked) is for.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline.core.paths import RAW  # noqa: E402
from pipeline.sources.province_bulletins import (  # noqa: E402
    _read_document,
    _read_tables,
    mine_bulletin,
    plan,
    resolve,
)

FIXTURE = Path(__file__).parent / "fixtures" / "mined_bulletins.json"
RAW_DIR = RAW / "province_bulletins"

DESCRIPTION = (
    "What pipeline/sources/province_bulletins.py reads out of the 2025 provincial "
    "bulletins: {code: {metric: [value, unit]}}. A pin, not an endorsement — the "
    "figures a person checked are in pipeline/config/provinces.json."
)


def mined() -> dict:
    out: dict[str, dict[str, list]] = {}
    for entry in plan():
        if entry["scope"] != "province":
            continue
        path = RAW_DIR / entry["path"]
        if not path.exists():
            continue
        text, _faithful = _read_document(path, entry["url"])
        if not text.strip():
            # 广东 2025 年的公报是扫描件 PDF，没有文字层：一个数也读不出来。
            continue
        grids = _read_tables(path, entry["url"])
        found = mine_bulletin(text, grids, entry.get("year"), entry.get("code"))
        row = {}
        for metric, candidates in found.items():
            picked = resolve(candidates)
            if picked is None:
                continue
            row[metric] = [picked["value"], picked["unit"]]
        if row:
            out[entry["code"]] = dict(sorted(row.items()))
    return out


if __name__ == "__main__":
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    provinces = mined()
    data = {"description": DESCRIPTION, "year": 2025, "provinces": provinces}
    FIXTURE.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    n = sum(len(v) for v in provinces.values())
    print(f"wrote {FIXTURE} ({len(provinces)} provinces, {n} figures)")
