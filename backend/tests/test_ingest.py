"""Приём данных в базу (bidrig.ingest и POST /data/import): проверка, слияние без дублей, резервная копия."""
import io
import time
import zipfile

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import ingest
from bidrig.synthetic import DATA

SMALL = ["tenders", "bids", "companies", "contracts", "amendments"]


@pytest.fixture()
def base(tmp_path):
    """Маленькая копия базы: первые 50 лотов и всё, что к ним относится."""
    t = pd.read_csv(DATA / "tenders.csv", dtype=str, keep_default_na=False).head(50)
    b = pd.read_csv(DATA / "bids.csv", dtype=str, keep_default_na=False)
    b = b[b.tender_id.isin(t.tender_id)]
    c = pd.read_csv(DATA / "companies.csv", dtype=str, keep_default_na=False)
    k = pd.read_csv(DATA / "contracts.csv", dtype=str, keep_default_na=False)
    k = k[k.tender_id.isin(t.tender_id)]
    a = pd.read_csv(DATA / "amendments.csv", dtype=str, keep_default_na=False)
    a = a[a.contract_id.isin(k.contract_id)]
    d = tmp_path / "db"
    d.mkdir()
    for name, df in zip(SMALL, (t, b, c, k, a)):
        df.to_csv(d / f"{name}.csv", index=False)
    return d


def _csv(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8")


def _zip(**tables) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, df in tables.items():
            z.writestr(f"export/{name}.csv", _csv(df))
    return buf.getvalue()


def _read(base, name):
    return pd.read_csv(base / f"{name}.csv", dtype=str, keep_default_na=False)


def test_add_update_and_replace_bid_book(base):
    t, b = _read(base, "tenders"), _read(base, "bids")
    new_t = t.head(2).copy()
    new_t["tender_id"] = ["NEW-1", "NEW-2"]
    upd = t.iloc[[5]].copy()
    upd["title"] = "Обновлённое название"
    first_lot = t.tender_id[0]
    new_b = b[b.tender_id == first_lot].head(2).copy()   # исправленная книга заявок первого лота: 2 заявки
    new_b["bid_price_uzs"] = "1 000 000,5"                 # пробелы и запятая — допустимый формат числа
    nb = b[b.tender_id == t.tender_id[1]].copy()
    nb["tender_id"] = "NEW-1"
    rep = ingest.ingest(_zip(tenders=pd.concat([new_t, upd]), bids=pd.concat([new_b, nb]).drop(columns="ip_hash")),
                        base, rescore=False)
    assert rep.ok, rep.errors
    assert rep.tables["tenders"] == {"incoming": 3, "updated": 1, "added": 2, "replaced_rows": 0,
                                     "total": len(t) + 2, "dropped_cols": [], "filled_cols": []}
    assert rep.tables["bids"]["filled_cols"] == ["ip_hash"]
    t2, b2 = _read(base, "tenders"), _read(base, "bids")
    assert t2.tender_id.is_unique and t2.set_index("tender_id").title[upd.tender_id.iloc[0]] == "Обновлённое название"
    first = b2[b2.tender_id == first_lot]
    assert len(first) == 2 and set(first.bid_price_uzs) == {"1000000.5"}   # старая книга заменена целиком
    assert (b2.tender_id == "NEW-1").sum() == len(nb)
    assert len(pd.read_csv(next((base / ".backup").rglob("tenders.csv")))) == len(t)   # резервная копия


def test_bad_data_is_rejected_and_base_untouched(base):
    before = (base / "bids.csv").read_bytes()
    b = _read(base, "bids").head(5).copy()
    b.loc[b.index[0], "bid_price_uzs"] = "много"
    b.loc[b.index[1], "submitted_at"] = "31/12/2025"
    b.loc[b.index[2], "is_winner"] = "может быть"
    rep = ingest.ingest(_csv(b), base, name="bids.csv", rescore=False)
    assert not rep.ok and len(rep.errors) == 3, rep.errors
    assert "bid_price_uzs не число" in rep.errors[0] and "строка 2" in rep.errors[0]
    assert (base / "bids.csv").read_bytes() == before and not (base / ".backup").exists()

    rep = ingest.ingest(_csv(b.drop(columns="tender_id")), base, name="bids.csv", rescore=False)
    assert not rep.ok and "нет обязательных колонок tender_id" in rep.errors[0]
    rep = ingest.ingest(b"x,y\n1,2\n", base, name="random.csv", rescore=False)
    assert not rep.ok and "нет ни одной таблицы" in rep.errors[0]


def test_dry_run_and_links(base):
    before = (base / "bids.csv").read_bytes()
    b = _read(base, "bids").head(3).copy()
    b["tender_id"] = "NOT-A-LOT"
    rep = ingest.ingest(_csv(b), base, name="bids.csv", dry_run=True)
    assert rep.ok and rep.tables["bids"]["added"] == 3 and not rep.rescored
    assert any("ссылаются на лоты, которых нет" in w for w in rep.warnings)
    assert (base / "bids.csv").read_bytes() == before


def _wait(c):
    for _ in range(200):
        st = c.get("/data/import/status").json()
        if st["state"] != "running":
            return st
        time.sleep(0.05)
    raise AssertionError("загрузка не закончилась")


def test_api_import(base, monkeypatch):
    from app import api
    monkeypatch.setattr(api, "data_dir", lambda: base)
    c = TestClient(api.app)
    t = _read(base, "tenders").head(3)
    r = c.post("/data/import", params={"dry_run": True}, files={"file": ("upd.zip", _zip(tenders=t), "application/zip")})
    assert r.status_code == 202 and r.json()["state"] == "running"
    st = _wait(c)
    assert st["state"] == "done" and st["report"]["tables"]["tenders"]["updated"] == 3
    r = c.post("/data/import", params={"name": "bids.csv"}, content=b"tender_id\nX\n",
               headers={"content-type": "text/csv"})
    assert r.status_code == 202
    st = _wait(c)
    assert st["state"] == "rejected" and "нет обязательных колонок" in st["report"]["errors"][0]
    assert c.post("/data/import", content=b"", headers={"content-type": "text/csv"}).status_code == 422


def test_rescore_swaps_artifacts_whole(base, tmp_path, monkeypatch):
    """Пересчёт идёт во временную папку и подменяет артефакты целиком (конвейер подменён заглушкой)."""
    import bidrig.pipeline as pipeline

    def fake(data, out, seed=None):
        (out / "tender_scores.csv").write_text("tender_id\nX\n")
    monkeypatch.setattr(pipeline, "run_synthetic_pipeline", fake)
    art = tmp_path / "art"
    art.mkdir()
    (art / "old.txt").write_text("old")
    ingest.rescore_all(base, art)
    assert (art / "tender_scores.csv").exists() and not (art / "old.txt").exists()
    assert not list(tmp_path.glob(".art*"))
