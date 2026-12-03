"""Pipeline on a tiny fixture (fake firms): two 0-100 scores per lot, artifacts the API serves, empty start."""
import io
import json
from pathlib import Path

import docx
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from bidrig import uzbrias

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def art(tmp_path_factory):
    reg = tmp_path_factory.mktemp("reg")
    (reg / "risky_vendors.jsonl").write_text(json.dumps({"inn": "300000003"}) + "\n", encoding="utf-8")
    out = tmp_path_factory.mktemp("art")
    uzbrias.build(out, root=FIX / "shaffof", registers=reg)
    return out


def test_scores_on_fixture(art):
    s = pd.read_csv(art / "tender_scores.csv", dtype={"tender_id": str}).set_index("tender_id")
    t5, t6 = s.loc["T-5"], s.loc["T-6"]
    assert t5.checks_during.split(";") == ["A1:8", "C7:6", "D5:6"] and t5.score_during == 20
    assert t5.checks_after == "B3:30;B5:15" and t5.score_after == 45
    assert set(t6.checks_during.split(";")) == {"A3:4", "D4:4"}          # 2 working days, winner on tax list
    assert s.score_during.between(0, 100).all() and s.score_after.between(0, 100).all()
    from app.data import load_checks
    raw = json.loads((art / "checks.json").read_text(encoding="utf-8"))
    assert raw["format"] == "compact-1" and len(raw["meta"]) == 18
    checks = load_checks(art / "checks.json")
    assert len(checks["T-1"]) == 18 and set(checks["T-1"][0]) >= {"id", "phase", "max", "title_ru", "law", "reason"}
    assert len(checks["T-1"]) == 18 and {c["status"] for c in checks["T-1"]} <= {"fired", "clear", "na"}
    m = json.loads((art / "metrics.json").read_text(encoding="utf-8"))["uzbekistan"]
    assert m["n_catalog"] == 6 and m["checks"]["C1"]["computed"] == 0


def test_pairs(art):
    groups = json.loads((art / "cartel_groups.json").read_text(encoding="utf-8"))
    alfa_beta = next(g for g in groups if g["members"] == ["300000001", "300000002"])
    assert alfa_beta["n_shared_tenders"] == 5 and alfa_beta["score"] == 1.0


def test_empty_start(tmp_path):
    out = tmp_path / "art"
    m = uzbrias.build(out, root=tmp_path / "nothing", registers=tmp_path / "nothing")
    assert m["uzbekistan"]["n_catalog"] == 0
    assert pd.read_csv(out / "tender_scores.csv").empty


def _client(monkeypatch, art):
    monkeypatch.setenv("BIDRIG_ARTIFACTS", str(art))
    monkeypatch.setenv("BIDRIG_DATA", str(FIX / "shaffof"))
    from app import data
    data._CACHE.clear()
    from app.api import app
    return TestClient(app)


def test_api_serves_two_scores(monkeypatch, art):
    c = _client(monkeypatch, art)
    j = c.get("/tenders", params={"limit": 10}).json()
    assert j["total"] == 6 and j["items"][0]["tender_id"] == "T-5"          # ranked by score
    d = c.get("/tenders/T-5").json()
    assert d["score_during"] == 20 and d["score_after"] == 45 and len(d["checks"]) == 18
    assert c.get("/coverage").json()["n_catalog"] == 6
    r = c.post("/score", json={"bids": [
        {"tender_id": "X", "bidder_id": "1", "bid_amount": 10, "is_winner": True, "submitted_at": "2026-11-01 10:00:00"},
        {"tender_id": "X", "bidder_id": "2", "bid_amount": 11, "submitted_at": "2026-11-01 10:02:00"}]}).json()
    assert r["items"][0]["score_during"] == 14                               # A1 8 + C7 6
    from app import data
    data._CACHE.clear()


def test_explain_lot_by_template(monkeypatch, art):
    c = _client(monkeypatch, art)
    d = c.get("/tenders/T-5").json()
    e = c.get("/tenders/T-5/explain").json()
    fired = {x["id"] for x in d["checks"] if x["status"] == "fired"}
    assert e["method"] == "template" and set(e["fired"]) == fired and fired
    assert (e["score_during"], e["score_after"]) == (20, 45)
    for lang, heads in [("ru", ["Коротко", "Почему", "Что проверить", "Ограничения"]),
                        ("uz", ["Qisqacha", "Nega", "Nimani tekshirish kerak", "Cheklovlar"])]:
        x = e[lang]
        assert x["headings"] == heads and all(h in x["text"] for h in heads)
        assert {w["id"] for w in x["why"]} == fired
        assert all(w["law"] and w["points"] > 0 for w in x["why"])
        assert x["check"] and x["limits"]
    assert sum(w["points"] for w in e["ru"]["why"] if w["phase"] == "during") == 20
    assert c.get("/tenders/__nope__/explain").status_code == 404
    from app import data
    data._CACHE.clear()


def test_public_demo_hides_firms(monkeypatch, art):
    monkeypatch.setenv("UZBRIAS_PUBLIC_DEMO", "1")
    monkeypatch.setenv("UZBRIAS_PSEUDONYM_KEY", "test-key")
    c = _client(monkeypatch, art)
    payload = json.dumps([c.get("/tenders/T-5").json(), c.get("/groups").json(), c.get("/companies").json()],
                         ensure_ascii=False)
    assert "300000001" not in payload and "Firma Alfa" not in payload and "F-" in payload
    from app import data
    data._CACHE.clear()


def test_company_cards_turn_on_c1_c2_d1_d2(tmp_path):
    reg = tmp_path / "reg"
    reg.mkdir()
    cards = [
        {"inn": "300000001", "found": True, "registered": "01.03.2026", "charter_capital": "900 000 000,00",
         "oked": "47110 -", "phone": "901234567", "address": "Toshkent sh., Chilonzor 5-uy",
         "director": "KARIMOV ALISHER", "founders": [{"name": "KARIMOV ALISHER", "share": "100.00 %"}]},
        {"inn": "300000002", "found": True, "registered": "01.01.2015", "charter_capital": "1 000 000 000,00",
         "oked": "41200 -", "phone": "+998 90 123 45 67", "address": "Samarqand, Registon 1-uy",
         "director": "Karimov  Alisher", "founders": []},
    ]
    (reg / "orginfo.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in cards), encoding="utf-8")
    out = tmp_path / "art"
    uzbrias.build(out, root=FIX / "shaffof", registers=reg)
    s = pd.read_csv(out / "tender_scores.csv", dtype={"tender_id": str}).set_index("tender_id")
    t1 = dict(x.split(":") for x in s.loc["T-1"].checks_during.split(";"))
    assert t1["C1"] == "12"             # same director behind both bidders
    assert t1["C2"] == "8"              # same phone, written differently
    assert "D1" not in t1               # registered after this award: data error, not a new firm
    t5 = dict(x.split(":") for x in s.loc["T-5"].checks_during.split(";"))
    assert t5["D1"] == "8"              # 2.5 months old, charter capital >= half of the starting price
    assert t5["D2"] == "4"              # OKED 47 (retail) on a construction lot


def test_methodology_and_overview(monkeypatch, art):
    c = _client(monkeypatch, art)
    m = c.get("/methodology").json()
    assert len(m["scale"]["checks"]) == 18 and m["scale"]["ml_points"] == rules_ml_points()
    assert [lv["id"] for lv in m["scale"]["levels"]] == ["urgent", "high", "medium", "low"]
    assert m["models"] == []                         # no benchmark in the fixture -> no model card, no fake numbers
    c1 = next(x for x in m["scale"]["checks"] if x["id"] == "C1")
    assert c1["status"] == "waits_for_data" and c1["rate"] is None
    o = c.get("/overview").json()
    assert o["n_lots"] == 6 and sum(b["count"] for b in o["histogram"]) == o["n_scored"]
    assert o["n_queue"] == sum(o["levels"][k] for k in o["queue_levels"])
    d = c.get("/tenders/T-5").json()
    assert d["final"]["level"] in {"urgent", "high", "medium", "low"} and d["ml"] is None
    assert d["coverage"]["total"] == 18 and d["coverage"]["computed"] + len(d["coverage"]["missing"]) == 18
    csv = c.get("/tenders/export.csv").text
    assert csv.startswith("﻿tender_id;") and "T-5" in csv
    assert c.get("/tenders", params={"q": "T-5"}).json()["total"] == 1
    assert "# UzBrias" in c.get("/methodology/model-card.md").text
    for lang in ("ru", "uz"):
        r = c.get("/tenders/T-5/report.html", params={"lang": lang})
        assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
        assert "B3" in r.text and "<table>" in r.text
        r = c.get("/tenders/T-5/report.docx", params={"lang": lang})
        assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
        assert r.headers["content-disposition"].endswith('.docx"')
        doc = docx.Document(io.BytesIO(r.content))
        body = "\n".join(p.text for p in doc.paragraphs)
        cells = " ".join(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
        assert ("СПРАВКА" if lang == "ru" else "MA’LUMOTNOMA") in body and "B3" in cells
        assert ("(подпись)" if lang == "ru" else "(imzo)") in cells
        assert "NUMPAGES" in doc.sections[0].footer._element.xml
    # справка по компании-победителю лота T-5: перечень тендеров, признаки, подписи
    firm = next(b["bidder_id"] for b in d["bids"] if b.get("is_winner"))
    hist = c.get(f"/companies/{firm}").json()["history"]
    assert any(h["tender_id"] == "T-5" and "checks_during" in h for h in hist)
    for lang in ("ru", "uz"):
        r = c.get(f"/companies/{firm}/report.docx", params={"lang": lang})
        assert r.status_code == 200 and r.headers["content-disposition"].endswith('.docx"')
        doc = docx.Document(io.BytesIO(r.content))
        cells = " ".join(cell.text for t in doc.tables for row in t.rows for cell in row.cells)
        assert "T-5" in cells or str(d["tender"].get("lot_number")) in cells
        assert ("(подпись)" if lang == "ru" else "(imzo)") in cells
    assert c.get("/companies/NOPE/report.docx").status_code == 404


def rules_ml_points():
    from bidrig import rules
    return rules.ML_POINTS
