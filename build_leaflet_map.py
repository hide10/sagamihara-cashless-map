#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


PAYMENTS = ("auPAY", "d払い", "PayPay", "楽天ペイ")


def load_stores(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def load_geocodes(path: Path) -> dict[str, dict[str, object]]:
    with path.open(encoding="utf-8") as file:
        rows = json.load(file)
    return {row["address"]: row for row in rows if row.get("status") == "ok"}


def compact_store(store: dict[str, str], index: int) -> dict[str, object]:
    return {
        "id": index,
        "area": store["area"],
        "category": store["category"],
        "name": store["name"],
        "address": store["address"],
        "payments": [payment for payment in PAYMENTS if payment in store["payments"]],
        "percent": store["percent"],
        "search": " ".join(
            [
                store["name"],
                store["address"],
                store["area"],
                store["category"],
                store["payments"],
                store["percent"],
            ]
        ).lower(),
    }


def build_payload(root: Path) -> dict[str, object]:
    stores = load_stores(root / "data" / "stores_all.csv")
    geocodes = load_geocodes(root / "data" / "address_geocodes.json")

    compact_stores = [compact_store(store, index) for index, store in enumerate(stores)]
    by_address: dict[str, list[dict[str, object]]] = defaultdict(list)
    for store in compact_stores:
        by_address[str(store["address"])].append(store)

    locations = []
    for address, location_stores in sorted(by_address.items()):
        geocode = geocodes.get(address)
        if not geocode:
            continue
        category_counts = Counter(str(store["category"]) for store in location_stores)
        percent_counts = Counter(str(store["percent"]) for store in location_stores)
        locations.append(
            {
                "address": address,
                "area": location_stores[0]["area"],
                "lat": geocode["lat"],
                "lng": geocode["lng"],
                "matchedTitle": geocode["matched_title"],
                "storeIds": [store["id"] for store in location_stores],
                "count": len(location_stores),
                "topCategory": category_counts.most_common(1)[0][0],
                "percentSummary": " / ".join(
                    f"{percent}: {count}" for percent, count in sorted(percent_counts.items())
                ),
            }
        )

    return {
        "stores": compact_stores,
        "locations": locations,
        "filters": {
            "areas": sorted({store["area"] for store in compact_stores}),
            "categories": sorted({store["category"] for store in compact_stores}),
            "payments": list(PAYMENTS),
            "percents": sorted({store["percent"] for store in compact_stores}),
        },
    }


def main() -> int:
    root = Path(__file__).resolve().parent
    payload = build_payload(root)
    data_dir = root / "site"
    data_dir.mkdir(parents=True, exist_ok=True)
    with (data_dir / "stores-map-data.js").open("w", encoding="utf-8") as file:
        file.write("window.STORES_MAP_DATA = ")
        json.dump(payload, file, ensure_ascii=False, separators=(",", ":"))
        file.write(";\n")

    print(
        f"stores={len(payload['stores'])} locations={len(payload['locations'])} "
        f"output={data_dir / 'stores-map-data.js'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
