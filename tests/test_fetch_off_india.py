"""Tests for the Open Food Facts downloader (no network)."""

import csv

from src import fetch_off_india as off


def _product(code, panels=("front", "ingredients")):
    return {"code": code, "product_name": "Snack", **{f"image_{p}_url": f"https://x/{code}_{p}.400.jpg" for p in panels}}


class _Response:
    content = b"jpg"

    def __init__(self, data=None):
        self.data = data

    def json(self):
        return self.data


def test_excludes_test_barcodes_and_writes_blank_sheets(monkeypatch, tmp_path):
    used = sorted(off.test_barcodes())[0]
    pages = [[_product(used), _product("1111111111111"), _product("2222222222222", ("front",))], []]
    monkeypatch.setattr(off, "_get", lambda url, **kw: _Response({"products": pages.pop(0)}) if "params" in kw else _Response())
    monkeypatch.setattr(off.time, "sleep", lambda s: None)

    off.fetch(5, tmp_path)

    rows = [r for name in ("tuning", "holdout") for r in csv.DictReader((tmp_path / f"{name}.csv").open(encoding="utf-8"))]
    assert [r["image_path"].split("|")[0] for r in rows] == ["images/1111111111111_front.jpg"]
    assert all(rows[0][check] == "" for check in off.CHECKS)


def test_retries_when_server_is_busy(monkeypatch):
    class Reply:
        def __init__(self, status):
            self.status_code = status

        def raise_for_status(self):
            assert self.status_code == 200

    replies = [Reply(503), Reply(200)]
    monkeypatch.setattr(off.requests, "get", lambda *a, **kw: replies.pop(0))
    monkeypatch.setattr(off.time, "sleep", lambda s: None)

    assert off._get("https://x").status_code == 200
