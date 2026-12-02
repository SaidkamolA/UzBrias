"""Public demo mode: no real tax IDs or firm names leave the API."""
import json

from fastapi.testclient import TestClient

from bidrig import privacy


def test_pseudonyms_are_stable_and_keyed():
    a, b = privacy.pseudonym("306587809", b"k1"), privacy.pseudonym("306587809", b"k2")
    assert a == privacy.pseudonym("306587809", b"k1") and a != b and a.startswith("F-")
    assert privacy.mask_text("firma 306587809 yutdi", b"k1") == f"firma {a} yutdi"


def test_public_demo_hides_firms(monkeypatch):
    monkeypatch.setenv("UZBRIAS_PUBLIC_DEMO", "1")
    monkeypatch.setenv("UZBRIAS_PSEUDONYM_KEY", "test-key")
    from app import data
    data._CACHE.clear()
    from app.api import app
    c = TestClient(app)
    import pandas as pd
    raw = pd.read_csv("Uzbek_BRIAS_Data/data/processed/companies.csv", dtype=str)
    firms = set(raw.company_stir) | {n for n in raw.company_name if len(n) > 12}
    payload = json.dumps([c.get("/tenders/MC-293439").json(), c.get("/groups").json()[:5],
                          c.get("/companies").json()], ensure_ascii=False)
    assert not any(f in payload for f in firms)
    assert "F-" in payload
    data._CACHE.clear()
