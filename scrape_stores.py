#!/usr/bin/env python3
from __future__ import annotations

import csv
import html
import json
import re
import sys
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener
from http.cookiejar import CookieJar


BASE_URL = "https://sagamihara-cashless.jp"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36"
)
AREAS = ("中央区", "南区", "緑区")
PAYMENTS = ("k1", "k2", "k3", "k4")
EXPECTED_COUNTS = {"中央区": 2430, "南区": 2296, "緑区": 1496}
KNOWN_PAYMENT_NAMES = {"auPAY", "d払い", "PayPay", "楽天ペイ"}


@dataclass(frozen=True)
class Store:
    area: str
    category: str
    name: str
    address: str
    payments: str
    percent: str


class StoreListParser(HTMLParser):
    def __init__(self, area: str) -> None:
        super().__init__(convert_charrefs=True)
        self.area = area
        self.stores: list[Store] = []
        self._in_shop_list = False
        self._shop_list_depth = 0
        self._current: dict[str, object] | None = None
        self._current_p: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())

        if tag == "ul" and "shop_list_wrap" in classes:
            self._in_shop_list = True
            self._shop_list_depth = 1
            return

        if self._in_shop_list:
            if tag in {"ul", "li", "div", "p", "a", "span"}:
                self._shop_list_depth += 1
            if tag == "li" and self._current is None:
                self._current = {
                    "name_text": [],
                    "address_text": [],
                    "percent_text": [],
                    "payments": [],
                }
            if tag == "p" and self._current is not None:
                if "shop_name" in classes:
                    self._current_p = "name_text"
                elif "shop_info" in classes:
                    self._current_p = "address_text"
                elif any(c.startswith("percent") for c in classes):
                    self._current_p = "percent_text"
            if tag == "img" and self._current is not None:
                alt = (attr.get("alt") or "").strip()
                if alt in KNOWN_PAYMENT_NAMES:
                    payments = self._current["payments"]
                    assert isinstance(payments, list)
                    if alt not in payments:
                        payments.append(alt)

    def handle_endtag(self, tag: str) -> None:
        if not self._in_shop_list:
            return

        if tag == "p":
            self._current_p = None
        elif tag == "li" and self._current is not None:
            self._finish_store()
            self._current = None

        if tag in {"ul", "li", "div", "p", "a", "span"}:
            self._shop_list_depth -= 1
            if self._shop_list_depth <= 0:
                self._in_shop_list = False

    def handle_data(self, data: str) -> None:
        if self._current is None or self._current_p is None:
            return
        bucket = self._current[self._current_p]
        assert isinstance(bucket, list)
        bucket.append(data)

    def _finish_store(self) -> None:
        assert self._current is not None
        raw_name = normalize_text("".join(self._current["name_text"]))  # type: ignore[arg-type]
        category = ""
        name = raw_name
        match = re.match(r"^［([^］]+)］(.+)$", raw_name)
        if match:
            category = match.group(1).strip()
            name = match.group(2).strip()

        address = normalize_text("".join(self._current["address_text"]))  # type: ignore[arg-type]
        percent = normalize_text("".join(self._current["percent_text"]))  # type: ignore[arg-type]
        payments = self._current["payments"]
        assert isinstance(payments, list)

        self.stores.append(
            Store(
                area=self.area,
                category=category,
                name=name,
                address=address,
                payments=", ".join(str(payment) for payment in payments),
                percent=percent,
            )
        )


def normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def fetch(opener, url: str, data: list[tuple[str, str]] | None = None) -> str:
    encoded_data = None
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    if data is not None:
        encoded_data = urlencode(data).encode("utf-8")
        headers.update(
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": BASE_URL,
                "Referer": f"{BASE_URL}/stores.html",
            }
        )
    request = Request(url, data=encoded_data, headers=headers)
    with opener.open(request, timeout=60) as response:
        return response.read().decode("utf-8", errors="replace")


def parse_count(page_html: str) -> int:
    match = re.search(r"検索結果：\s*<span>([\d,]+)</span>", page_html)
    if not match:
        raise ValueError("検索結果件数がHTMLから見つかりませんでした")
    return int(match.group(1).replace(",", ""))


def search_params(area: str) -> list[tuple[str, str]]:
    params = [
        ("area", area),
        ("gyoshu", ""),
        ("freeword", ""),
        ("freewordTemp", ""),
    ]
    params.extend(("kessai[]", payment) for payment in PAYMENTS)
    params.append(("kensaku", "検　索"))
    return params


def scrape_area(opener, area: str) -> list[Store]:
    page_html = fetch(opener, f"{BASE_URL}/search/search", search_params(area))
    count = parse_count(page_html)
    if count != EXPECTED_COUNTS[area]:
        raise ValueError(f"{area}: expected {EXPECTED_COUNTS[area]} stores, got {count}")
    if "該当店舗が多すぎます" in page_html:
        raise ValueError(f"{area}: result set is over the site display limit")

    parser = StoreListParser(area)
    parser.feed(page_html)
    if len(parser.stores) != count:
        raise ValueError(f"{area}: parsed {len(parser.stores)} stores, but result count is {count}")
    return parser.stores


def write_csv(path: Path, rows: Iterable[dict[str, str]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_outputs(stores: list[Store], root: Path) -> None:
    data_dir = root / "data"
    mymaps_dir = root / "mymaps"
    data_dir.mkdir(parents=True, exist_ok=True)
    mymaps_dir.mkdir(parents=True, exist_ok=True)

    all_rows = [asdict(store) for store in stores]
    write_csv(
        data_dir / "stores_all.csv",
        all_rows,
        ["area", "category", "name", "address", "payments", "percent"],
    )
    with (data_dir / "stores_all.json").open("w", encoding="utf-8") as file:
        json.dump(all_rows, file, ensure_ascii=False, indent=2)
        file.write("\n")

    layer_specs = [
        ("layer_01_chuo_1.csv", "中央区", 0, 2000),
        ("layer_02_chuo_2.csv", "中央区", 2000, None),
        ("layer_03_minami_1.csv", "南区", 0, 2000),
        ("layer_04_minami_2.csv", "南区", 2000, None),
        ("layer_05_midori.csv", "緑区", 0, None),
    ]
    by_area = {area: [store for store in stores if store.area == area] for area in AREAS}
    for filename, area, start, end in layer_specs:
        layer_stores = by_area[area][start:end]
        rows = [
            {
                "Name": store.name,
                "Address": store.address,
                "Description": (
                    f"区: {store.area} / 業種: {store.category} / "
                    f"決済: {store.payments} / 還元率: {store.percent}"
                ),
            }
            for store in layer_stores
        ]
        write_csv(mymaps_dir / filename, rows, ["Name", "Address", "Description"])


def validate(stores: list[Store]) -> dict[str, object]:
    empty_required = [
        index
        for index, store in enumerate(stores, start=1)
        if not store.name or not store.address
    ]
    if empty_required:
        raise ValueError(f"Name or address is empty at rows: {empty_required[:20]}")

    duplicate_counts: dict[tuple[str, str, str, str, str, str], int] = {}
    for store in stores:
        key = (
            store.area,
            store.category,
            store.name,
            store.address,
            store.payments,
            store.percent,
        )
        duplicate_counts[key] = duplicate_counts.get(key, 0) + 1
    duplicates = {key: count for key, count in duplicate_counts.items() if count > 1}

    area_counts = {area: sum(1 for store in stores if store.area == area) for area in AREAS}
    return {
        "total": len(stores),
        "area_counts": area_counts,
        "duplicate_groups": len(duplicates),
        "duplicate_rows": sum(count - 1 for count in duplicates.values()),
    }


def main() -> int:
    root = Path(__file__).resolve().parent
    opener = build_opener(HTTPCookieProcessor(CookieJar()))

    print("Fetching stores.html for session cookies...", file=sys.stderr)
    fetch(opener, f"{BASE_URL}/stores.html")

    stores: list[Store] = []
    for area in AREAS:
        print(f"Fetching {area}...", file=sys.stderr)
        area_stores = scrape_area(opener, area)
        stores.extend(area_stores)
        print(f"  {area}: {len(area_stores):,}", file=sys.stderr)

    report = validate(stores)
    write_outputs(stores, root)

    report_path = root / "data" / "validation_report.json"
    with report_path.open("w", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
