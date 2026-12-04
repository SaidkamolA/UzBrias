"""«Анализ файла»: Word / Excel / CSV с русскими и узбекскими заголовками → балл по каждому лоту."""

import io

import pandas as pd
import pytest
from docx import Document
from fastapi.testclient import TestClient

from app import file_analysis as fa
from app.api import app

ROWS = [  # лот, ИНН, участник, цена, победитель
    ("L-1", "300000001", "ALFA", "1 000 000", "да"),
    ("L-1", "300000002", "BETA", "1 010 000", ""),
    ("L-1", "300000003", "GAMMA", "1 020 000", ""),
    ("L-2", "300000001", "ALFA", "2 050 000", ""),
    ("L-2", "300000002", "BETA", "2 000 000", "да"),
]
HEAD_RU = ["№ лота", "ИНН участника", "Участник", "Цена предложения", "Победитель"]
HEAD_UZ = ["Lot raqami", "STIR", "Ishtirokchi", "Taklif narxi", "G‘olib"]


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    """Без обучения модели ставок (оно занимает секунды): ML проверяется отдельно, в пайплайне."""
    monkeypatch.setattr(fa, "ml_model", lambda: None)


def _csv() -> bytes:
    return pd.DataFrame(ROWS, columns=HEAD_RU).to_csv(index=False, sep=";").encode("utf-8-sig")


def _xlsx() -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        pd.DataFrame([["Протокол"]]).to_excel(w, sheet_name="Свод", header=False, index=False)
        pd.DataFrame(ROWS, columns=HEAD_RU).to_excel(w, sheet_name="Заявки", index=False, startrow=2)
    return buf.getvalue()


def _docx() -> bytes:
    d = Document()
    d.add_paragraph("Ma'lumotnoma")
    t = d.add_table(rows=1, cols=4)
    for c, h in zip(t.rows[0].cells, HEAD_UZ):
        c.text = h
    prev = None
    for lot, stir, name, price, _ in ROWS:
        cells = t.add_row().cells
        cells[0].text, prev = ("" if lot == prev else lot), lot   # номер лота — только в первой строке лота
        cells[1].text, cells[2].text, cells[3].text = stir, name, price
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.mark.parametrize("name,make", [("bids.csv", _csv), ("bids.xlsx", _xlsx), ("bids.docx", _docx)])
def test_formats(name, make):
    r = TestClient(app).post("/analyze/file", files={"file": (name, make(), "application/octet-stream")})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["n_lots"] == 2 and j["n_bids"] == 5 and j["n_companies"] == 3
    assert {i["tender_id"] for i in j["items"]} == {"L-1", "L-2"}
    assert all(0 <= i["risk_score"] <= 100 and i["risk_level"] for i in j["items"])
    assert [i["risk_score"] for i in j["items"]] == sorted((i["risk_score"] for i in j["items"]), reverse=True)
    assert any(t["role"] == "bids" for t in j["file"]["tables"])
    assert {"code": "few_bidders", "n": 1} in j["warnings"]   # L-2: две заявки


def test_numbers_and_columns():
    assert fa._number("1 234 567,50") == 1234567.5 and fa._number("1,234,000") == 1234000
    assert fa._number("1.234.000") == 1234000 and fa._number("12,5") == 12.5 and fa._number("") is None
    assert fa.match_column("Цена предложения, сум") == "bid_price_uzs"
    assert fa.match_column("G‘olib") == "is_winner" and fa.match_column("ИНН") == "company_stir"


def test_bad_files():
    c = TestClient(app)
    r = c.post("/analyze/file", files={"file": ("a.pdf", b"%PDF", "application/pdf")})
    assert r.status_code == 422 and "Word" in r.json()["detail"]
    r = c.post("/analyze/file", files={"file": ("a.csv", "Имя;Возраст\nАня;5\n".encode(), "text/csv")})
    assert r.status_code == 422 and "таблица заявок" in r.json()["detail"]
    one = pd.DataFrame([("A", "100"), ("B", "110"), ("C", "120")], columns=["Участник", "Цена"])
    r = c.post("/analyze/file", files={"file": ("x.csv", one.to_csv(index=False).encode(), "text/csv")})
    assert r.status_code == 200 and r.json()["items"][0]["tender_id"] == "LOT-1"
    assert {"code": "no_lot"} in r.json()["warnings"] and {"code": "no_stir"} in r.json()["warnings"]
