"""A real export (data/committee) is never as clean as the demo set: bidrig.normalize must read it to the same scores,
and a missing table must leave its checks "not computed", never crash and never fire."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import normalize, rules, synthetic

N_LOTS = 400


def _subset(dst, n=N_LOTS):
    """The first n lots of data/synthetic with everything that refers to them."""
    dst.mkdir(parents=True, exist_ok=True)
    t = {name: pd.read_csv(synthetic.DATA / f"{name}.csv", dtype=str, keep_default_na=False) for name in synthetic.TABLES}
    lots = set(t["tenders"].tender_id.iloc[:n])
    for name in ("tenders", "bids", "commission_members", "bid_documents", "requirements", "contracts"):
        t[name] = t[name][t[name].tender_id.isin(lots)]
    contracts = set(t["contracts"].contract_id)
    for name in ("amendments", "subcontracts"):
        t[name] = t[name][t[name].contract_id.isin(contracts)]
    for name, df in t.items():
        df.to_csv(dst / f"{name}.csv", index=False)
    return t


def _fired(folder):
    _, _, _, lots, risky, decisions = synthetic.inputs(folder)
    res = rules.score_lots(lots, risky=risky, decisions=decisions)
    return {r["lot_id"]: {f["id"] for p in (rules.DURING, rules.AFTER) for f in r[p]["fired"]} for r in res}, res


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    d = tmp_path_factory.mktemp("clean")
    _subset(d)
    return _fired(d)[0]


def test_messy_formats_give_the_same_scores(tmp_path, clean):
    t = _subset(tmp_path)
    T = t["tenders"].copy()
    for c in ("published_date", "bid_deadline", "award_date"):
        T[c] = pd.to_datetime(T[c]).dt.strftime("%d.%m.%Y")                       # 03.12.2026
    T["starting_price_uzs"] = T.starting_price_uzs.map(lambda v: f"{int(v):,}".replace(",", " "))   # 93 344 000
    T["method"] = T.method.map({"tender": "Тендер", "selection": "Отбор наилучших предложений"})
    T.rename(columns={"tender_id": "Tender_ID"}).to_excel(tmp_path / "tenders.xlsx", index=False)
    (tmp_path / "tenders.csv").unlink()
    B = t["bids"].copy()
    B["company_stir"] = B.company_stir + ".0"                                        # Excel ID
    for c in ("is_winner", "is_reserve", "is_disqualified"):
        B[c] = B[c].map({"true": "Да", "false": "нет"})
    B["submitted_at"] = B.submitted_at.str[:19].str.replace("T", " ")               # no time zone
    B.to_csv(tmp_path / "bids.csv", index=False, sep=";", encoding="utf-8-sig")
    C = t["companies"].copy()
    C["phone_hash"] = C.phone_hash.map(lambda h: "+998 " + str(int(h[:8], 16) % 10**9).zfill(9))   # raw phones
    C.to_csv(tmp_path / "companies.csv", index=False, sep=";", encoding="cp1251", errors="replace")
    got, _ = _fired(tmp_path)
    assert got == clean
    tables, report = normalize.load(tmp_path)
    assert tables["companies"].phone_hash.str.fullmatch(r"[0-9a-f]{16}").all()      # raw phones never kept
    assert report["tables"]["tenders"]["file"] == "tenders.xlsx"


def test_only_tenders_and_bids(tmp_path):
    _subset(tmp_path)
    for p in tmp_path.glob("*.csv"):
        if p.stem not in ("tenders", "bids"):
            p.unlink()
    _, res = _fired(tmp_path)
    need_tables = {"C1", "C6",   # C2 still runs on the IP addresses in bids
                    "B4", "A4", "D1", "D2", "D4", "D7", "B3", "B5", "C4", "C8"}
    for r in res:
        for p in (rules.DURING, rules.AFTER):
            assert not need_tables & set(r[p]["computed"]), r["lot_id"]
    assert all("A1" in r[rules.DURING]["computed"] for r in res)


def test_blank_and_broken_rows(tmp_path, clean):
    t = _subset(tmp_path)
    T = t["tenders"].copy()
    T.loc[T.index[:5], ["winner_stir", "winning_price_uzs", "award_date"]] = ""     # failed / running lots
    T.loc[T.index[5:8], "published_date"] = "не указано"
    T = pd.concat([T, T.iloc[[10]]])                                                  # duplicate row
    T.to_csv(tmp_path / "tenders.csv", index=False)
    C = t["companies"]
    C[C.company_stir != T.winner_stir.iloc[20]].to_csv(tmp_path / "companies.csv", index=False)   # winner unknown
    t["financials"].assign(revenue_uzs="").to_csv(tmp_path / "financials.csv", index=False)
    got, res = _fired(tmp_path)
    assert len(got) == N_LOTS
    _, report = normalize.load(tmp_path)
    assert report["tables"]["tenders"]["dropped_duplicates"] == 1
    assert report["tables"]["tenders"]["unparsed"]["published_date"]["n"] == 3
    first = T.tender_id.iloc[0]
    assert "D5" not in got[first] and "D4" not in got[first]


def test_committee_build_and_api(tmp_path, monkeypatch):
    src = tmp_path / "export"
    _subset(src)
    out = tmp_path / "art"
    m = synthetic.build(out, src, dataset="committee")["uzbekistan"]
    assert m["dataset"] == "committee" and "выдуман" not in m["source"] and "выдуман" not in m["note"]
    assert (out / "tables" / "contacts.csv").exists() and (out / "ingest_report.json").exists()
    monkeypatch.setenv("BIDRIG_SOURCE", "committee")
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(out))
    monkeypatch.delenv("BIDRIG_DATA", raising=False)
    from app import data
    data._CACHE.clear()
    from app.api import app
    c = TestClient(app)
    h = c.get("/health").json()
    assert h["source"] == "committee" and h["n_tenders"] == N_LOTS
    lot = data.load_checks(out / "checks.json")   # compact format (bidrig.uzbrias.compact_checks)
    tid, checks = next((k, v) for k, v in lot.items() if any(x["status"] == "fired" and x["id"] == "C2" for x in v))
    d = c.get(f"/tenders/{tid}/checks/C2").json()
    assert d["full"] and d["source"]["ru"] == "Данные Комитета"
    data._CACHE.clear()
