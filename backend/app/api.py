"""REST API UzBrias: очередь проверки закупок, группы участников, охват данных, методика, онлайн-скоринг.

Источник по умолчанию — синтетический демо-набор (``artifacts_synthetic``); открытые данные — ``BIDRIG_SOURCE=real``.
Запуск: ``uvicorn app.api:app --reload`` (документация — http://127.0.0.1:8000/docs).
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import io
import json
import os
import tempfile
import threading
import time
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from app import methodology as method
from app.check_details import check_details
from app.explain import explain_lot
from app.report import lot_report_html
from app.report_docx import company_report_docx, lot_report_docx
from bidrig import criteria, ml_signal, privacy, rules, uzbrias
from app.data import INSUFFICIENT, artifacts_dir, clean, data_dir, first_url, load_store, records, strip_urls

TAGS = [
    {"name": "Служебное", "description": "Состояние сервиса, охват данных, методика и метрики моделей."},
    {"name": "Тендеры", "description": "Балл приоритета проверки по лотам и объяснения."},
    {"name": "Компании", "description": "Профили участников торгов."},
    {"name": "Группы", "description": "Пары и тройки компаний — кандидаты для проверки на сговор."},
    {"name": "Скоринг", "description": "Оценка новых книг заявок."},
    {"name": "Данные", "description": "Загрузка новых данных в базу: проверка, слияние, пересчёт."},
    {"name": "Критерии", "description": "Какие проверки считаются, их баллы и пороги — для всех лотов сразу."},
]

app = FastAPI(
    title="UzBrias API — выявление сговора на торгах",
    description=(
        "API системы раннего предупреждения о сговоре на государственных закупках (bid rigging).\n\n"
        "Меток сговора по Узбекистану нет, поэтому балл 0..100 и уровень (низкий / средний / высокий / срочно) — "
        "**очередь проверки, а не вероятность и не доказательство**. Балл = 18 проверок по закону (`bidrig/rules.py`) "
        "+ ML-сигнал модели ставок. Каждый сигнал сопровождается ссылкой на протокол или карточку лота."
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
                    "score_during", "score_after", "checks_during", "checks_after", "computed_during",
                    "computed_after", "ml_score", "ml_points", "rules_points"]
LEVEL_ORDER = [name for name, _ in rules.LEVELS]
HIDDEN_LABELS = ["is_collusive", "cartel_id"]  # метки синтетики не отдаём наружу как «признаки»
START_TOL = 0.01  # сум: ставка считается равной стартовой цене


def _store():
    s = load_store()
    if not s.ok:
        raise HTTPException(503, f"Артефакты не найдены в {artifacts_dir()}. Запустите python -m bidrig.pipeline")
    return s


# Готовые JSON-ответы тяжёлых эндпоинтов (/groups, /groups/graph: ~1–1,5 с сборки и сотни КБ).
# Ответ зависит только от загруженных артефактов и параметров, поэтому хранится, пока не сменится Store
# (load_store создаёт новый Store, когда файлы артефактов меняются).
_MEMO: dict[tuple, tuple[Any, bytes]] = {}
_MEMO_MAX = 64


def _memo_json(s, key: tuple, build) -> Response:
    hit = _MEMO.get(key)
    if hit is None or hit[0] is not s:
        if len(_MEMO) >= _MEMO_MAX:
            _MEMO.clear()
        body = json.dumps(clean(build()), ensure_ascii=False, separators=(",", ":"), allow_nan=False,
                          default=str).encode("utf-8")
        hit = _MEMO[key] = (s, body)
    return Response(content=hit[1], media_type="application/json")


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
    generated_at: str | None = Field(None, description="Когда пайплайн собрал артефакты")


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
    risk_score: float | None = Field(None, description="Итоговый балл 0..100: правила + ML-сигнал (bidrig.rules.combine)")
    risk_level: str = Field(description="urgent / high / medium / low по порогам bidrig.rules.LEVELS; "
                                        "insufficient_data — не посчитана ни одна проверка")
    top_reasons: list[str] = Field(default_factory=list, description="Сработавшие проверки текстом")
    score_during: float | None = Field(None, description="Балл 1: во время тендера, 0..100 (14 проверок, вместе 100)")
    score_after: float | None = Field(None, description="Балл 2: после тендера, 0..100 (4 проверки, вместе 100)")
    checks_during: str | None = Field(None, description="Сработавшие проверки балла 1 «ID:баллы;…», например «A1:8;C7:6»")
    checks_after: str | None = Field(None, description="Сработавшие проверки балла 2, например «B5:15»")
    computed_during: int | None = Field(None, description="Сколько из 14 проверок удалось посчитать")
    computed_after: int | None = Field(None, description="Сколько из 4 проверок удалось посчитать")
    ml_score: float | None = Field(None, description="ML-сигнал 0..1 (модель ставок); null — не посчитан")
    ml_points: float | None = Field(None, description="Вклад ML в итоговый балл")
    rules_points: float | None = Field(None, description="Вклад правил в итоговый балл")


class TenderList(BaseModel):
    total: int = Field(description="Всего лотов, подходящих под фильтр")
    items: list[TenderShort]
    hidden_insufficient: int = Field(0, description="Сколько лотов insufficient_data скрыто фильтром по умолчанию")
    levels: dict[str, int] = Field(default_factory=dict, description="Число лотов каждого уровня под фильтром")


class ScoreRequest(BaseModel):
    bids: list[dict[str, Any]] = Field(
        description=("Заявки: tender_id, bidder_id (или company_stir), bid_amount (или bid_price_uzs), is_winner; "
                     "для реальных данных также is_reserve, is_disqualified"),
        json_schema_extra={"example": [
            {"tender_id": "SYN-001335", "bidder_id": "917665995", "bid_amount": 2_093_693_000, "is_winner": True,
             "is_reserve": False, "is_disqualified": False, "submitted_at": "2026-08-11 13:10:27"},
            {"tender_id": "SYN-001335", "bidder_id": "964535352", "bid_amount": 2_148_000_000, "is_winner": False,
             "is_reserve": True, "is_disqualified": False, "submitted_at": "2026-08-11 13:13:06"},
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
                  source=s.source if s.ok else None, n_scored=len(s.scored) if s.ok else None,
                  generated_at=((s.metrics or {}).get("uzbekistan") or {}).get("generated_at") if s.ok else None)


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
        for name, vals in models.items():
            rows.append({**base, "method": name, "method_ru": METHOD_NAMES.get(name, name), **(vals or {})})
    return rows


@app.get("/metrics", tags=["Служебное"], summary="Метрики бенчмарка",
         description=("Содержимое metrics.json. Для реальных данных дополнительно: `benchmark_by_country` — "
                      "leave-one-country-out по странам Mendeley (Швейцария, Япония, Италия), "
                      "`group_kfold_by_country` — проверка на новых фирмах внутри страны, "
                      "`uzbekistan` — секция «меток нет». Для интерфейса используйте `/methodology`."))
def metrics():
    m = dict(_store().metrics)
    if "leave_one_country_out" in m:
        m["benchmark_by_country"] = _country_rows(m.get("leave_one_country_out"))
        m["group_kfold_by_country"] = _country_rows(m.get("group_kfold"))
        uz = dict(m.get("uzbekistan") or {})
        uz.setdefault("labels_available", False)
        uz.setdefault("note", "На узбекских данных меток сговора нет. Балл задаёт очередь проверки.")
        m["uzbekistan"] = uz
    return clean(m)


@app.get("/coverage", tags=["Служебное"], summary="Охват данных",
         description=("Сколько лотов, заявок и фирм в подключённом наборе (по умолчанию синтетический "
                      "data/synthetic), какие из 18 проверок посчитаны и сколько раз сработали."))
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


def _filter_tenders(s, level, region, category, customer, date_from, date_to, min_price, max_price, min_score,
                    include_insufficient, q):
    df = s.tenders
    hidden = 0
    levels = [x for x in (level or "").split(",") if x]
    if levels:
        df = df[df["risk_level"].isin(levels)]
    elif not include_insufficient:
        hidden = int((df["risk_level"] == INSUFFICIENT).sum())
        df = df[df["risk_level"] != INSUFFICIENT]
    if region and "region" in df.columns:
        df = df[df["region"] == region]
    if category and "category" in df.columns:
        df = df[df["category"] == category]
    if customer:
        mask = pd.Series(False, index=df.index)
        for col in ("customer_stir", "customer_name", "procuring_entity"):
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(customer, case=False, na=False, regex=False)
        df = df[mask]
    date_col = "award_date" if "award_date" in df.columns else "published_date"
    if date_from and date_col in df.columns:
        df = df[df[date_col] >= pd.Timestamp(date_from)]
    if date_to and date_col in df.columns:
        df = df[df[date_col] < pd.Timestamp(date_to) + pd.Timedelta(days=1)]
    if "starting_price_uzs" in df.columns:
        if min_price is not None:
            df = df[df["starting_price_uzs"] >= min_price]
        if max_price is not None:
            df = df[df["starting_price_uzs"] <= max_price]
    if min_score is not None:
        df = df[df["risk_score"] >= min_score]
    if q:
        q = q.strip()
        mask = pd.Series(False, index=df.index)
        for col in ("tender_id", "lot_number", "title", "customer_name", "procuring_entity", "customer_stir",
                    "winner_stir", "winner_id"):
            if col in df.columns:
                mask |= df[col].astype(str).str.contains(q, case=False, na=False, regex=False)
        if s.bids is not None and q.isdigit() and len(q) >= 5:   # ИНН любого участника лота
            ids = set(s.bids.loc[s.bids["bidder_id"].astype(str).str.contains(q, regex=False), "tender_id"])
            mask |= df["tender_id"].isin(ids)
        df = df[mask]
    return df, hidden


SORTS = {"score": ["risk_score", "score_during"], "price": ["starting_price_uzs"], "date": ["award_date"]}


def _sort(df, sort, order):
    cols = [c for c in SORTS.get(sort, SORTS["score"]) if c in df.columns]
    return df.sort_values(cols, ascending=order == "asc", na_position="last", kind="stable") if cols else df


def _tender_items(s, page):
    items = []
    for r in records(page[[c for c in TENDER_LIST_COLS if c in page.columns]]):
        r["top_reasons"] = _reasons(r.get("top_reasons"))
        if r.get("winner_id"):
            r["winner_name"] = s.company_name(r["winner_id"])
        items.append(r)
    return items


FILTER_DOC = {
    "level": "Уровни через запятую: urgent,high,medium,low,insufficient_data",
    "customer": "Заказчик: ИНН или часть названия",
    "date_from": "Дата итогов с (YYYY-MM-DD)", "date_to": "Дата итогов по (YYYY-MM-DD)",
    "min_price": "Стартовая цена от, сум", "max_price": "Стартовая цена до, сум",
}


@app.get("/tenders", response_model=TenderList, tags=["Тендеры"], summary="Очередь лотов с баллом",
         description=("Лоты по убыванию итогового балла с фильтрами и поиском по номеру лота и ИНН (заказчика, "
                      "победителя, любого участника). Лоты без данных (`insufficient_data`) по умолчанию скрыты."))
def tenders(
    level: str | None = Query(None, description=FILTER_DOC["level"]),
    risk_level: str | None = Query(None, description="Устаревший синоним level"),
    region: str | None = Query(None, description="Регион (точное совпадение)"),
    category: str | None = Query(None, description="Категория (точное совпадение)"),
    customer: str | None = Query(None, description=FILTER_DOC["customer"]),
    date_from: str | None = Query(None, description=FILTER_DOC["date_from"]),
    date_to: str | None = Query(None, description=FILTER_DOC["date_to"]),
    min_price: float | None = Query(None, ge=0, description=FILTER_DOC["min_price"]),
    max_price: float | None = Query(None, ge=0, description=FILTER_DOC["max_price"]),
    min_score: float | None = Query(None, ge=0, le=100, description="Минимальный балл 0..100"),
    include_insufficient: bool = Query(False, description="Показать лоты без данных (insufficient_data)"),
    q: str | None = Query(None, description="Номер лота, ИНН, название или заказчик"),
    sort: Literal["score", "price", "date"] = Query("score", description="Сортировка"),
    order: Literal["desc", "asc"] = Query("desc", description="Порядок"),
    limit: int = Query(100, ge=1, le=10_000, description="Максимум записей"),
    offset: int = Query(0, ge=0, description="Смещение для постраничного вывода"),
):
    s = _store()
    df, hidden = _filter_tenders(s, level or risk_level, region, category, customer, date_from, date_to, min_price,
                                 max_price, min_score, include_insufficient, q)
    df = _sort(df, sort, order)
    levels = {str(k): int(v) for k, v in df["risk_level"].value_counts().items()}
    return {"total": len(df), "items": _tender_items(s, df.iloc[offset: offset + limit]),
            "hidden_insufficient": hidden, "levels": levels}


EXPORT_COLS = ["tender_id", "lot_number", "title", "customer_name", "customer_stir", "region", "category",
               "award_date", "starting_price_uzs", "winning_price_uzs", "winner_stir", "n_bidders", "risk_score",
               "risk_level", "score_during", "score_after", "ml_score", "checks_during", "checks_after", "source_url"]


@app.get("/tenders/export.csv", tags=["Тендеры"], summary="Экспорт очереди в CSV",
         description="Те же фильтры, что у `/tenders`, все строки. Разделитель `;`, UTF-8 с BOM (открывается в Excel).")
def tenders_export(
    level: str | None = Query(None, description=FILTER_DOC["level"]),
    region: str | None = Query(None), category: str | None = Query(None),
    customer: str | None = Query(None, description=FILTER_DOC["customer"]),
    date_from: str | None = Query(None), date_to: str | None = Query(None),
    min_price: float | None = Query(None, ge=0), max_price: float | None = Query(None, ge=0),
    include_insufficient: bool = Query(False), q: str | None = Query(None),
    sort: Literal["score", "price", "date"] = Query("score"), order: Literal["desc", "asc"] = Query("desc"),
):
    s = _store()
    df, _ = _filter_tenders(s, level, region, category, customer, date_from, date_to, min_price, max_price, None,
                            include_insufficient, q)
    df = _sort(df, sort, order)
    out = df[[c for c in EXPORT_COLS if c in df.columns]].copy()
    if "award_date" in out:
        out["award_date"] = out["award_date"].dt.strftime("%Y-%m-%d")
    body = "﻿" + out.to_csv(index=False, sep=";", decimal=",")
    return Response(body, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="uzbrias-queue.csv"'})


@app.get("/tenders/facets", tags=["Тендеры"], summary="Значения для фильтров",
         description="Регионы, категории, уровни и диапазоны цены и дат по всем лотам.")
def tenders_facets():
    t = _store().tenders

    def uniq(col):
        return sorted(str(x) for x in t[col].dropna().unique()) if col in t.columns else []

    dates = t["award_date"].dropna() if "award_date" in t.columns else pd.Series(dtype="datetime64[ns]")
    price = t["starting_price_uzs"].dropna() if "starting_price_uzs" in t.columns else pd.Series(dtype=float)
    return clean({"regions": uniq("region"), "categories": uniq("category"),
                  "levels": [x for x in [*LEVEL_ORDER, INSUFFICIENT] if (t["risk_level"] == x).any()],
                  "date_range": [f"{dates.min():%Y-%m-%d}", f"{dates.max():%Y-%m-%d}"] if len(dates) else None,
                  "price_range": [float(price.min()), float(price.max())] if len(price) else None})


@app.get("/overview", tags=["Служебное"], summary="Главная: показатели, распределение баллов, топ очереди",
         description=("Все числа главной страницы одним запросом: лотов оценено, в очереди (уровень средний и выше), "
                      "срочных, доля посчитанных проверок, распределение итогового балла по 10 интервалам, топ-10."))
def overview():
    s = _store()
    t = s.tenders
    scored = t[t["risk_level"] != INSUFFICIENT]
    levels = {k: int((scored["risk_level"] == k).sum()) for k in LEVEL_ORDER}
    bins = []
    for lo in range(0, 100, 10):
        hi = lo + 10
        sel = scored["risk_score"].between(lo, hi, inclusive="left" if hi < 100 else "both")
        bins.append({"from": lo, "to": hi, "count": int(sel.sum()), "level": rules.level(lo)})
    cov = method.coverage(s)
    queue = [k for k in LEVEL_ORDER if k != "low"]
    return clean({
        "n_lots": len(t), "n_scored": len(scored),
        "n_queue": int(scored["risk_level"].isin(queue).sum()), "queue_levels": queue,
        "n_urgent": levels.get("urgent", 0), "levels": levels,
        "checks_computed_share": cov["checks_computed_share"], "n_checks": cov["n_checks"],
        "generated_at": cov["generated_at"], "period": cov["period"], "dataset": cov["dataset"],
        "histogram": bins,
        "top": _tender_items(s, scored.head(10)),
    })


@app.get("/methodology", tags=["Служебное"], summary="Как работает UzBrias: шкала, модели, покрытие",
         description=("Единый источник для страницы методики: проверки и баллы из `bidrig/rules.py`, уровни, вес ML, "
                      "модели с данными обучения, способом проверки и метриками из `metrics.json`, покрытие данных и "
                      "ограничения. Отсутствующее число — `null` (не 0)."))
def methodology():
    return clean(method.build(_store()))


@app.get("/methodology/model-card.md", tags=["Служебное"], summary="Model card (Markdown)",
         response_class=PlainTextResponse)
def model_card():
    md = method.model_card_md(clean(method.build(_store())))
    return PlainTextResponse(md, media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="UzBrias_model_card.md"'})

# --- критерии: проверки, баллы и пороги для всех лотов ------------------------------------------------

_RESCORE = threading.Lock()


class CriteriaIn(BaseModel):
    checks: dict[str, dict[str, Any]] = Field(default_factory=dict,
                                              description="{ID: {enabled: bool, points: int}} — по каждой проверке")
    params: dict[str, float] = Field(default_factory=dict, description="{порог: значение}, ключи — из GET /criteria")


def criteria_editable() -> tuple[bool, str | None]:
    """Править можно везде, кроме публичного демо (UZBRIAS_PUBLIC_DEMO=1); UZBRIAS_CRITERIA_EDIT=0/1 — явно."""
    flag = os.environ.get("UZBRIAS_CRITERIA_EDIT", "").strip().lower()
    if flag in ("0", "false", "no"):
        return False, "Изменение критериев выключено (UZBRIAS_CRITERIA_EDIT=0)."
    if flag not in ("1", "true", "yes") and privacy.enabled():
        return False, "В публичном демо критерии только для просмотра."
    return True, None


def _criteria_out(s) -> dict:
    ok, why = criteria_editable()
    if not s.is_real:
        ok, why = False, "Старый формат артефактов: пересоберите их командой python -m bidrig.pipeline."
    saved = criteria.load(s.path) if s.ok else {}
    uz = (s.metrics or {}).get("uzbekistan") or {}
    return {**criteria.describe(saved), "editable": ok, "readonly_reason": why,
            "dataset": uz.get("dataset"), "scored_at": uz.get("generated_at"), "n_lots": len(s.tenders)}


@app.get("/criteria", tags=["Критерии"], summary="Критерии оценки: проверки, баллы, пороги",
         description=("Каждая проверка `bidrig/rules.py`: включена ли, баллы (сейчас и по умолчанию) и её пороги "
                      "с допустимыми значениями; сумма баллов по стадиям. Настройки действуют на все лоты."))
def get_criteria():
    return clean(_criteria_out(_store()))


def _apply_criteria(cfg: dict | None) -> dict:
    ok, why = criteria_editable()
    if not ok:
        raise HTTPException(403, why)
    s = _store()
    if not s.is_real:
        raise HTTPException(403, why or "Старый формат артефактов: пересоберите их командой python -m bidrig.pipeline.")
    try:
        criteria.validate(cfg)
    except criteria.CriteriaError as e:
        raise HTTPException(422, str(e)) from None
    if _IMPORT_LOCK.locked():   # загрузка данных подменяет всю папку артефактов: правка потерялась бы
        raise HTTPException(409, "Идёт загрузка данных — измените критерии после неё (GET /data/import/status).")
    if not _RESCORE.acquire(blocking=False):
        raise HTTPException(409, "Лоты уже пересчитываются с другими критериями — повторите через минуту.")
    art = s.path
    file = criteria.path(art)
    backup = file.read_bytes() if file.exists() else None
    before = dict(zip(s.tenders["tender_id"], s.tenders["risk_score"])) if "risk_score" in s.tenders else {}
    t0 = time.monotonic()
    try:
        criteria.save(art, cfg or {})
        try:
            uzbrias.rescore(art, data_dir())
        except Exception as e:  # noqa: BLE001 — вернуть прежние настройки, артефакты не тронуты
            if backup is None:
                file.unlink(missing_ok=True)
            else:
                file.write_bytes(backup)
            criteria.apply_from(art)
            raise HTTPException(500, f"Пересчёт не удался, прежние критерии сохранены: {e}") from None
    finally:
        _RESCORE.release()
    s2 = _store()
    after = dict(zip(s2.tenders["tender_id"], s2.tenders["risk_score"])) if "risk_score" in s2.tenders else {}
    changed = sum(1 for k, v in after.items() if not (pd.isna(v) and pd.isna(before.get(k))) and v != before.get(k))
    levels = s2.tenders["risk_level"].value_counts().to_dict() if "risk_level" in s2.tenders else {}
    return clean({**_criteria_out(s2), "rescored": {"n_lots": len(s2.tenders), "changed": changed, "levels": levels,
                                                    "seconds": round(time.monotonic() - t0, 1)}})


@app.put("/criteria", tags=["Критерии"], summary="Сохранить критерии и пересчитать все лоты",
         description=("Тело — полный набор настроек (`checks`, `params`); то, чего нет, берётся по умолчанию. "
                      "Настройки сохраняются в `criteria.json` рядом с артефактами, затем все лоты пересчитываются "
                      "(ML-сигнал не переобучается). 403 — правка выключена, 409 — пересчёт уже идёт, "
                      "422 — недопустимое значение."))
def put_criteria(body: CriteriaIn):
    return _apply_criteria(body.model_dump())


@app.delete("/criteria", tags=["Критерии"], summary="Вернуть критерии по умолчанию и пересчитать все лоты")
def reset_criteria():
    return _apply_criteria(None)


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
        "score_during": t.get("score_during"),
        "score_after": t.get("score_after"),
        "checks": s.checks.get(str(tender_id), []),
        "final": _final(t),
        "ml": _ml(s, str(t.get("tender_id", tender_id))),
        "coverage": _lot_coverage(s.checks.get(str(t.get("tender_id", tender_id)), [])),
    })


def _final(t: dict) -> dict:
    lvl = t.get("risk_level")
    names = rules.LEVEL_NAMES.get(lvl)
    return {"score": t.get("risk_score"), "level": lvl,
            "level_name": {"ru": names[0], "uz": names[1]} if names else None,
            "rules_points": t.get("rules_points"), "ml_points": t.get("ml_points"), "ml_max": rules.ML_POINTS,
            "rules_score": max(t.get("score_during") or 0, t.get("score_after") or 0),
            "ml_min_lots": ml_signal.ML_MIN_LOTS}


def _ml(s, tid: str) -> dict | None:
    sig = s.ml.get(tid)
    if not sig:
        return None
    return {**sig, "member_names": [s.company_name(m) for m in sig.get("members", [])],
            "criteria": ml_signal.ml_criteria(sig, rules.ML_POINTS, (s.metrics or {}).get("feature_reference"))}


def _lot_coverage(checks: list[dict]) -> dict:
    """«Посчитано N из M»: проверки rules.py, и чего не хватает с причиной и нужным источником."""
    missing = [{"id": c["id"], "why": c.get("why"), "source": c.get("source"),
                "source_name": method.SOURCES.get(c.get("source")),
                "title": {"ru": rules.CHECKS[c["id"]].title_ru, "uz": rules.CHECKS[c["id"]].title_uz}}
               for c in checks if c.get("status") == "na" and c["id"] in rules.CHECKS]
    return {"computed": len(checks) - len(missing), "total": method.n_enabled(), "missing": missing}


@app.get("/tenders/{tender_id}/checks/{check_id}", tags=["Тендеры"], summary="Проверка лота: полные данные",
         description=("Исходные записи за одной проверкой: звонки и переписка участников (ответ оператора), файлы заявок, "
                      "время подачи, допсоглашения, субподряды и т. д. Подписи на `uz` и `ru`, значения отформатированы; "
                      "ячейки `{v, hl}` с `hl=true` — то, что дало срабатывание."))
def tender_check(tender_id: str, check_id: str):
    d = check_details(_store(), tender_id, check_id)
    if d is None:
        raise HTTPException(404, f"Проверка {check_id} лота {tender_id} не найдена")
    return clean(d)


@app.get("/tenders/{tender_id}/explain", tags=["Тендеры"], summary="Объяснение лота (по шаблону)",
         description=("Текст из сработавших проверок `bidrig/rules.py`: ID, баллы, причина, статья закона и ссылка "
                      "на протокол. Разделы «Коротко / Почему / Что проверить / Ограничения», на русском (`ru`) "
                      "и узбекском (`uz`). Языковая модель не используется."))
def tender_explain(tender_id: str):
    s = _store()
    t = s.tender(tender_id)
    if t is None:
        raise HTTPException(404, f"Лот {tender_id} не найден")
    tid = str(t.get("tender_id", tender_id))
    return clean(explain_lot(tid, s.checks.get(tid, []), t.get("score_during"), t.get("score_after"),
                             _url(t), final=_final(t), ml=_ml(s, tid)))



@app.get("/tenders/{tender_id}/report.html", tags=["Тендеры"], summary="Справка по лоту (HTML для скачивания)",
         response_class=HTMLResponse,
         description=("Самостоятельный HTML-документ: итоговый балл и его состав, сработавшие критерии закона (баллы, "
                      "причина, статья), критерии модели ставок с баллами и пояснением, непосчитанные проверки, "
                      "участники, что проверить и ограничения. Печатается в PDF из браузера. `lang` — ru или uz."))
def tender_report(tender_id: str, lang: Literal["ru", "uz"] = Query("ru", description="Язык справки")):
    d = tender(tender_id)
    ex = tender_explain(tender_id)
    gen = ((_store().metrics or {}).get("uzbekistan") or {}).get("generated_at")
    tid = d["tender"].get("lot_number") or d["tender"].get("tender_id") or tender_id
    name = f"UzBrias_{'spravka' if lang == 'ru' else 'malumotnoma'}_{tid}.html"
    return HTMLResponse(lot_report_html(d, ex, lang, gen),
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@app.get("/tenders/{tender_id}/report.docx", tags=["Тендеры"], summary="Справка по лоту (Word, служебный документ)",
         response_class=Response,
         description=("Справка в формате Word (.docx) по форме служебного документа: гриф, наименование органа, "
                      "место для регистрационного номера и даты, заголовок «СПРАВКА», разделы с таблицами, блок "
                      "подписей, нумерация страниц. Содержание то же, что у report.html. `lang` — ru или uz."))
def tender_report_docx(tender_id: str, lang: Literal["ru", "uz"] = Query("ru", description="Язык справки")):
    d = tender(tender_id)
    ex = tender_explain(tender_id)
    gen = ((_store().metrics or {}).get("uzbekistan") or {}).get("generated_at")
    tid = d["tender"].get("lot_number") or d["tender"].get("tender_id") or tender_id
    name = f"UzBrias_{'spravka' if lang == 'ru' else 'malumotnoma'}_{tid}.docx"
    return Response(lot_report_docx(d, ex, lang, gen), media_type=DOCX_MIME,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


def _url(t: dict) -> str | None:
    """Ссылка на протокол или карточку лота; пустые значения (NaN из CSV) -> None."""
    for k in ("protocol_url", "source_url"):
        v = t.get(k)
        if isinstance(v, str) and v.startswith("http"):
            return v
    return None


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



@app.get("/companies/{company_id}/report.docx", tags=["Компании"], summary="Справка по компании (Word)",
         response_class=Response,
         description=("Справка в формате Word (.docx) по форме служебного документа: итоги участия компании в "
                      "закупках, признаки сговора в её лотах, связи с другими участниками, заказчики, перечень "
                      "тендеров, что проверить. `lang` — ru или uz."))
def company_report(company_id: str, lang: Literal["ru", "uz"] = Query("ru", description="Язык справки")):
    s = _store()
    c = s.company(company_id)
    if c is None:
        raise HTTPException(404, f"Компания {company_id} не найдена")
    hist = s.company_history(company_id)
    history = clean(records(hist)) if not hist.empty else []
    groups = clean([_group_summary(s, g) for g in s.company_groups(company_id)])
    gen = ((s.metrics or {}).get("uzbekistan") or {}).get("generated_at")
    name = f"UzBrias_kompaniya_{'spravka' if lang == 'ru' else 'malumotnoma'}_{company_id}.docx"
    return Response(company_report_docx(clean(c), history, groups, lang, gen), media_type=DOCX_MIME,
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})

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

    def build():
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
        return [_group_out(s, g, rank) for rank, g in sel[offset: offset + limit]]

    return _memo_json(s, ("groups", min_score, include_zero, type, limit, offset), build)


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
    return _memo_json(s, ("graph", include_zero, type, limit), lambda: _graph(s, include_zero, type, limit))


def _graph(s, include_zero: bool, type: str | None, limit: int) -> dict:  # noqa: A002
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
    return {"groups": groups_out, "nodes": nodes, "edges": edges}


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
    from bidrig.uzbrias import score_upload
    try:
        result = score_upload(bids, tenders_df)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Ошибка скоринга: {type(e).__name__}: {e}") from e
    return clean({"n_tenders": len(result), "by_level": {}, "items": result})


# --- анализ файла (Word / Excel / CSV) -------------------------------------------------------

@app.post("/analyze/file", tags=["Скоринг"], summary="Анализ файла Word / Excel / CSV",
          description=(
              "Файл с заявками (поле `file`, multipart): Word (.docx, таблица), Excel (.xlsx, любой лист) или CSV. "
              "Колонки распознаются по названию на русском, узбекском или английском (лот, ИНН/СТИР, участник, "
              "цена предложения, победитель, время подачи…). По каждому лоту — 18 проверок по закону, ML-сигнал "
              "модели ставок и итоговый балл 0–100 с причинами. База и очередь проверки не меняются."
          ),
          openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
              "type": "object", "required": ["file"],
              "properties": {"file": {"type": "string", "format": "binary",
                                      "description": ".docx, .xlsx или .csv с таблицей заявок"}}}}}}})
async def analyze_file(request: Request):
    from starlette.concurrency import run_in_threadpool

    from app import file_analysis as fa
    if not request.headers.get("content-type", "").startswith("multipart/form-data"):
        raise HTTPException(422, "Нужен файл в поле 'file' (multipart/form-data)")
    form = await request.form()
    f = form.get("file")
    if f is None or isinstance(f, str):
        raise HTTPException(422, "Нужен файл в поле 'file'")
    raw = await f.read(fa.MAX_MB * 1024 * 1024 + 1)
    if len(raw) > fa.MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"Файл больше {fa.MAX_MB} МБ")
    try:
        # скоринг и ML синхронные и тяжёлые: в пуле потоков, чтобы не держать остальные запросы
        return clean(await run_in_threadpool(fa.analyze, f.filename or "", raw))
    except fa.FileError as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Ошибка анализа: {type(e).__name__}: {e}") from e


# --- приём данных в базу ------------------------------------------------------------------
# Файл принимается потоком на диск (без чтения целиком в память), проверка, слияние и пересчёт идут в фоне;
# по завершении API сам подхватывает новые артефакты (кэш Store привязан ко времени изменения файлов).

IMPORT_MAX_MB = int(os.environ.get("BIDRIG_IMPORT_MAX_MB", "4096"))
_IMPORT_LOCK = threading.Lock()
_IMPORT: dict[str, Any] = {"state": "idle"}


def _run_import(path: str, name: str, dry_run: bool):
    from bidrig.ingest import ingest

    def step(s):
        _IMPORT["step"] = s

    try:
        rep = ingest(path, data_dir(), name=name, dry_run=dry_run, rescore=not dry_run,
                     artifacts=artifacts_dir(), progress=step)
        _IMPORT.update(state="done" if rep.ok else "rejected", report=rep.as_dict())
        if rep.rescored:
            _MEMO.clear()
            _warm_groups()
    except Exception as e:  # noqa: BLE001 — отчёт об ошибке виден в /data/import/status
        _IMPORT.update(state="error", error=f"{type(e).__name__}: {e}")
    finally:
        _IMPORT["finished"] = pd.Timestamp.now().isoformat(timespec="seconds")
        _IMPORT.pop("step", None)
        try:
            os.remove(path)
        except OSError:
            pass
        _IMPORT_LOCK.release()


@app.post("/data/import", tags=["Данные"], status_code=202, summary="Загрузить данные в базу",
          description=(
              "Принимает новые данные: ZIP с CSV-таблицами или один CSV (имя файла = имя таблицы: tenders.csv, "
              "bids.csv, companies.csv …; схема — data/synthetic/README.md). Тело — multipart (поле `file`) или "
              "сам файл (`Content-Type: application/zip` / `text/csv`, имя в `?name=`). Файл пишется на диск "
              "потоком, размер до `BIDRIG_IMPORT_MAX_MB` (по умолчанию 4096 МБ).\n\n"
              "Дальше в фоне: проверка колонок, чисел и дат → добавление без дублей (строки с тем же ключом "
              "обновляются, книга заявок лота заменяется целиком) → копия прежних файлов в `.backup/` → полный "
              "пересчёт включённых проверок (с текущими критериями) и ML → подмена артефактов. При ошибках база не меняется. "
              "`dry_run=true` — только проверить. Ход и отчёт — `GET /data/import/status`. Если задан "
              "`BIDRIG_IMPORT_TOKEN`, нужен заголовок `X-Import-Token`."))
async def data_import(request: Request, dry_run: bool = Query(False, description="Только проверить, не менять базу"),
                      name: str | None = Query(None, description="Имя таблицы для сырого CSV, напр. bids.csv")):
    token = os.environ.get("BIDRIG_IMPORT_TOKEN")
    if token and request.headers.get("x-import-token") != token:
        raise HTTPException(401, "Нужен заголовок X-Import-Token")
    if _RESCORE.locked():
        raise HTTPException(409, "Идёт пересчёт с новыми критериями — загрузите данные после него.")
    if not _IMPORT_LOCK.acquire(blocking=False):
        raise HTTPException(409, "Уже идёт загрузка — дождитесь окончания (GET /data/import/status)")
    limit = IMPORT_MAX_MB * 2**20
    fd, path = tempfile.mkstemp(prefix="uzbrias-import-", suffix=".bin")
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            if request.headers.get("content-type", "").startswith("multipart/"):
                form = await request.form(max_part_size=limit)
                up = form.get("file")
                if up is None or isinstance(up, str):
                    raise HTTPException(422, "Нет файла в поле file")
                name = name or up.filename
                while chunk := await up.read(1 << 20):
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"Файл больше {IMPORT_MAX_MB} МБ")
                    out.write(chunk)
            else:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"Файл больше {IMPORT_MAX_MB} МБ")
                    out.write(chunk)
        if size == 0:
            raise HTTPException(422, "Пустой файл")
    except BaseException:
        _IMPORT_LOCK.release()
        os.remove(path)
        raise
    _IMPORT.clear()
    _IMPORT.update(state="running", step="read", file=name or "upload", size_mb=round(size / 2**20, 1),
                   dry_run=dry_run, started=pd.Timestamp.now().isoformat(timespec="seconds"))
    threading.Thread(target=_run_import, args=(path, name, dry_run), name="data-import", daemon=True).start()
    return dict(_IMPORT)


@app.get("/data/import/status", tags=["Данные"], summary="Ход и отчёт последней загрузки",
         description=("state: idle / running (step: read, validate, write, rescore) / done / rejected (ошибки в "
                      "данных, база не менялась) / error. report: по каждой таблице сколько пришло, добавлено, "
                      "обновлено, итого; ошибки и предупреждения; папка резервной копии."))
def data_import_status():
    return dict(_IMPORT)


@app.get("/", include_in_schema=False)
def root():
    s = load_store()
    return {"service": "UzBrias API", "docs": "/docs", "status": "ok" if s.ok else "no_artifacts",
            "source": s.source}



from app.agent import warmup as agent_warmup  # noqa: E402 — прогрев локальной модели при старте
from app.agent_api import router as agent_router  # noqa: E402 — чат инспектора на локальной модели (/agent/*)

app.include_router(agent_router)
_default_lifespan = app.router.lifespan_context


def _warm_groups():
    """Считает заранее ответы страницы «Группы» (те же параметры, что у веб-интерфейса): первый вход — без ожидания."""
    try:
        groups(min_score=None, include_zero=False, type=None, limit=1000, offset=0)
        groups_graph(include_zero=False, type=None, limit=1000)
    except Exception:  # noqa: BLE001 — нет артефактов: страница посчитает при первом запросе и покажет ошибку
        pass
    from app.file_analysis import warm_model
    warm_model()  # модель ставок для «Анализа файла» обучается в фоне: кнопка отвечает без ожидания


@asynccontextmanager
async def _lifespan(a):
    agent_warmup()          # модель загружается в память в фоне; запуск не ждёт и не падает, если её нет
    threading.Thread(target=_warm_groups, name="warm-groups", daemon=True).start()
    async with _default_lifespan(a) as state:
        yield state

app.router.lifespan_context = _lifespan
