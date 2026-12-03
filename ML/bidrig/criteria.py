"""Scoring criteria for all tenders: which checks run, their points and their thresholds.

The defaults are the ones in bidrig.rules (the presentation's scale). An inspector can change them in the web
app (page «Критерии», API /criteria); the changes are saved as criteria.json next to the artifacts and every lot
is scored again. The pipeline reads the same file, so rebuilding the artifacts keeps the settings.

    {"version": 1, "updated_at": "...",
     "checks": {"A1": {"enabled": true, "points": 8}, ...},     # only what differs from the default is needed
     "params": {"A1_MAX_BIDDERS": 2, "MIN_WORKING_DAYS.tender": 12, ...}}

apply() always starts from the defaults, so a missing or empty file means the default scale.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import tempfile
from pathlib import Path

from . import rules

FILE = "criteria.json"
VERSION = 1


@dataclasses.dataclass(frozen=True)
class Param:
    key: str            # rules attribute, or "MIN_WORKING_DAYS.<method>"
    check: str
    kind: str           # int | float | share (a fraction, shown in % by the web app)
    lo: float
    hi: float
    unit_ru: str
    unit_uz: str
    label_ru: str
    label_uz: str


PARAMS = [
    Param("A1_MAX_BIDDERS", "A1", "int", 1, 20, "участн.", "iştirokçi",
          "Срабатывает, если участников не больше", "Iştirokçilar soni kópi bilan"),
    Param("MIN_WORKING_DAYS.tender", "A3", "int", 1, 90, "раб. дн.", "iş kuni",
          "Минимальный срок подачи: конкурс", "Eng kam muddat: tender"),
    Param("MIN_WORKING_DAYS.selection", "A3", "int", 1, 90, "раб. дн.", "iş kuni",
          "Минимальный срок подачи: отбор", "Eng kam muddat: tanlov"),
    Param("MIN_WORKING_DAYS.auction", "A3", "int", 1, 90, "раб. дн.", "iş kuni",
          "Минимальный срок подачи: аукцион", "Eng kam muddat: auksion"),
    Param("MIN_WORKING_DAYS.construction", "A3", "int", 1, 90, "раб. дн.", "iş kuni",
          "Минимальный срок подачи: стройка (tender.mc.uz)", "Eng kam muddat: quriliş (tender.mc.uz)"),
    Param("C6_SIMHASH_BITS", "C6", "int", 0, 32, "бит", "bit",
          "Тексты документов похожи, если SimHash отличается не больше чем на", "Matnlar óxşaş: SimHash farqi kópi bilan"),
    Param("B4_MARKUP", "B4", "float", 1, 10, "×", "×",
          "Стартовая цена не меньше рыночной ×", "Boşlanğiç narx bozor narxidan kamida ×"),
    Param("C7_MINUTES", "C7", "float", 0.1, 1440, "мин", "daqiqa",
          "Заявки поданы с разницей не больше", "Takliflar orasidagi farq kópi bilan"),
    Param("D1_YOUNG", "D1", "int", 1, 120, "мес.", "oy",
          "Фирма моложе (половина баллов)", "Firma yoshi bundan kam (ballning yarmi)"),
    Param("D1_NEW", "D1", "int", 1, 120, "мес.", "oy",
          "Фирма моложе и с крупным уставным фондом (все баллы)", "Firma yoshi bundan kam va ustav fondi katta (tóliq ball)"),
    Param("D1_CAPITAL_SHARE", "D1", "share", 0.01, 10, "% стартовой цены", "% boşlanğiç narx",
          "Крупный уставный фонд: не меньше", "Katta ustav fondi: kamida"),
    Param("D5_SHARE", "D5", "share", 0.05, 1, "% объёма", "% hajm",
          "Доля победителя в закупках заказчика больше", "Ğolibning buyurtmaçi xaridlaridagi uluşi"),
    Param("D5_DAYS", "D5", "int", 30, 1825, "дн.", "kun",
          "Окно для доли победителя", "Ğolib uluşi uçun davr"),
    Param("D5_MIN_LOTS", "D5", "int", 1, 100, "лотов", "lot",
          "Минимум лотов заказчика в окне", "Davrda buyurtmaçining eng kam lotlari"),
    Param("D7_DAYS", "D7", "int", 30, 1825, "дн.", "kun",
          "Нагрузка фирмы: договоры за последние", "Firma yuki: oxirgi şartnomalar"),
    Param("D8_DAYS", "D8", "int", 30, 3650, "дн.", "kun",
          "Окно истории фирмы", "Firma tarixi davri"),
    Param("D8_HIGH", "D8", "float", 1, 100, "балл", "ball",
          "Средний прежний балл для всех баллов", "Tóliq ball uçun órtaça oldingi ball"),
    Param("D8_LOW", "D8", "float", 1, 100, "балл", "ball",
          "Средний прежний балл для половины баллов", "Ballning yarmi uçun órtaça oldingi ball"),
    Param("B3_RISE", "B3", "share", 0.01, 10, "%", "%",
          "Цена договора выросла после подписания больше чем на", "Imzodan keyin şartnoma narxi oşişi"),
    Param("B5_MIN_AGREEMENTS", "B5", "int", 1, 50, "допсогл.", "kelişuv",
          "Число допсоглашений не меньше", "Qóşimça kelişuvlar soni kamida"),
    Param("C8_MIN_CONTACTS", "C8", "int", 1, 1000, "контактов", "aloqa",
          "Звонков и сообщений между участниками не меньше", "Iştirokçilar orasida qónğiroq va xabarlar kamida"),
]
PARAM_BY_KEY = {p.key: p for p in PARAMS}
MAX_POINTS = 100


def _get(key):
    if key.startswith("MIN_WORKING_DAYS."):
        return rules.MIN_WORKING_DAYS[key.split(".", 1)[1]]
    return getattr(rules, key)


def _set(key, value):
    if key.startswith("MIN_WORKING_DAYS."):
        rules.MIN_WORKING_DAYS[key.split(".", 1)[1]] = value
    else:
        setattr(rules, key, value)


DEFAULT_PARAMS = {p.key: _get(p.key) for p in PARAMS}


class CriteriaError(ValueError):
    """Settings that cannot be applied; the message is shown to the inspector (Russian)."""


def _number(p: Param, v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        try:
            v = float(str(v).replace(",", "."))
        except ValueError:
            raise CriteriaError(f"{p.label_ru}: нужно число") from None
    if v != v or not p.lo <= v <= p.hi:
        lo, hi = (p.lo, p.hi) if p.kind != "share" else (100 * p.lo, 100 * p.hi)
        raise CriteriaError(f"{p.label_ru}: допустимо от {lo:g} до {hi:g}")
    if p.kind == "int":
        if v != int(v):
            raise CriteriaError(f"{p.label_ru}: нужно целое число")
        return int(v)
    return round(float(v), 4)


def validate(cfg: dict | None) -> dict:
    """Normalized settings (only what differs from the defaults is kept). Raises CriteriaError."""
    cfg = cfg or {}
    if not isinstance(cfg, dict):
        raise CriteriaError("Ожидается объект с полями checks и params")
    checks, params = {}, {}
    for cid, row in (cfg.get("checks") or {}).items():
        base = rules.DEFAULT_CHECKS.get(str(cid).upper())
        if base is None:
            raise CriteriaError(f"Неизвестная проверка {cid}")
        row = row or {}
        enabled = row.get("enabled", True)
        if not isinstance(enabled, bool):
            raise CriteriaError(f"{base.id}: enabled — true или false")
        points = row.get("points", base.points)
        if isinstance(points, bool) or not isinstance(points, (int, float)) or points != int(points) \
                or not 1 <= points <= MAX_POINTS:
            raise CriteriaError(f"{base.id}: баллы — целое число от 1 до {MAX_POINTS}")
        out = {}
        if not enabled:
            out["enabled"] = False
        if int(points) != base.points:
            out["points"] = int(points)
        if out:
            checks[base.id] = out
    for key, v in (cfg.get("params") or {}).items():
        p = PARAM_BY_KEY.get(key)
        if p is None:
            raise CriteriaError(f"Неизвестный порог {key}")
        v = _number(p, v)
        if v != DEFAULT_PARAMS[key]:
            params[key] = v
    merged = {**DEFAULT_PARAMS, **params}
    if merged["D1_NEW"] > merged["D1_YOUNG"]:
        raise CriteriaError("D1: срок для всех баллов не может быть больше срока для половины баллов")
    if merged["D8_LOW"] > merged["D8_HIGH"]:
        raise CriteriaError("D8: порог для половины баллов не может быть выше порога для всех баллов")
    return {"version": VERSION, "checks": checks, "params": params}


def _titles(cid):
    """Titles that carry a threshold, written from its current value (the defaults give the original titles)."""
    if cid == "A1":
        n = rules.A1_MAX_BIDDERS
        return f"Ishtirokchilar soni minimal ({n} ta)", f"Минимум участников ({n})"
    if cid == "B3":
        x = f"{100 * rules.B3_RISE:g}"
        return f"Imzodan keyin narx >{x}% oshgan", f"Цена выросла >{x}% после подписания"
    if cid == "B5":
        n = rules.B5_MIN_AGREEMENTS
        return (f"{n}+ qo‘shimcha kelishuv yoki muddat uzaytirilgan",
                f"{n}+ доп. соглашени{'е' if n == 1 else 'я'} или продление срока")
    return None


def apply(cfg: dict | None = None) -> dict:
    """Put the settings into bidrig.rules (from the defaults: no settings = the default scale)."""
    cfg = validate(cfg)
    for key, v in DEFAULT_PARAMS.items():
        _set(key, cfg["params"].get(key, v))
    for cid, base in rules.DEFAULT_CHECKS.items():
        row = cfg["checks"].get(cid, {})
        c = dataclasses.replace(base, enabled=row.get("enabled", True), points=row.get("points", base.points))
        t = _titles(cid)
        rules.CHECKS[cid] = dataclasses.replace(c, title_uz=t[0], title_ru=t[1]) if t else c
    rules.refresh()
    return cfg


def reset() -> dict:
    return apply(None)


def path(art) -> Path:
    return Path(art) / FILE


def load(art) -> dict:
    """Saved settings of an artifacts folder ({} = the defaults). A broken file is reported, never ignored."""
    p = path(art)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8")) or {}
    except json.JSONDecodeError as e:
        raise CriteriaError(f"{p}: файл настроек повреждён ({e})") from None


def apply_from(art) -> dict:
    return apply(load(art))


def save(art, cfg: dict) -> dict:
    """Validated settings -> criteria.json (atomic). Empty settings remove the file (back to the defaults)."""
    cfg = validate(cfg)
    p = path(art)
    if not cfg["checks"] and not cfg["params"]:
        p.unlink(missing_ok=True)
        return cfg
    cfg["updated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".criteria-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    return cfg


def snapshot() -> dict:
    """The settings now in effect: what the artifacts were scored with (metrics.json) and what the API shows."""
    checks = {c.id: {"enabled": c.enabled, "points": c.points} for c in rules.CHECKS.values()}
    return {"checks": checks, "params": {p.key: _get(p.key) for p in PARAMS},
            "totals": {ph: sum(c.points for c in rules.PHASE_CHECKS[ph]) for ph in rules.PHASE_CHECKS}}


def describe(saved: dict | None = None) -> dict:
    """Everything the editor needs: each check with its default and current state, the thresholds with limits."""
    params_by_check: dict[str, list] = {}
    for p in PARAMS:
        params_by_check.setdefault(p.check, []).append({
            "key": p.key, "kind": p.kind, "min": p.lo, "max": p.hi, "value": _get(p.key),
            "default": DEFAULT_PARAMS[p.key], "unit": {"ru": p.unit_ru, "uz": p.unit_uz},
            "label": {"ru": p.label_ru, "uz": p.label_uz}})
    checks = []
    for cid, base in rules.DEFAULT_CHECKS.items():
        c = rules.CHECKS[cid]
        checks.append({"id": cid, "group": cid[0], "phase": c.phase, "title": {"ru": c.title_ru, "uz": c.title_uz},
                       "law": c.law, "enabled": c.enabled, "points": c.points, "default_points": base.points,
                       "params": params_by_check.get(cid, [])})
    totals = {ph: {"points": sum(c.points for c in rules.PHASE_CHECKS[ph]), "n_checks": len(rules.PHASE_CHECKS[ph]),
                   "n_total": sum(1 for c in rules.DEFAULT_CHECKS.values() if c.phase == ph)}
              for ph in (rules.DURING, rules.AFTER)}
    saved = saved or {}
    return {"checks": checks, "totals": totals, "max_points": MAX_POINTS, "target": 100,
            "customized": bool(saved.get("checks") or saved.get("params")), "updated_at": saved.get("updated_at")}
