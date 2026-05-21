#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


GSI_ENDPOINT = "https://msearch.gsi.go.jp/address-search/AddressSearch"
USER_AGENT = "sagamihara-cashless-map/1.0"


def geocode(address: str) -> dict[str, object]:
    query = urlencode({"q": address})
    request = Request(
        f"{GSI_ENDPOINT}?{query}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urlopen(request, timeout=30) as response:
        data = json.loads(response.read().decode("utf-8"))

    if not data:
        return {"address": address, "lat": None, "lng": None, "matched_title": "", "status": "not_found"}

    feature = data[0]
    lng, lat = feature["geometry"]["coordinates"]
    return {
        "address": address,
        "lat": lat,
        "lng": lng,
        "matched_title": feature.get("properties", {}).get("title", ""),
        "status": "ok",
    }


def load_stores(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def main() -> int:
    root = Path(__file__).resolve().parent
    stores = load_stores(root / "data" / "stores_all.csv")
    addresses = sorted({store["address"] for store in stores})

    rows = []
    for index, address in enumerate(addresses, start=1):
        print(f"[{index:03}/{len(addresses)}] {address}")
        rows.append(geocode(address))
        time.sleep(0.15)

    output = root / "data" / "address_geocodes.json"
    with output.open("w", encoding="utf-8") as file:
        json.dump(rows, file, ensure_ascii=False, indent=2)
        file.write("\n")

    failures = [row for row in rows if row["status"] != "ok"]
    print(f"geocoded={len(rows) - len(failures)} failed={len(failures)} output={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
