"""Смоук-проверка API и дашборда на текущих артефактах.

Запуск из корня репозитория:
    .venv/bin/python -m app.smoke_test            # реальные данные (по умолчанию)
    BIDRIG_SOURCE=synth .venv/bin/python -m app.smoke_test
    .venv/bin/python -m app.smoke_test --all      # оба режима подряд
Пути: BIDRIG_SOURCE (real|synth), BIDRIG_ARTIFACTS, BIDRIG_DATA.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.api import app
from app.data import INSUFFICIENT, data_dir, load_store

ROOT = Path(__file__).resolve().parents[1]
__test__ = False  # скрипт, а не модуль pytest (запускается через python -m app.smoke_test)
DEMO_LOTS = {"MC-291884", "MC-293441", "MC-293435", "MC-293433", "MC-293439"}
failures: list[str] = []



def _agent_has_credentials() -> bool:
    from app.agent import _has_credentials
    return _has_credentials()

def check(name: str, cond: bool, detail: str = ""):
    print(f"[{'OK' if cond else 'FAIL'}] {name}{' — ' + detail if detail else ''}")
    if not cond:
        failures.append(name)


def test_api_common(c: TestClient):
    s = load_store()
    r = c.get("/health")
    check("GET /health", r.status_code == 200 and r.json()["status"] == "ok", str(r.json()))
    r = c.get("/metrics")
    check("GET /metrics", r.status_code == 200 and bool(r.json()), f"keys={list(r.json())[:6]}")
    r = c.get("/coverage")
    check("GET /coverage", r.status_code == 200 and r.json().get("n_catalog", 0) > 0,
          f"n_catalog={r.json().get('n_catalog')}")
    r = c.get("/tenders", params={"risk_level": "high", "limit": 5})
    j = r.json()
    check("GET /tenders?risk_level=high", r.status_code == 200 and all(i["risk_level"] == "high" for i in j["items"]),
          f"total={j.get('total')}")
    region = s.scored["region"].iloc[0] if "region" in s.tenders.columns else None
    if region:
        r = c.get("/tenders", params={"region": region, "limit": 3})
        check("GET /tenders?region=", r.status_code == 200 and all(i["region"] == region for i in r.json()["items"]))
    tid = s.tenders["tender_id"].iloc[0]
    r = c.get(f"/tenders/{tid}")
    j = r.json()
    check(f"GET /tenders/{tid}", r.status_code == 200 and "explanation" in j and "bids" in j,
          f"score={j.get('risk_score')}, expl={len(j.get('explanation', []))}, bids={len(j.get('bids', []))}")
    check("GET /tenders/<unknown> → 404", c.get("/tenders/__nope__").status_code == 404)
    cid = s.companies["company_id"].iloc[0]
    r = c.get(f"/companies/{cid}")
    check(f"GET /companies/{cid}", r.status_code == 200 and "history" in r.json(),
          f"history={len(r.json().get('history', []))}")
    r = c.get("/groups")
    j = r.json()
    scores = [g.get("score") or 0 for g in j] if isinstance(j, list) else []
    check("GET /groups (балл > 0, по убыванию)", r.status_code == 200 and bool(j) and all(x > 0 for x in scores)
          and scores == sorted(scores, reverse=True), f"n={len(j)}")
    gid = j[0]["group_id"] if j else "G0001"
    check(f"GET /groups/{gid}", c.get(f"/groups/{gid}").status_code == 200)
    check("GET /openapi.json", c.get("/openapi.json").status_code == 200)


def test_api_real(c: TestClient):
    s = load_store()
    check("источник = real", s.is_real, str(s.path))
    r = c.get("/tenders", params={"limit": 10_000}).json()
    levels = {i["risk_level"] for i in r["items"]}
    check("insufficient_data скрыт по умолчанию", INSUFFICIENT not in levels and r["hidden_insufficient"] > 0,
          f"total={r['total']}, скрыто={r['hidden_insufficient']}")
    r2 = c.get("/tenders", params={"include_insufficient": True, "limit": 1}).json()
    check("include_insufficient=true показывает все лоты", r2["total"] == len(s.tenders), f"total={r2['total']}")
    allr = c.get("/tenders", params={"limit": 10_000}).json()["items"]
    c3c5 = {i["tender_id"] for i in allr if {"C3", "C5"} <= set(str(i.get("checks_fired") or "").split(","))}
    check("C3+C5 (группа и «прикрывающая» ставка) = лоты демо-кейса G0001", c3c5 == DEMO_LOTS, f"{sorted(c3c5)}")
    check("балл 0..100", all(0 <= (i["risk_score"] or 0) <= 100 for i in allr))
    high = {"items": [i for i in allr if i["tender_id"] in DEMO_LOTS]}
    it = high["items"][0] if high["items"] else {}
    check("в списке: title, customer_name, protocol_url", all(it.get(k) for k in ("title", "customer_name", "protocol_url")))
    j = c.get("/tenders/MC-293439").json()
    starts = [b for b in j.get("bids", []) if b.get("is_start_price")]
    check("MC-293439: заявка на стартовой цене + протокол",
          len(j.get("bids", [])) == 2 and len(starts) == 1 and bool(j.get("protocol_url"))
          and (j.get("group") or {}).get("group_id") == "G0001",
          f"start={[b.get('bidder_name') for b in starts]}")
    g = c.get("/groups").json()
    check("G0001 — первая группа", bool(g) and g[0]["group_id"] == "G0001", f"{g[0]['group_id'] if g else None}")
    sh = g[0].get("shared_tenders", []) if g else []
    check("G0001: совместные лоты со ссылками на протокол",
          len(sh) == 12 and all(x.get("protocol_url") for x in sh)
          and DEMO_LOTS <= {x["tender_id"] for x in sh if x.get("directed_cover")}, f"n={len(sh)}")
    types = {x.get("type") for x in c.get("/groups", params={"include_zero": True, "limit": 5000}).json()}
    check("в /groups есть пары и тройки", {"pair", "triple"} <= types, str(types))
    m = c.get("/metrics").json()
    rows = m.get("benchmark_by_country", [])
    check("/metrics: бенчмарк по 3 странам", {r_["country"] for r_ in rows} == {"Switzerland", "Japan", "Italy"},
          f"строк={len(rows)}")
    check("/metrics: на узбекских данных меток нет", m.get("uzbekistan", {}).get("labels_available") is False)
    cov = c.get("/coverage").json()
    check("/coverage: 5 448 лотов, 120 полных", cov.get("n_catalog") == 5448 and cov.get("n_complete_bids") == 120,
          f"{cov.get('n_catalog')} / {cov.get('n_complete_bids')}")

    sample = s.bids[s.bids["tender_id"].isin(DEMO_LOTS)][["tender_id", "bidder_id", "bid_amount", "is_winner",
                                                          "is_reserve", "is_disqualified"]]
    sample = sample.assign(**{k: sample[k].astype(bool) for k in ("is_winner", "is_reserve", "is_disqualified")})
    r = c.post("/score", json={"bids": sample.to_dict(orient="records")})
    j = r.json()
    check("POST /score (JSON, реальная модель)", r.status_code == 200 and sum({"C3", "C5"} <= set(str(i.get("checks_fired") or "").split(","))
                                                         for i in j.get("items", [])) == 5,
          f"by_level={j.get('by_level')}" if r.status_code == 200 else str(j)[:300])
    buf = io.BytesIO(sample.to_csv(index=False).encode())
    r = c.post("/score", files={"file": ("bids.csv", buf, "text/csv")})
    check("POST /score (CSV)", r.status_code == 200 and r.json().get("n_tenders", 0) == 5,
          "" if r.status_code == 200 else str(r.json())[:300])
    if r.status_code == 200 and r.json()["items"]:
        check("POST /score → explanation", "explanation" in r.json()["items"][0])


def test_api_synth(c: TestClient):
    bids_path = data_dir() / "bids.csv"
    try:
        import bidrig.scoring  # noqa: F401
    except Exception as e:  # noqa: BLE001
        print(f"[SKIP] POST /score — ядро недоступно: {e}")
        return
    if not bids_path.exists():
        print("[SKIP] POST /score — нет data/bids.csv")
        return
    bids = pd.read_csv(bids_path)
    sample = bids[bids["tender_id"].isin(bids["tender_id"].drop_duplicates().head(20))]
    r = c.post("/score", json={"bids": sample.to_dict(orient="records")})
    j = r.json()
    check("POST /score (JSON)", r.status_code == 200 and j.get("n_tenders", 0) > 0,
          f"n={j.get('n_tenders')}, by_level={j.get('by_level')}" if r.status_code == 200 else str(j)[:300])
    buf = io.BytesIO(sample.to_csv(index=False).encode())
    r = c.post("/score", files={"file": ("bids.csv", buf, "text/csv")})
    check("POST /score (CSV)", r.status_code == 200 and r.json().get("n_tenders", 0) > 0,
          "" if r.status_code == 200 else str(r.json())[:300])
    if r.status_code == 200 and r.json()["items"]:
        check("POST /score → explanation", "explanation" in r.json()["items"][0])


def test_dashboard():
    from streamlit.testing.v1 import AppTest
    real = load_store().is_real

    def app(page: str, **qp) -> AppTest:
        at = AppTest.from_file(str(ROOT / "app" / "dashboard.py"), default_timeout=180)
        at.query_params["page"] = page
        for k, v in qp.items():
            at.query_params[k] = v
        at.run()
        return at

    def ok(name: str, at: AppTest, detail: str = ""):
        errs = [str(e.value)[:400] for e in at.exception]
        check(name, not errs, "; ".join(errs) or detail)

    pages = ["page_overview", "page_tenders", "page_groups", "page_company", "page_score", "page_quality",
             "page_agent"]
    for page in pages:
        at = app(page)
        ok(f"dashboard: {page}", at)
        if real and page == "page_overview":
            text = " ".join(x.value for x in at.info) + " ".join(x.value for x in at.markdown)
            check("обзор: охват 120 из 5 448 и предел скидки", "120" in text and "5 448" in text and "46" in text)
        if real and page == "page_groups":
            check("группы: G0001 выбрана первой", at.selectbox(key="group_pick").value.startswith("G0001"))
        if page == "page_agent" and not _agent_has_credentials():
            check("агент без ключа: понятное сообщение", any("ANTHROPIC_API_KEY" in w.value for w in at.warning))
            at.button(key="agent_tool_run").click().run()
            ok("агент без ключа: инструмент get_lot", at, "")
            check("агент: get_lot вернул данные", bool(at.json))

    # интерактив: фильтр + выбор тендера, другая группа, поиск компании, демо-скоринг
    at = app("page_tenders")
    top_region = load_store().tenders["region"].iloc[0]  # регион лота с наибольшим баллом — фильтр не пуст
    at.multiselect[1].select(top_region if top_region in at.multiselect[1].options else at.multiselect[1].options[0]).run()
    sb = at.selectbox(key="tender_pick")
    sb.select(sb.options[min(2, len(sb.options) - 1)]).run()
    ok("dashboard: фильтр + карточка тендера", at, sb.value)
    if real:
        at = app("page_tenders", tender="MC-293439")
        ok("dashboard: прямая ссылка на MC-293439", at, at.selectbox(key="tender_pick").value)
        check("карточка MC-293439 открыта по ссылке", at.selectbox(key="tender_pick").value == "MC-293439")
        at.multiselect[0].select("insufficient_data").run()
        sb = at.selectbox(key="tender_pick")
        sb.select(sb.options[-1]).run()
        ok("dashboard: лот без данных (insufficient_data)", at, sb.value)
    at = app("page_groups")
    sb = at.selectbox(key="group_pick")
    sb.select(sb.options[-1]).run()
    ok("dashboard: выбор другой группы", at, sb.value)
    if real:
        at.checkbox(key="show_zero").check().run()
        at.radio(key="group_type").set_value(at.radio(key="group_type").options[2]).run()
        ok("dashboard: тройки с нулевым баллом", at, at.selectbox(key="group_pick").value)
    at = app("page_company")
    name = load_store().companies["name"].iloc[0].split()[-1] if "name" in load_store().companies else "C"
    at.text_input[0].input(name).run()
    ok("dashboard: поиск компании", at, at.selectbox[0].value if at.selectbox else "")
    at = app("page_score")
    demo = [b for b in at.button if b.label == "Демо-пример"]
    if demo:
        demo[0].click().run()
        ok("dashboard: демо-скоринг", at, "; ".join(x.value for x in at.success))
        if not at.success:
            check("dashboard: демо-скоринг вернул результат", False, "; ".join(x.value for x in at.error))
    at = app("page_overview")
    if len(at.sidebar.selectbox):
        at.sidebar.selectbox(key="lang").select("uz").run()
        ok("dashboard: узбекский язык", at, at.title[0].value if at.title else "")


def run_all() -> int:
    code = 0
    for src in ("real", "synth"):
        print(f"\n===== BIDRIG_SOURCE={src} =====", flush=True)
        env = {**os.environ, "BIDRIG_SOURCE": src}
        code |= subprocess.call([sys.executable, "-m", "app.smoke_test"], env=env, cwd=ROOT)
    print("\nОба режима:", "всё OK" if code == 0 else "есть ошибки")
    return code


if __name__ == "__main__":
    if "--all" in sys.argv:
        sys.exit(run_all())
    client = TestClient(app)
    test_api_common(client)
    if load_store().is_real:
        test_api_real(client)
    else:
        test_api_synth(client)
    test_dashboard()
    print("\nИтого:", "всё OK" if not failures else f"ошибок {len(failures)}: {failures}")
    sys.exit(1 if failures else 0)
