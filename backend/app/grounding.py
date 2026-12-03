"""Автопроверка фактов в ответе чата.

В ответе ищутся суммы от 10 000 (в том числе «7 790 000»), 9-значные ИНН и номера лотов. Каждое значение должно
встречаться в результатах инструментов, в вопросе или в системном промпте. Сумма или разность двух известных чисел
тоже считается подтверждённой; годы 2000–2100 не проверяются. Отключение — BIDRIG_GROUNDING=0.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Iterable

LOT_RE = re.compile(r"\b[A-Z]{1,4}-\d{1,7}\b", re.I)      # SYN-000748, MC-293439, T-5
# число с разделителями разрядов (пробел, неразрывный пробел, запятая, точка, апостроф) или 5+ цифр подряд
NUM_RE = re.compile(r"(?<![\w.,])(\d{1,3}(?:[   ,.'’]\d{3})+|\d{5,})(?:[.,]\d+)?(?![\d])")
MIN_AMOUNT = 10_000


def enabled() -> bool:
    return os.environ.get("BIDRIG_GROUNDING", "1").strip().lower() not in ("0", "false", "no", "off")


def _to_int(token: str) -> int | None:
    digits = re.sub(r"\D", "", token)
    return int(digits) if digits else None


def extract(text: str) -> tuple[set[str], list[tuple[str, int]]]:
    """Номера лотов (в верхнем регистре) и числа ≥ 10 000 как (как написано, значение)."""
    text = text or ""
    lots = {m.group(0).upper() for m in LOT_RE.finditer(text)}
    rest = LOT_RE.sub(" ", text)
    nums = []
    for m in NUM_RE.finditer(rest):
        v = _to_int(m.group(1))
        if v is None or v < MIN_AMOUNT or 2000 <= v <= 2100:
            continue
        nums.append((m.group(0).strip(), v))
    return lots, nums


def _walk(x: Any, out_nums: set[int], out_text: list[str]) -> None:
    if isinstance(x, dict):
        for k, v in x.items():
            out_text.append(str(k))
            _walk(v, out_nums, out_text)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _walk(v, out_nums, out_text)
    elif isinstance(x, bool) or x is None:
        return
    elif isinstance(x, (int, float)):
        out_nums.add(int(round(x)))
        if float(x) != int(x):
            out_nums.add(int(x))
    else:
        out_text.append(str(x))


def known(sources: Iterable[Any]) -> tuple[set[str], set[int]]:
    """Все номера лотов и целые числа из результатов инструментов, вопроса и промпта."""
    nums: set[int] = set()
    texts: list[str] = []
    for s in sources:
        if isinstance(s, str):
            texts.append(s)
        else:
            _walk(s, nums, texts)
    blob = "\n".join(texts)
    lots, found = extract(blob)
    nums |= {v for _, v in found}
    # 9-значные ИНН и номера внутри строк без разделителей
    nums |= {int(m) for m in re.findall(r"\d{5,}", LOT_RE.sub(" ", blob))}
    return lots, nums


def _derived(v: int, nums: set[int]) -> bool:
    """v = a + b или v = a − b для известных a, b (сумма и разность двух чисел)."""
    if v in nums:
        return True
    for a in nums:
        if a >= MIN_AMOUNT and ((v - a) in nums or (a - v) in nums or (v + a) in nums):
            return True
    return False


def check(answer: str, sources: Iterable[Any]) -> list[str]:
    """Значения из ответа, которых нет в источниках (как они написаны в ответе)."""
    if not enabled() or not answer:
        return []
    lots_known, nums = known(sources)
    lots, found = extract(answer)
    bad = [x for x in sorted(lots) if x not in lots_known]
    seen = set(bad)
    for raw, v in found:
        if not _derived(v, nums) and raw not in seen:
            bad.append(raw)
            seen.add(raw)
    return bad


def warning(unverified: list[str], lang: str = "ru") -> str:
    if not unverified:
        return ""
    vals = ", ".join(unverified[:10])
    if lang == "uz":
        return f"⚠️ Avtotekshiruv: bu qiymatlar ma’lumotlarda topilmadi: {vals}. Qayta tekshiring."
    return f"⚠️ Автопроверка: эти значения не найдены в данных: {vals}. Перепроверьте."


def dumps(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)
