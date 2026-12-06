"""src.ingest with a fake STAC catalog: no network."""
import datetime as dt

import pytest

from src import config as C
from src import ingest, stac

PINNED = (
    "id,date,platform,cloud_cover\n"
    "LC08_L2SP_154031_20260712_02_T1,2026-07-12,landsat-8,2.3\n"
    "LC09_L2SP_154031_20260720_02_T1,2026-07-20,landsat-9,2.31\n"
    "LC08_L2SP_154031_20250701_02_T1,2025-07-01,landsat-8,1.0\n"  # out of date order on purpose
)


class Item:
    def __init__(self, id, date, cloud=1.0, row="031", thermal=True):
        self.id = id
        self.datetime = dt.datetime.fromisoformat(date + "T06:10:00+00:00")
        self.properties = {"landsat:wrs_path": "154", "landsat:wrs_row": row,
                           "platform": "landsat-9" if id.startswith("LC09") else "landsat-8",
                           "eo:cloud_cover": cloud}
        self.assets = {"lwir11": object()} if thermal else {}


class Catalog:
    """Answers search() like the STAC API: date range and cloud filter on the server side."""

    def __init__(self, items):
        self.all = items
        self.calls = 0

    def search(self, collections, bbox, datetime, query, max_items):
        self.calls += 1
        start, end = datetime.split("/")
        lt = query["eo:cloud_cover"]["lt"]
        hits = [i for i in self.all
                if start <= i.datetime.strftime("%Y-%m-%d") <= end and i.properties["eo:cloud_cover"] < lt]
        return type("Res", (), {"items": lambda self: iter(hits)})()


def scene(date, sat="LC08", **kw):
    return Item(f"{sat}_L2SP_154031_{date.replace('-', '')}_02_T1", date, **kw)


@pytest.fixture
def pin(tmp_path, monkeypatch):
    p = tmp_path / "scenes_pinned.csv"
    p.write_text(PINNED, encoding="utf-8", newline="")
    monkeypatch.setattr(C, "SCENES_PINNED", p)
    monkeypatch.setattr(C, "DATA_DIR", tmp_path / "data")
    return p


@pytest.fixture
def catalog():
    return Catalog([
        scene("2026-07-12"),                      # already pinned
        scene("2026-07-20", "LC09"),              # already pinned (held-out day)
        scene("2026-06-10"),                      # new, late arrival in a pinned summer
        scene("2027-07-05", "LC09", cloud=3.5),   # new summer
        scene("2027-07-05", "LC09", cloud=3.5),   # same id returned twice
        scene("2027-07-13", cloud=45.0),          # too cloudy
        scene("2027-07-21", row="032"),           # wrong WRS-2 row
        scene("2027-07-29", thermal=False),       # no thermal band
        scene("2027-09-14"),                      # outside summer
    ])


def test_new_scenes_appended_existing_rows_unchanged(pin, catalog):
    new = ingest.ingest(catalog, [2026, 2027])
    assert [i.id for i in new] == ["LC08_L2SP_154031_20260610_02_T1", "LC09_L2SP_154031_20270705_02_T1"]
    text = pin.read_text(encoding="utf-8")
    assert text.startswith(PINNED)  # old rows byte for byte, same order
    assert text[len(PINNED):] == ("LC08_L2SP_154031_20260610_02_T1,2026-06-10,landsat-8,1.0\n"
                                  "LC09_L2SP_154031_20270705_02_T1,2027-07-05,landsat-9,3.5\n")
    assert [r["id"] for r in stac.read_pinned()][:3] == [line.split(",")[0] for line in PINNED.splitlines()[1:]]


def test_duplicate_ids_ignored_and_second_run_adds_nothing(pin, catalog):
    ingest.ingest(catalog, [2026, 2027])
    ids = [r["id"] for r in stac.read_pinned()]
    assert len(ids) == len(set(ids)) == 5
    before = pin.read_bytes()
    assert ingest.ingest(catalog, [2026, 2027]) == []
    assert pin.read_bytes() == before


def test_dry_run_writes_nothing(pin, catalog, tmp_path):
    cache = tmp_path / "data" / "raw" / "landsat" / "2026.npz"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"x")
    new = ingest.ingest(catalog, [2026, 2027], dry_run=True)
    assert len(new) == 2
    assert pin.read_text(encoding="utf-8") == PINNED
    assert cache.exists()


def test_stale_year_cache_deleted(pin, catalog, tmp_path):
    raw = tmp_path / "data" / "raw" / "landsat"
    raw.mkdir(parents=True)
    for y in (2025, 2026):
        (raw / f"{y}.npz").write_bytes(b"x")
    ingest.ingest(catalog, [2026, 2027])
    assert not (raw / "2026.npz").exists()  # gained a scene: fetched again
    assert (raw / "2025.npz").exists()      # untouched


def test_crlf_file_keeps_crlf(pin, catalog):
    pin.write_bytes(PINNED.replace("\n", "\r\n").encode())
    ingest.ingest(catalog, [2027])
    data = pin.read_bytes()
    assert data.startswith(PINNED.replace("\n", "\r\n").encode())
    assert data.count(b"\r\n") == data.count(b"\n") == 5


def test_default_years_start_at_latest_pinned_summer():
    rows = [{"date": "2025-07-01"}, {"date": "2026-07-20"}]
    assert ingest.default_years(rows, dt.date(2027, 9, 15)) == [2026, 2027]
    assert ingest.default_years([], dt.date(2015, 1, 1)) == [C.FIRST_YEAR, 2015]


def test_main_prints_machine_line_and_github_output(pin, catalog, tmp_path, monkeypatch, capsys):
    gh = tmp_path / "gh_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh))
    monkeypatch.setattr(stac, "client", lambda: catalog)
    assert ingest.main(["--year", "2027", "--dry-run"]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "NEW_SCENES=1"
    assert gh.read_text().splitlines() == ["new_scenes=1", "new_years=2027"]
    assert pin.read_text(encoding="utf-8") == PINNED
