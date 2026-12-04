"""«Анализ файла»: инспектор загружает Word (.docx), Excel (.xlsx) или CSV с заявками — UzBrias сам находит
таблицу, распознаёт колонки (рус / узб / англ), считает 18 проверок по закону и ML-сигнал модели ставок
и возвращает балл 0–100 с причинами по каждому лоту. База и очередь проверки при этом не меняются.

Минимум в таблице: участник (ИНН/СТИР или название) и цена предложения. Колонка лота необязательна:
если её нет, вся таблица считается одним лотом.
"""

from __future__ import annotations

import io
import re
import threading
import time
from pathlib import Path
from typing import Any

import pandas as pd

from app.data import ROOT

MAX_MB = 50
MAX_ROWS = 200_000
ML_MIN_RELIABLE = 3        # как в основной системе: ML входит в балл, если тройка встречалась в ≥ 3 лотах

# --------------------------------------------------------------------------------------------- колонки
# Ключ — колонка, которую понимает скоринг (bidrig.uzbrias.score_upload); значения — названия в файлах.
SYNONYMS: dict[str, list[str]] = {
    "tender_id": ["tender_id", "tender id", "tender", "lot", "lot id", "lot_id", "lot number", "lot_number", "lot no",
                  "лот", "номер лота", "№ лота", "лот №", "id лота", "тендер", "номер тендера", "закупка",
                  "номер закупки", "lot raqami", "tender raqami", "xarid raqami"],
    "company_stir": ["company_stir", "bidder_id", "company_id", "stir", "inn", "tin", "инн", "стир", "инн участника",
                     "стир участника", "id участника", "ид участника", "ishtirokchi stir", "stir raqami", "inn raqami"],
    "company_name": ["company_name", "bidder_name", "bidder", "company", "participant", "supplier", "участник",
                     "наименование участника", "компания", "фирма", "организация", "поставщик", "подрядчик",
                     "наименование", "ishtirokchi", "kompaniya", "firma", "tashkilot", "yetkazib beruvchi",
                     "ishtirokchi nomi"],
    "bid_price_uzs": ["bid_price_uzs", "bid_amount", "bid", "bid price", "price", "amount", "offer", "ставка",
                      "цена", "цена предложения", "предложение", "сумма", "сумма предложения", "ценовое предложение",
                      "taklif", "narx", "taklif narxi", "taklif summasi", "summa", "narxi"],
    "is_winner": ["is_winner", "winner", "победитель", "выиграл", "g'olib", "golib", "g'olib bo'lgan"],
    "is_reserve": ["is_reserve", "reserve", "резерв", "резервный", "zaxira"],
    "is_disqualified": ["is_disqualified", "disqualified", "отклонен", "дисквалифицирован",
                        "rad etilgan", "chetlatilgan"],
    "submitted_at": ["submitted_at", "submitted", "время подачи", "дата подачи", "дата и время подачи",
                     "yuborilgan vaqt", "topshirilgan vaqt"],
    "total_score": ["total_score", "балл заявки", "итоговый балл", "umumiy ball"],
    # поля лота
    "starting_price_uzs": ["starting_price_uzs", "starting price", "start price", "стартовая цена", "начальная цена",
                           "начальная стоимость", "boshlang'ich narx", "boshlang'ich narxi"],
    "title": ["title", "subject", "название", "наименование лота", "предмет", "предмет закупки", "lot nomi",
              "nomi", "xarid predmeti"],
    "customer_name": ["customer_name", "customer", "buyer", "заказчик", "buyurtmachi"],
    "customer_stir": ["customer_stir", "инн заказчика", "стир заказчика", "buyurtmachi stir"],
    "region": ["region", "регион", "область", "hudud", "viloyat"],
    "category": ["category", "категория", "turkum", "toifa"],
    "published_date": ["published_date", "дата публикации", "опубликовано", "e'lon qilingan sana", "e'lon sanasi"],
    "bid_deadline": ["bid_deadline", "deadline", "срок подачи", "окончание приема",
                     "muddat", "qabul tugashi"],
}
TENDER_FIELDS = ("starting_price_uzs", "title", "customer_name", "customer_stir", "region", "category",
                 "published_date", "bid_deadline")
NUMERIC = ("bid_price_uzs", "starting_price_uzs", "total_score")
FLAGS = ("is_winner", "is_reserve", "is_disqualified")
TRUE_WORDS = {"1", "1 0", "true", "yes", "y", "да", "+", "ha", "x", "✓", "✔", "победитель", "g'olib", "winner"}


def _norm(text: Any) -> str:
    s = str(text or "").strip().lower()
    s = re.sub(r"[‘’ʻʼ`´]", "'", s)
    s = s.replace("ё", "е").replace("_", " ")
    s = re.sub(r"[\s.:;,()\[\]]+", " ", s)
    return s.strip()


_LOOKUP = {_norm(v): k for k, vs in SYNONYMS.items() for v in vs}


def match_column(header: Any) -> str | None:
    """Название колонки из файла → поле скоринга: точное совпадение, затем по вхождению (самое длинное)."""
    h = _norm(header)
    if not h:
        return None
    if h in _LOOKUP:
        return _LOOKUP[h]
    hits = [(len(v), k) for v, k in _LOOKUP.items() if len(v) >= 3 and re.search(rf"(^| ){re.escape(v)}( |$)", h)]
    return max(hits)[1] if hits else None


# --------------------------------------------------------------------------------------------- чтение файлов

class FileError(ValueError):
    """Файл не удалось прочитать или в нём нет таблицы заявок; текст — для инспектора."""


def _grids_csv(raw: bytes) -> list[tuple[str, pd.DataFrame]]:
    for enc in ("utf-8-sig", "cp1251"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileError("Не удалось определить кодировку CSV (нужна UTF-8 или Windows-1251)")
    try:
        df = pd.read_csv(io.StringIO(text), sep=None, engine="python", header=None, dtype=str,
                         skip_blank_lines=True, nrows=MAX_ROWS + 20)
    except Exception as e:  # noqa: BLE001
        raise FileError(f"CSV не читается: {e}") from e
    return [("CSV", df)]


def _grids_excel(raw: bytes) -> list[tuple[str, pd.DataFrame]]:
    try:
        sheets = pd.read_excel(io.BytesIO(raw), sheet_name=None, header=None, dtype=str, engine="openpyxl",
                               nrows=MAX_ROWS + 20)
    except Exception as e:  # noqa: BLE001
        raise FileError(f"Excel не читается: {type(e).__name__}") from e
    return [(f"Лист «{name}»", df) for name, df in sheets.items()]


def _grids_docx(raw: bytes) -> list[tuple[str, pd.DataFrame]]:
    from docx import Document
    try:
        doc = Document(io.BytesIO(raw))
    except Exception as e:  # noqa: BLE001
        raise FileError(f"Word не читается: {type(e).__name__}") from e
    out = []
    for i, table in enumerate(doc.tables, 1):
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if rows:
            width = max(len(r) for r in rows)
            out.append((f"Таблица {i}", pd.DataFrame([r + [""] * (width - len(r)) for r in rows], dtype=str)))
    if not out:
        raise FileError("В документе Word нет таблиц: заявки должны быть оформлены таблицей")
    return out


def read_grids(filename: str, raw: bytes) -> tuple[str, list[tuple[str, pd.DataFrame]]]:
    ext = Path(filename or "").suffix.lower()
    if ext in (".csv", ".txt", ".tsv"):
        return "CSV", _grids_csv(raw)
    if ext in (".xlsx", ".xlsm"):
        return "Excel", _grids_excel(raw)
    if ext == ".docx":
        return "Word", _grids_docx(raw)
    if ext in (".xls", ".doc"):
        raise FileError(f"Старый формат {ext}: сохраните файл как {ext}x (Файл → Сохранить как)")
    raise FileError("Поддерживаются Word (.docx), Excel (.xlsx) и CSV")


def _header_row(grid: pd.DataFrame) -> tuple[int, dict[int, str]]:
    """Строка заголовка среди первых 15: та, где распознано больше всего колонок."""
    best, best_map = -1, {}
    for i in range(min(15, len(grid))):
        mapping, used = {}, set()
        for j, cell in enumerate(grid.iloc[i].tolist()):
            field = match_column(cell)
            if field and field not in used:
                mapping[j] = field
                used.add(field)
        if len(mapping) > len(best_map):
            best, best_map = i, mapping
    return best, best_map


def _number(x: Any) -> float | None:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    s = re.sub(r"[^\d,.\-]", "", str(x).replace("\xa0", "").replace(" ", ""))
    if not s or s in "-.,":
        return None
    if "," in s and "." in s:   # 1,234.50 или 1.234,50
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif "," in s:              # 1234,5 — дробь; 1,234,000 — разряды
        s = s.replace(",", "") if s.count(",") > 1 or len(s.split(",")[-1]) == 3 else s.replace(",", ".")
    elif s.count(".") > 1:      # 1.234.000 — разряды
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _flag(x: Any) -> bool:
    return _norm(x) in TRUE_WORDS


def extract(filename: str, raw: bytes) -> dict:
    """Находит в файле таблицу заявок. Возвращает {kind, tables, bids, tenders, warnings}.
    warnings — коды для интерфейса: no_lot, no_stir, skipped_rows (n), few_bidders (n)."""
    kind, grids = read_grids(filename, raw)
    tables, frames, warnings = [], [], []
    for name, grid in grids:
        grid = grid.dropna(how="all").dropna(axis=1, how="all").fillna("").reset_index(drop=True)
        grid.columns = range(grid.shape[1])
        if grid.empty:
            continue
        row, mapping = _header_row(grid)
        fields = set(mapping.values())
        is_bids = bool(fields & {"company_stir", "company_name"}) and "bid_price_uzs" in fields
        tables.append({"name": name, "rows": int(max(len(grid) - row - 1, 0)),
                       "role": "bids" if is_bids else "skipped",
                       "columns": {str(grid.iat[row, j]).strip(): f for j, f in mapping.items()} if row >= 0 else {}})
        if not is_bids:
            continue
        body = grid.iloc[row + 1:, list(mapping)].copy()
        body.columns = [mapping[j] for j in mapping]
        frames.append(body)
    if not frames:
        raise FileError("Не найдена таблица заявок: нужны колонки «участник» (ИНН/СТИР или название) и "
                        "«цена предложения». Пример заголовков: Лот | ИНН | Участник | Цена предложения")
    b = pd.concat(frames, ignore_index=True).astype(object)

    if "tender_id" not in b or b["tender_id"].astype(str).str.strip().eq("").all():
        b["tender_id"] = "LOT-1"
        warnings.append({"code": "no_lot"})  # все заявки — один лот LOT-1
    # объединённые ячейки Word/Excel: номер лота стоит только в первой строке лота
    b["tender_id"] = b["tender_id"].astype(str).str.strip().replace("", pd.NA).ffill().fillna("LOT-1")
    if "company_stir" not in b:
        b["company_stir"] = b["company_name"]
        warnings.append({"code": "no_stir"})  # участники различаются по названию
    b["company_stir"] = b["company_stir"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    if "company_name" not in b:
        b["company_name"] = b["company_stir"]
    for col in NUMERIC:
        if col in b:
            b[col] = pd.to_numeric(b[col].map(_number), errors="coerce")
    bad = b["bid_price_uzs"].isna() | b["company_stir"].isin(["", "nan"])
    if bad.any():
        warnings.append({"code": "skipped_rows", "n": int(bad.sum())})  # итоги, пустые строки
        b = b[~bad]
    if b.empty:
        raise FileError("В таблице заявок нет строк с участником и ценой")
    if len(b) > MAX_ROWS:
        raise FileError(f"Слишком много строк: {len(b)} (максимум {MAX_ROWS})")
    for col in FLAGS:
        b[col] = b[col].map(_flag) if col in b else False
    if "submitted_at" in b:
        s = b["submitted_at"].astype(str).str.strip()
        iso = s.str.match(r"^\d{4}-\d{2}-\d{2}")   # ISO — как есть; иначе 31.12.2024 14:05 — день первым
        ts = pd.Series(pd.NaT, index=s.index, dtype="datetime64[ns]")
        if iso.any():
            ts[iso] = pd.to_datetime(s[iso], errors="coerce", utc=True).dt.tz_localize(None)
        if (~iso).any():
            ts[~iso] = pd.to_datetime(s[~iso], errors="coerce", dayfirst=True, format="mixed")
        b["submitted_at"] = [t.strftime("%Y-%m-%dT%H:%M:%S") if pd.notna(t) else None for t in ts]

    tcols = [c for c in TENDER_FIELDS if c in b]
    tenders = b.groupby("tender_id", sort=False)[tcols].first().reset_index() if tcols else None
    bids = b.drop(columns=tcols).reset_index(drop=True)
    sizes = bids.groupby("tender_id").company_stir.nunique()
    if (sizes < 3).any():
        warnings.append({"code": "few_bidders", "n": int((sizes < 3).sum())})  # ML нужны ≥ 3 ставки
    return {"kind": kind, "tables": tables, "bids": bids, "tenders": tenders, "warnings": warnings}


# --------------------------------------------------------------------------------------------- ML-модель

_MODEL: dict[str, Any] = {"model": None, "error": None, "seconds": None}
_MODEL_LOCK = threading.Lock()


def benchmark_dir() -> Path:
    return ROOT / "data/Uzbek_BRIAS_Data/data/raw/benchmark"


def ml_model():
    """Модель ставок (градиентный бустинг на картелях Швейцарии, Японии и Италии) — та же, что в пайплайне.
    Обучается один раз (~5–10 с) и хранится в памяти; при старте API — в фоне (warm_model)."""
    with _MODEL_LOCK:
        if _MODEL["model"] is None and _MODEL["error"] is None:
            bench = benchmark_dir()
            if not bench.exists():
                _MODEL["error"] = "Нет обучающих данных модели ставок (data/Uzbek_BRIAS_Data/data/raw/benchmark)"
            else:
                from bidrig import benchmark
                from bidrig.synth import DEFAULT_SEED
                t0 = time.perf_counter()
                d = benchmark.load_benchmark(bench)
                _MODEL["model"] = benchmark.boosting(DEFAULT_SEED).fit(d[benchmark.FEATURES], d.cartelperiod)
                _MODEL["seconds"] = round(time.perf_counter() - t0, 1)
        return _MODEL["model"]


def warm_model() -> None:
    try:
        ml_model()
    except Exception as e:  # noqa: BLE001 — анализ без ML всё равно работает
        _MODEL["error"] = f"{type(e).__name__}: {e}"


# --------------------------------------------------------------------------------------------- анализ

def analyze(filename: str, raw: bytes) -> dict:
    from bidrig import ml_signal, rules
    from bidrig.uzbrias import score_upload

    t0 = time.perf_counter()
    ex = extract(filename, raw)
    bids, tenders = ex["bids"], ex["tenders"]
    scored = score_upload(bids.copy(), tenders.copy() if tenders is not None else None)

    try:
        model = ml_model()
    except Exception as e:  # noqa: BLE001
        model, _MODEL["error"] = None, f"{type(e).__name__}: {e}"
    # min_lots=1: сигнал считается и для одиночного лота, но в балл входит только надёжный (тройка в ≥ 3 лотах)
    signals = ml_signal.lot_signals(bids, model, min_lots=1) if model is not None else {}

    meta = tenders.set_index("tender_id").to_dict("index") if tenders is not None else {}
    n_bidders = bids.groupby("tender_id").company_stir.nunique().to_dict()
    names = dict(zip(bids.company_stir, bids.company_name))
    items = []
    for r in scored:
        tid = str(r["tender_id"])
        sig = signals.get(tid)
        reliable = bool(sig and sig["n_lots"] >= ML_MIN_RELIABLE)
        final, _, ml_part = rules.combine(r["score_during"], r["score_after"], sig["score"] if reliable else None)
        m = meta.get(tid, {})
        items.append({
            "tender_id": tid, "title": m.get("title"), "customer_name": m.get("customer_name"),
            "n_bidders": int(n_bidders.get(tid, 0)),
            "risk_score": final, "risk_level": rules.level(final),
            "rules_score": max(r["score_during"] or 0, r["score_after"] or 0),
            "ml_score": round(float(sig["score"]), 3) if sig else None, "ml_points": ml_part,
            "ml_in_score": reliable, "ml_lots": sig["n_lots"] if sig else 0,
            "ml_members": [str(names.get(x, x)) for x in sig["members"]] if sig else [],
            "ml_top": [{"name": s["name"], "contribution": round(float(s["contribution"]), 3)}
                       for s in (sig["top_shap"] if sig else [])[:3]],
            "checks_computed": sum(c["status"] != "na" for c in r["checks"]), "checks_total": len(r["checks"]),
            "reasons": [{"id": c["id"], "title_ru": c["title_ru"], "title_uz": c["title_uz"], "points": c["points"],
                         "max": c["max"], "reason": c["reason"], "law": c["law"]}
                        for c in r["checks"] if c["status"] == "fired"],
        })
    items.sort(key=lambda x: (-x["risk_score"], -(x["ml_score"] or 0)))
    return {
        "file": {"name": filename, "kind": ex["kind"], "tables": ex["tables"]},
        "warnings": ex["warnings"],
        "n_lots": len(items), "n_bids": int(len(bids)), "n_companies": int(bids.company_stir.nunique()),
        "by_level": {lv: sum(i["risk_level"] == lv for i in items) for lv, _ in rules.LEVELS},
        "ml": {"available": model is not None, "note": _MODEL["error"],
               "lots_with_signal": len(signals), "lots_in_score": sum(i["ml_in_score"] for i in items),
               "min_lots_in_score": ML_MIN_RELIABLE, "points": rules.ML_POINTS},
        "seconds": round(time.perf_counter() - t0, 2),
        "items": items,
    }
