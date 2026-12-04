"""Классификатор намерений шаблонного режима чата: TF-IDF (символьные n-граммы 2–5) + LogisticRegression.

Номера лотов, ИНН и годы перед классификацией заменяются метками, а сами значения достаются регулярными
выражениями (`extract`). Модель обучается на app/intents/train.csv при первом вопросе (меньше секунды); если есть
ML/artifacts/intent_model.joblib, берётся он.
"""

from __future__ import annotations

import csv
import logging
import re
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "ML" / "artifacts" / "intent_model.joblib"
INTENTS = ("explain_lot", "lot_participants", "company_profile", "company_pairs", "top_pairs_customer",
           "search_lots", "stats", "methodology", "law", "unknown")
MIN_CONFIDENCE = 0.5
log = logging.getLogger("uzbrias.intents")

# SYN-000748 (синтетика), MC-293439 (площадка), любой латинский префикс: T-5 и т. п.
LOT_RE = re.compile(r"\b(?:SYN|MC)[-\s]?\d{3,}\b|\b[A-Z]{1,4}-\d{1,7}\b", re.I)
LOT_WORD_RE = re.compile(r"(?:лот[а-я]*|lot[a-z‘']*)\s*(?:№|n|#)?\s*(\d{4,})", re.I)
INN_RE = re.compile(r"(?<!\d)\d{9}(?!\d)")
YEAR_RE = re.compile(r"\b(20[2-3]\d)\b")
CYR = re.compile(r"[а-яё]", re.I)


# новая узбекская латиница (ş ç ó ğ) → привычная (sh ch o‘ g‘), чтобы классификатор понимал обе
_NEW_LATIN = str.maketrans({"ş": "sh", "ç": "ch", "ó": "o‘", "ğ": "g‘", "Ş": "Sh", "Ç": "Ch", "Ó": "O‘", "Ğ": "G‘"})


def normalize(text: str) -> str:
    t = LOT_RE.sub(" LOTID ", (text or "").translate(_NEW_LATIN))
    t = INN_RE.sub(" INNID ", t)
    t = YEAR_RE.sub(" YEAR ", t)
    return re.sub(r"\s+", " ", t.replace("’", "‘").replace("'", "‘").replace("`", "‘")).strip().lower()


def normalize_many(texts):
    return [normalize(t) for t in texts]


def make_pipeline():
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline as mk
    from sklearn.preprocessing import FunctionTransformer
    from sklearn.feature_extraction.text import TfidfVectorizer
    return mk(FunctionTransformer(normalize_many),
              TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), sublinear_tf=True, min_df=1),
              LogisticRegression(C=10, max_iter=3000, class_weight="balanced"))


def read_csv(path: Path) -> tuple[list[str], list[str]]:
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [r["text"] for r in rows], [r["intent"] for r in rows]


_MODEL = None
_LOCK = threading.Lock()


def model():
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            if MODEL_PATH.exists():
                import joblib
                try:
                    _MODEL = joblib.load(MODEL_PATH)
                except Exception as e:  # noqa: BLE001 — несовместимая версия: переобучаем
                    log.warning("Не удалось загрузить %s: %s", MODEL_PATH, e)
            if _MODEL is None:
                x, y = read_csv(HERE / "train.csv")
                _MODEL = make_pipeline().fit(x, y)
        return _MODEL


def loaded() -> bool:
    return _MODEL is not None or MODEL_PATH.exists() or (HERE / "train.csv").exists()


def classify(text: str) -> tuple[str, float]:
    """(намерение, уверенность). При уверенности < 0,5 — unknown."""
    m = model()
    proba = m.predict_proba([text])[0]
    i = int(proba.argmax())
    intent, conf = str(m.classes_[i]), float(proba[i])
    return (intent if conf >= MIN_CONFIDENCE else "unknown"), conf


# --------------------------------------------------------------------------------------- параметры

def lang_of(text: str) -> str:
    """ru, если в вопросе кириллица; иначе узбекский (латиница)."""
    if re.search(r"[ўқғҳЎҚҒҲ]", text or ""):   # узбекская кириллица
        return "uz"
    letters = re.findall(r"[^\W\d_]", text or "")
    cyr = sum(bool(CYR.match(c)) for c in letters)
    return "ru" if letters and cyr / len(letters) > 0.3 else "uz"


REGIONS = [  # (шаблон в вопросе, подстрока в столбце region)
    (r"ташкентск|toshkent\s+viloyat", "Ташкентская"),
    (r"город\w*\s+ташкент|г\.\s*ташкент|ташкент[еа]?\b|toshkent\s+shahr|toshkent\b", "город Ташкент"),
    (r"самарканд|samarqand", "Самарканд"), (r"ферган|farg‘?ona|fargona", "Ферган"),
    (r"бухар|buxoro", "Бухар"), (r"каракалпак|qoraqalpog", "Каракалпак"), (r"андижан|andijon", "Андижан"),
    (r"хорезм|xorazm", "Хорезм"), (r"кашкадар|qashqadaryo", "Кашкадар"), (r"навои|navoiy", "Навои"),
    (r"наманган|namangan", "Наманган"), (r"сурхандар|surxondaryo", "Сурхандар"), (r"сырдар|sirdaryo", "Сырдар"),
    (r"джизак|jizzax", "Джизак"),
]
LEVELS = [(r"срочн|shoshilinch", "urgent"), (r"высок|yuqori", "high"), (r"средн\w+\s+(уров|риск)|o‘rta\s+daraja", "medium"),
          (r"низк|past\s+daraja", "low")]


def extract(text: str, customers: list[str] | None = None) -> dict:
    """Номер лота, ИНН, регион, год, число участников, уровень и заказчик — регулярными выражениями."""
    t = (text or "").translate(_NEW_LATIN).replace("’", "‘").replace("'", "‘")
    low = t.lower()
    lots = [re.sub(r"[-\s]", "-", m.group(0).upper()) for m in LOT_RE.finditer(t)]
    lots += [m.group(1) for m in LOT_WORD_RE.finditer(t)]
    out: dict = {"lots": lots, "inns": INN_RE.findall(LOT_RE.sub(" ", t)), "lang": lang_of(text)}
    region = next((sub for pat, sub in REGIONS if re.search(pat, low)), None)
    if region:
        out["region"] = region
    years = YEAR_RE.findall(t)
    if years:
        out["date_from"], out["date_to"] = min(years), max(years)
    m = re.search(r"(\d+)\s*(?:участник|ta\s+ishtirokchi|ishtirokchi)", low)
    if m:
        out["bidders"] = int(m.group(1))
    elif re.search(r"одн\w+\s+участник|bitta\s+ishtirokchi", low):
        out["bidders"] = 1
    lvl = next((v for pat, v in LEVELS if re.search(pat, low)), None)
    if lvl:
        out["level"] = lvl
    for c in customers or []:
        if c and c.lower().replace("’", "‘") in low:
            out["customer"] = c
            break
    return out
