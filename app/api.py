"""REST API UzBrias: очередь проверки закупок, группы участников, охват данных, онлайн-скоринг.

Источник по умолчанию — реальные данные Shaffof Qurilish (``artifacts_real``); синтетика — ``BIDRIG_SOURCE=synth``.
Запуск: ``uvicorn app.api:app --reload`` (документация — http://127.0.0.1:8000/docs).
"""

from __future__ import annotations

import io
import json
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field

from app.data import INSUFFICIENT, artifacts_dir, clean, first_url, load_store, records, strip_urls

TAGS = [
    {"name": "Служебное", "description": "Состояние сервиса, охват данных и метрики бенчмарка."},
    {"name": "Тендеры", "description": "Балл приоритета проверки по лотам и объяснения."},
    {"name": "Компании", "description": "Профили участников торгов."},
    {"name": "Группы", "description": "Пары и тройки компаний — кандидаты для проверки на сговор."},
    {"name": "Скоринг", "description": "Оценка новых книг заявок."},
]

app = FastAPI(
    title="UzBrias API — выявление сговора на торгах",
    description=(
        "API системы раннего предупреждения о сговоре на государственных закупках (bid rigging).\n\n"
        "По умолчанию — реальные лоты Shaffof Qurilish (tender.mc.uz). Меток сговора по Узбекистану нет, поэтому "
        "балл (0..1) — **очередь проверки, а не вероятность и не доказательство**. Каждый сигнал сопровождается "
        "ссылкой на протокол (`protocol_url`) или карточку лота (`source_url`)."
    ),
    version="0.2.0",
    openapi_tags=TAGS,
)
app.add_middleware(GZipMiddleware, minimum_size=1024)  # список лотов и группы — сотни КБ JSON

TENDER_LIST_COLS = ["tender_id", "lot_number", "title", "customer_name", "customer_stir", "procuring_entity",
                    "region", "category", "announce_date", "published_date", "award_date",
                    "starting_price_uzs", "estimated_price", "winning_price_uzs", "n_bidders",
                    "winner_id", "winner_stir", "winning_bid", "bid_coverage", "cohort", "coalition_group_id",
                    "protocol_url", "source_url", "risk_score", "risk_level", "top_reasons",
                    "checks_fired", "checks_computed", "checks_critical"]
HIDDEN_LABELS = ["is_collusive", "cartel_id"]  # метки синтетики не отдаём наружу как «признаки»
START_TOL = 0.01  # сум: ставка считается равной стартовой цене


def _store():
    s = load_store()
    if not s.ok:
        raise HTTPException(503, f"Артефакты не найдены в {artifacts_dir()}. Запустите python -m bidrig.pipeline")
    return s


def _reasons(s: str) -> list[str]:
    return [strip_urls(r) for r in str(s or "").split("|") if r.strip()]


def _reason_items(s: str) -> list[dict]:
    return [{"text": strip_urls(r), "url": first_url(r)} for r in str(s or "").split("|") if r.strip()]


# --- модели ответа (для OpenAPI) ----------------------------------------------------------

class Health(BaseModel):
    status: str = Field(description="ok — артефакты загружены, no_artifacts — пайплайн ещё не запускался")
    artifacts: str = Field(description="Путь к папке артефактов")
    n_tenders: int = Field(description="Число лотов в каталоге")
    n_companies: int = Field(description="Число компаний")
    n_groups: int = Field(description="Число групп-кандидатов (пары и тройки)")
    source: str | None = Field(None, description="real — реальные данные, synth — синтетика")
    n_scored: int | None = Field(None, description="Лотов с рассчитанным баллом")


class TenderShort(BaseModel):
    tender_id: str = Field(description="ID лота (MC-…)")
    lot_number: str | None = Field(None, description="Публичный номер лота")
    title: str | None = Field(None, description="Название лота")
    customer_name: str | None = Field(None, description="Заказчик")
    customer_stir: str | None = Field(None, description="ИНН заказчика")
    procuring_entity: str | None = Field(None, description="Заказчик (синоним customer_name)")
    region: str | None = Field(None, description="Регион")
    category: str | None = Field(None, description="Категория закупки")
    announce_date: str | None = Field(None, description="Дата публикации")
    published_date: str | None = Field(None, description="Дата публикации")
    award_date: str | None = Field(None, description="Дата определения победителя")
    starting_price_uzs: float | None = Field(None, description="Стартовая цена, сум")
    estimated_price: float | None = Field(None, description="Стартовая/ожидаемая цена, сум")
    winning_price_uzs: float | None = Field(None, description="Цена победителя, сум")
    n_bidders: int | None = Field(None, description="Число участников (по порталу)")
    winner_id: str | None = Field(None, description="ИНН/ID победителя")
    winner_stir: str | None = Field(None, description="ИНН победителя")
    winner_name: str | None = Field(None, description="Название победителя")
    winning_bid: float | None = Field(None, description="Победившая ставка, сум")
    bid_coverage: str | None = Field(None, description="complete — полный комплект заявок, no_result_snapshot — нет")
    cohort: str | None = Field(None, description="Когорта выгрузки")
    coalition_group_id: str | None = Field(None, description="Группа с наибольшим баллом среди участников лота")
    protocol_url: str | None = Field(None, description="Ссылка на протокол (PDF)")
    source_url: str | None = Field(None, description="Ссылка на карточку лота на портале")
    risk_score: float | None = Field(None, description="Балл UzBrias v1.1, 0..100 (пусто при insufficient_data)")
    risk_level: str = Field(description="Уровень: urgent (сработала C1/D3/D6) | high 50-100 | medium 25-49 | low 0-24 | insufficient_data")
    top_reasons: list[str] = Field(default_factory=list, description="Главные причины на русском (без ссылок)")
    checks_fired: str | None = Field(None, description="Сработавшие проверки v1.1 через запятую, например «C3,C5»")
    checks_computed: int | None = Field(None, description="Сколько из 21 проверок удалось посчитать")
    checks_critical: str | None = Field(None, description="Сработавшие критические проверки (C1, D3, D6)")


class TenderList(BaseModel):
    total: int = Field(description="Всего лотов, подходящих под фильтр")
    items: list[TenderShort]
    hidden_insufficient: int = Field(0, description="Сколько лотов insufficient_data скрыто фильтром по умолчанию")


class ScoreRequest(BaseModel):
    bids: list[dict[str, Any]] = Field(
        description=("Заявки: tender_id, bidder_id (или company_stir), bid_amount (или bid_price_uzs), is_winner; "
                     "для реальных данных также is_reserve, is_disqualified"),
        json_schema_extra={"example": [
            {"tender_id": "MC-293439", "bidder_id": "310795589", "bid_amount": 7_790_000, "is_winner": True,
             "is_reserve": False, "is_disqualified": False},
            {"tender_id": "MC-293439", "bidder_id": "306587809", "bid_amount": 8_200_000, "is_winner": False,
             "is_reserve": True, "is_disqualified": False},
        ]},
    )
    tenders: list[dict[str, Any]] | None = Field(None, description="Лоты (необязательно), колонки как в tenders.csv")
    companies: list[dict[str, Any]] | None = Field(None, description="Компании (необязательно), колонки как в companies.csv")


# --- эндпоинты ----------------------------------------------------------------------------

@app.get("/health", response_model=Health, tags=["Служебное"], summary="Проверка состояния сервиса")
def health():
    s = load_store()
    return Health(status="ok" if s.ok else "no_artifacts", artifacts=str(s.path),
                  n_tenders=len(s.tenders), n_companies=len(s.companies), n_groups=len(s.groups),
                  source=s.source if s.ok else None, n_scored=len(s.scored) if s.ok else None)


METHOD_NAMES = {"gradient_boosting": "Бустинг", "logistic_regression": "Логистическая регрессия",
                "rule_based": "Правила"}
COUNTRY_NAMES = {"Switzerland": "Швейцария", "Japan": "Япония", "Italy": "Италия"}


def _country_rows(section: dict) -> list[dict]:
    rows = []
    for country, info in (section or {}).items():
        if not isinstance(info, dict):
            continue
        models = info.get("models") or {}
        base = {"country": country, "country_ru": COUNTRY_NAMES.get(country, country),
                "n_test": info.get("n_test"), "positives": info.get("positives"),
                "prevalence": info.get("prevalence"), "status": info.get("status", "evaluated"),
                "reason": info.get("reason")}
        if not models:
            rows.append({**base, "method": None, "method_ru": None})
        for method, vals in models.items():
            rows.append({**base, "method": method, "method_ru": METHOD_NAMES.get(method, method), **(vals or {})})
    return rows


UZ_ML_NOTE = (
    "ML-часть в узбекском балле мала (вес 0,15 только у групп с информативными лотами): цены почти всех заявок "
    "стоят на законном пределе скидки или на стартовой цене, поэтому ценовые скрининги Imhof/Wallimann "
    "вырождены (медианный CV = 0), а информативных лотов (≥3) достаточно лишь у трёх троек. Модель переносится "
    "с Швейцарии/Японии/Италии, но распределения признаков сильно сдвинуты (KS ≈ 1). Поэтому узбекский балл — "
    "прозрачная формула из наблюдаемых ролей: ставка на стартовой цене у проигравшего, повтор состава у заказчика, "
    "один и тот же победитель; каждый вклад виден в карточке лота."
)


@app.get("/metrics", tags=["Служебное"], summary="Метрики бенчмарка",
         description=("Содержимое metrics.json. Для реальных данных дополнительно: `benchmark_by_country` — "
                      "leave-one-country-out по странам Mendeley (Швейцария, Япония, Италия), "
                      "`group_kfold_by_country` — проверка на новых фирмах внутри страны, "
                      "`uzbekistan` — секция «меток нет», `uzbekistan_ml_note` — почему ML-часть балла мала."))
def metrics():
    m = dict(_store().metrics)
    if "leave_one_country_out" in m:
        m["benchmark_by_country"] = _country_rows(m.get("leave_one_country_out"))
        m["group_kfold_by_country"] = _country_rows(m.get("group_kfold"))
        uz = dict(m.get("uzbekistan") or {})
        uz.setdefault("labels_available", False)
        uz.setdefault("note", "На узбекских данных меток сговора нет. Балл задаёт очередь проверки.")
        m["uzbekistan"] = uz
        m["uzbekistan_ml_note"] = UZ_ML_NOTE
    return clean(m)


@app.get("/coverage", tags=["Служебное"], summary="Охват данных",
         description=("Сколько лотов в каталоге и у скольких есть полный комплект заявок (по "
                      "`Uzbek_BRIAS_Data/evidence/coverage.md` и таблицам processed/): 5 448 лотов, 120 с полными "
                      "заявками, 871 заявка, 104 компании, скидка на законном пределе и т. д."))
def coverage():
    s = _store()
    if s.coverage:
        return s.coverage
    levels = s.tenders["risk_level"].value_counts().to_dict()
    return clean({"source": "synth", "n_catalog": len(s.tenders), "n_scored": len(s.scored),
                  "n_complete_bids": len(s.scored), "complete_share": 1.0, "risk_levels": levels,
                  "n_bids": len(s.bids) if s.bids is not None else None, "n_companies": len(s.companies),
                  "n_groups": len(s.groups), "labels_available": True,
                  "note": "Синтетические данные для тестов (метки сговора известны)."})


@app.get("/tenders", response_model=TenderList, tags=["Тендеры"], summary="Список лотов с баллом",
         description=("Лоты по убыванию балла с фильтрами. Лоты без полного комплекта заявок "
                      "(`insufficient_data`) по умолчанию скрыты — включите `include_insufficient=true` "
                      "или запросите `risk_level=insufficient_data`."))
def tenders(
    risk_level: Literal["low", "medium", "high", "urgent", "insufficient_data"] | None = Query(None, description="Уровень"),
    region: str | None = Query(None, description="Регион (точное совпадение)"),
    category: str | None = Query(None, description="Категория (точное совпадение)"),
    min_score: float | None = Query(None, ge=0, le=100, description="Минимальный балл 0..100"),
    include_insufficient: bool = Query(False, description="Показать лоты без данных (insufficient_data)"),
    q: str | None = Query(None, description="Поиск по ID лота, названию или заказчику"),
    limit: int = Query(100, ge=1, le=10_000, description="Максимум записей"),
    offset: int = Query(0, ge=0, description="Смещение для постраничного вывода"),
):
    s = _store()
    df = s.tenders
    hidden = 0
    if risk_level:
        df = df[df["risk_level"] == risk_level]
    elif not include_insufficient:
        hidden = int((df["risk_level"] == INSUFFICIENT).sum())
        df = df[df["risk_level"] != INSUFFICIENT]
    if region and "region" in df.columns:
        df = df[df["region"] == region]
    if category and "category" in df.columns:
        df = df[df["category"] == category]
    if min_score is not None:
        df = df[df["risk_score"] >= min_score]
    if q:
        mask = pd.Series(False, index=df.index)
        for col in ("tender_id", "lot_number", "title", "customer_name", "procuring_entity"):
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(q, case=False, na=False, regex=False)
        df = df[mask]
    page = df.iloc[offset: offset + limit]
    items = []
    for r in records(page[[c for c in TENDER_LIST_COLS if c in page.columns]]):
        r["top_reasons"] = _reasons(r.get("top_reasons"))
        if r.get("winner_id"):
            r["winner_name"] = s.company_name(r["winner_id"])
        items.append(r)
    return {"total": len(df), "items": items, "hidden_insufficient": hidden}


def _group_summary(s, g: dict | None) -> dict | None:
    if not g:
        return None
    keep = ["group_id", "type", "members", "score", "n_shared_tenders", "cover_lots", "components", "evidence"]
    out = {k: g.get(k) for k in keep if k in g}
    out["member_names"] = [s.company_name(m) for m in g["members"]]
    out["evidence"] = [strip_urls(e) for e in g.get("evidence", [])]
    return out


@app.get("/tenders/{tender_id}", tags=["Тендеры"], summary="Карточка лота",
         description=("Балл, признаки, объяснение (вклады с текстом), заявки с названиями компаний и отметкой "
                      "`is_start_price` (ставка = стартовая цена), группа-кандидат и ссылки на протокол."))
def tender(tender_id: str):
    s = _store()
    t = s.tender(tender_id)
    if t is None:
        raise HTTPException(404, f"Лот {tender_id} не найден")
    raw_reasons = t.pop("top_reasons", "")
    for k in HIDDEN_LABELS:
        t.pop(k, None)
    bids = s.tender_bids(tender_id)
    start = t.get("starting_price_uzs", t.get("estimated_price"))
    if not bids.empty:
        if "bidder_name" not in bids.columns:
            bids = bids.assign(bidder_name=bids["bidder_id"].map(s.company_name))
        if start is not None and pd.notna(start):
            bids = bids.assign(is_start_price=(bids["bid_amount"] - start).abs() <= START_TOL,
                               discount_from_start=1 - bids["bid_amount"] / start)
    gid = t.get("coalition_group_id")
    expl = [{**e, "text_plain": strip_urls(e.get("text"))} for e in s.explanations.get(str(tender_id), [])]
    return clean({
        "tender": t,
        "risk_score": t.get("risk_score"),
        "risk_level": t.get("risk_level"),
        "top_reasons": _reasons(raw_reasons),
        "reasons": _reason_items(raw_reasons),
        "explanation": expl,
        "bids": records(bids) if not bids.empty else [],
        "title": t.get("title"),
        "customer_name": t.get("customer_name", t.get("procuring_entity")),
        "starting_price_uzs": start,
        "protocol_url": t.get("protocol_url"),
        "source_url": t.get("source_url"),
        "winner_name": s.company_name(t["winner_id"]) if isinstance(t.get("winner_id"), str) else None,
        "group": _group_summary(s, s.group(gid)) if isinstance(gid, str) and gid else None,
        "insufficient_data": t.get("risk_level") == INSUFFICIENT,
        "checks": {"fired": [c for c in str(t.get("checks_fired") or "").split(",") if c],
                   "computed": t.get("checks_computed"), "total": 21,
                   "groups": {g: t.get(f"group_{g}") for g in "ABCD"}},
    })


COMPANY_LIST_COLS = ["company_id", "name", "region", "risk_score", "n_bids", "n_wins", "n_scored", "win_rate",
                     "group_id"]


@app.get("/companies", tags=["Компании"], summary="Список компаний",
         description="Компании для поиска и таблиц: ИНН, название, регион, балл, заявки и победы. "
                     "Сортировка — по убыванию балла. `q` ищет по ИНН и названию.")
def companies(
    q: str | None = Query(None, description="Поиск по ИНН/ID или названию"),
    limit: int = Query(500, ge=1, le=10_000, description="Максимум записей"),
    offset: int = Query(0, ge=0, description="Смещение"),
):
    s = _store()
    df = s.companies
    if q:
        mask = df["company_id"].astype(str).str.contains(q, case=False, na=False, regex=False)
        if "name" in df.columns:
            mask |= df["name"].astype(str).str.contains(q, case=False, na=False, regex=False)
        df = df[mask]
    if "risk_score" in df.columns:
        df = df.sort_values(["risk_score", "company_id"], ascending=[False, True], na_position="last")
    page = df.iloc[offset: offset + limit]
    items = records(page[[c for c in COMPANY_LIST_COLS if c in page.columns]])
    n_groups: dict[str, int] = {}
    for g in s.groups:
        if (g.get("score") or 0) > 0:
            for m in g["members"]:
                n_groups[m] = n_groups.get(m, 0) + 1
    for it in items:
        it["n_groups_positive"] = n_groups.get(str(it["company_id"]), 0)
    return clean({"total": len(df), "items": items})


@app.get("/companies/{company_id}", tags=["Компании"], summary="Профиль компании",
         description="Балл компании, группы (пары/тройки) с положительным баллом, история участия со ссылками.")
def company(company_id: str, history_limit: int = Query(200, ge=0, le=5000, description="Максимум записей истории")):
    s = _store()
    c = s.company(company_id)
    if c is None:
        raise HTTPException(404, f"Компания {company_id} не найдена")
    gid = c.get("group_id") or None
    hist = s.company_history(company_id)
    return clean({
        "company": c,
        "group": s.group(gid) if gid else None,
        "groups": [_group_summary(s, g) for g in s.company_groups(company_id)],
        "history": records(hist.tail(history_limit)) if not hist.empty else [],
    })


def _group_out(s, g: dict, rank: int | None = None) -> dict:
    out = {**g, "member_names": [s.company_name(m) for m in g["members"]],
           "members_info": [{"company_id": m, "name": s.company_name(m),
                             "region": (s.company(m) or {}).get("region")} for m in g["members"]],
           "evidence_plain": [strip_urls(e) for e in g.get("evidence", [])],
           "shared_tenders": s.shared_tenders(g)}
    if rank is not None:
        out["rank"] = rank
    return out


@app.get("/groups", tags=["Группы"], summary="Группы-кандидаты (пары и тройки)",
         description=("Пары и тройки компаний по убыванию балла. По умолчанию — только с положительным баллом "
                      "(`include_zero=true` — все). У каждой группы — совместные лоты (`shared_tenders`) с "
                      "названием, победителем и ссылками на протокол."))
def groups(
    min_score: float | None = Query(None, description="Минимальный балл группы"),
    include_zero: bool = Query(False, description="Включить группы с нулевым баллом"),
    type: Literal["pair", "triple"] | None = Query(None, description="Только пары или только тройки"),  # noqa: A002
    limit: int = Query(200, ge=1, le=5000, description="Максимум групп"),
    offset: int = Query(0, ge=0, description="Смещение"),
):
    s = _store()
    sel = []
    for rank, g in enumerate(s.groups, start=1):
        sc = g.get("score") or 0
        if min_score is not None and sc < min_score:
            continue
        if not include_zero and sc <= 0:
            continue
        if type and g.get("type") != type:
            continue
        sel.append((rank, g))
    return clean([_group_out(s, g, rank) for rank, g in sel[offset: offset + limit]])


@app.get("/groups/graph", tags=["Группы"], summary="Граф совместного участия",
         description=("Узлы (компании из выбранных групп) и рёбра co-bidding одним запросом: `weight` — число "
                      "лотов, где обе компании подали допущенные заявки, `groups` — группы, в которые пара входит "
                      "вместе. Фильтры те же, что у `/groups`; по умолчанию — группы с баллом > 0."))
def groups_graph(
    include_zero: bool = Query(False, description="Включить группы с нулевым баллом"),
    type: Literal["pair", "triple"] | None = Query(None, description="Только пары или только тройки"),  # noqa: A002
    limit: int = Query(200, ge=1, le=5000, description="Максимум групп"),
):
    s = _store()
    sel = [(rank, g) for rank, g in enumerate(s.groups, start=1)
           if (include_zero or (g.get("score") or 0) > 0) and (not type or g.get("type") == type)][:limit]
    member_groups: dict[str, list[str]] = {}
    for _, g in sel:
        for m in g["members"]:
            member_groups.setdefault(m, []).append(g["group_id"])
    nodes = []
    for m, gids in member_groups.items():
        c = s.company(m) or {}
        nodes.append({"id": m, "name": s.company_name(m), "region": c.get("region"),
                      "risk_score": c.get("risk_score"), "n_bids": c.get("n_bids"), "n_wins": c.get("n_wins"),
                      "groups": gids, "top_group": gids[0]})
    pair_groups: dict[tuple[str, str], list[str]] = {}
    for _, g in sel:
        ms = sorted(g["members"])
        for i in range(len(ms)):
            for j in range(i + 1, len(ms)):
                pair_groups.setdefault((ms[i], ms[j]), []).append(g["group_id"])
    edges = []
    co = s.co_bidding(list(member_groups))
    for a, b, n in co[["a", "b", "n"]].itertuples(index=False):
        key = (min(a, b), max(a, b))
        edges.append({"source": key[0], "target": key[1], "weight": int(n), "groups": pair_groups.get(key, [])})
    groups_out = [{"group_id": g["group_id"], "rank": rank, "type": g.get("type"), "score": g.get("score"),
                   "members": g["members"], "n_shared_tenders": g.get("n_shared_tenders")} for rank, g in sel]
    return clean({"groups": groups_out, "nodes": nodes, "edges": edges})


@app.get("/groups/{group_id}", tags=["Группы"], summary="Карточка группы",
         description="Участники, балл и его компоненты, доказательства, совместные лоты со ссылками на протоколы.")
def group(group_id: str):
    s = _store()
    g = s.group(group_id)
    if g is None:
        raise HTTPException(404, f"Группа {group_id} не найдена")
    rank = next(i for i, x in enumerate(s.groups, start=1) if x["group_id"] == g["group_id"])
    return clean(_group_out(s, g, rank))


SCORE_BODY = {
    "required": True,
    "content": {
        "application/json": {"schema": ScoreRequest.model_json_schema(ref_template="#/components/schemas/{model}")},
        "multipart/form-data": {"schema": {
            "type": "object",
            "required": ["file"],
            "properties": {
                "file": {"type": "string", "format": "binary", "description": "CSV с заявками (bids.csv)"},
                "tenders_file": {"type": "string", "format": "binary", "description": "CSV с лотами (необязательно)"},
                "companies_file": {"type": "string", "format": "binary", "description": "CSV с компаниями (необязательно)"},
            },
        }},
    },
}


async def _parse_score_request(request: Request) -> tuple[pd.DataFrame, pd.DataFrame | None, pd.DataFrame | None]:
    ctype = request.headers.get("content-type", "")
    dtype = str if load_store().is_real else None  # реальные ИНН и номера лотов — строки
    if ctype.startswith("multipart/form-data"):
        form = await request.form()
        if "file" not in form:
            raise HTTPException(422, "Нужен файл заявок в поле 'file'")

        async def read(name):
            f = form.get(name)
            if f is None or isinstance(f, str):
                return None
            return pd.read_csv(io.BytesIO(await f.read()), dtype=dtype)

        return await read("file"), await read("tenders_file"), await read("companies_file")
    if ctype.startswith("text/csv"):
        return pd.read_csv(io.BytesIO(await request.body()), dtype=dtype), None, None
    try:
        payload = ScoreRequest.model_validate(json.loads(await request.body()))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, f"Некорректный JSON: {e}") from e
    to_df = lambda rows: pd.DataFrame(rows) if rows else None  # noqa: E731
    return pd.DataFrame(payload.bids), to_df(payload.tenders), to_df(payload.companies)


@app.post("/score", tags=["Скоринг"], summary="Оценить новые книги заявок",
          description=(
              "Принимает заявки (и опционально лоты/компании) в JSON или CSV-файлом (multipart, поле `file`), "
              "вызывает `bidrig.scoring.score_bids` и возвращает балл и объяснение по каждому лоту. "
              "Для реальных данных книга заявок заменяет архивную в снимке, и балл пересчитывается."
          ),
          openapi_extra={"requestBody": SCORE_BODY})
async def score(request: Request):
    bids, tenders_df, companies_df = await _parse_score_request(request)
    ok_cols = [{"tender_id", "bidder_id", "bid_amount"}, {"tender_id", "company_stir", "bid_price_uzs"}]
    if bids is None or not any(c.issubset(bids.columns) for c in ok_cols):
        raise HTTPException(422, "В заявках нужны колонки: tender_id, bidder_id, bid_amount "
                                 "(или tender_id, company_stir, bid_price_uzs)")
    for flag in ("is_winner", "is_reserve", "is_disqualified"):  # пропуск флага = «нет»
        if flag in bids.columns:
            bids[flag] = bids[flag].where(bids[flag].notna(), False)
    try:
        from bidrig.scoring import score_bids
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, f"Ядро bidrig недоступно: {e}") from e
    model_path = artifacts_dir() / "model.joblib"
    try:
        result = score_bids(bids, tenders_df, companies_df, model_path=str(model_path))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Ошибка скоринга: {type(e).__name__}: {e}") from e
    result = result.sort_values("risk_score", ascending=False, na_position="last")
    items = []
    for r in records(result):
        r["top_reasons"] = _reasons(r.get("top_reasons"))
        items.append(r)
    lvl = result["risk_level"].fillna(INSUFFICIENT).value_counts().to_dict() if "risk_level" in result.columns else {}
    return clean({"n_tenders": len(result), "by_level": lvl, "items": items})


@app.get("/", include_in_schema=False)
def root():
    s = load_store()
    return {"service": "UzBrias API", "docs": "/docs", "status": "ok" if s.ok else "no_artifacts",
            "source": s.source}

from app.agent_api import router as agent_router  # noqa: E402 — LLM-агент инспектора (/agent/*)

app.include_router(agent_router)
