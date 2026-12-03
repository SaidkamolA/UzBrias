"""Справка UzBrias по лоту: самостоятельный HTML-документ для скачивания и печати (ru / uz).

Собирается из тех же данных, что карточка лота (`GET /tenders/{id}`) и объяснение (`/explain`):
критерии по закону с баллами, причинами и статьями, критерии модели ставок с баллами и пояснением,
непосчитанные проверки, участники. Числа не пересчитываются — только форматируются.
"""
from __future__ import annotations

import datetime as dt
from html import escape
from typing import Any

T = {
    "ru": {
        "title": "Справка UzBrias по лоту {id}",
        "org": "Комитет по развитию конкуренции и защите прав потребителей Республики Узбекистан",
        "made": "Сформирована {date}. Данные расчёта от {gen}.",
        "disclaimer": "Балл — повод для проверки инспектором, а не доказательство сговора.",
        "lot": "Лот", "subject": "Предмет", "customer": "Заказчик", "region": "Регион", "start": "Стартовая цена",
        "win": "Цена победителя", "award": "Дата итогов", "protocol": "Протокол", "inn": "ИНН",
        "h_score": "1. Итоговый балл", "score": "Итоговый балл", "level": "Уровень",
        "rules_part": "Критерии по закону (больший из двух баллов: до подписания {d}, после {a})",
        "ml_part": "Модель ставок (ML), до {max} баллов", "ml_none": "не посчитана", "total": "Итого",
        "coverage": "Посчитано {n} из {m} проверок по закону.",
        "h_rules": "2. Критерии по закону, которые сработали",
        "id": "ID", "criterion": "Критерий", "points": "Баллы", "stage": "Стадия", "reason": "Причина",
        "law": "Основание", "none_fired": "Ни одна из посчитанных проверок не сработала.",
        "during": "до подписания", "after": "после подписания",
        "h_ml": "3. Критерии модели ставок (ML)",
        "ml_lead": ("Модель сравнивает ставки тройки участников ({members}) в их {n} совместных лотах с ценовым "
                    "разбросом со ставками доказанных картелей. Оценка модели {p}, вклад в балл {pts} из {max}."),
        "ml_absent": ("ML-сигнал не посчитан: у участников меньше {n} совместных лотов с разными ценами. "
                      "Балл — только по критериям закона."),
        "value": "Значение", "cartel": "У картелей", "honest": "Честные торги", "why": "Почему",
        "base": "Стартовая оценка модели (до учёта признаков этой тройки)",
        "other": "Остальные {n} признаков вместе",
        "ml_note": ("Баллы по критериям получены из вкладов TreeSHAP и в сумме дают баллы ML. «У картелей» и "
                    "«Честные торги» — медианы признака в обучающих данных (Швейцария, Япония, Италия)."),
        "h_missing": "4. Не посчитано из-за нехватки данных", "needs": "Нужные данные",
        "missing_note": "Непосчитанная проверка не означает отсутствия риска.",
        "h_bids": "5. Участники и ставки", "bidder": "Участник", "bid": "Ставка", "result": "Итог",
        "winner": "победитель", "participant": "участник", "disq": "отклонена", "reserve": "резерв",
        "h_todo": "6. Что проверить", "h_limits": "7. Ограничения",
        "sum": "сум", "no": "нет данных",
    },
    "uz": {
        "title": "{id} lot bo‘yicha UzBrias ma’lumotnomasi",
        "org": "O‘zbekiston Respublikasi Raqobatni rivojlantirish va iste’molchilar huquqlarini himoya qilish qo‘mitasi",
        "made": "Tuzilgan sana: {date}. Hisob sanasi: {gen}.",
        "disclaimer": "Ball — inspektor tekshiruvi uchun asos, til biriktirish isboti emas.",
        "lot": "Lot", "subject": "Predmet", "customer": "Buyurtmachi", "region": "Hudud", "start": "Boshlang‘ich narx",
        "win": "G‘olib narxi", "award": "Natija sanasi", "protocol": "Bayonnoma", "inn": "STIR",
        "h_score": "1. Yakuniy ball", "score": "Yakuniy ball", "level": "Daraja",
        "rules_part": "Qonun mezonlari (ikki balldan kattasi: imzolanguncha {d}, keyin {a})",
        "ml_part": "Takliflar modeli (ML), {max} ballgacha", "ml_none": "hisoblanmadi", "total": "Jami",
        "coverage": "Qonun bo‘yicha {m} ta tekshiruvdan {n} tasi hisoblandi.",
        "h_rules": "2. Ishlagan qonun mezonlari",
        "id": "ID", "criterion": "Mezon", "points": "Ball", "stage": "Bosqich", "reason": "Sabab",
        "law": "Asos", "none_fired": "Hisoblangan tekshiruvlarning birortasi ishlamadi.",
        "during": "imzolanguncha", "after": "imzolangandan keyin",
        "h_ml": "3. Takliflar modeli (ML) mezonlari",
        "ml_lead": ("Model ishtirokchilar uchligining ({members}) narxlari farq qiladigan {n} ta qo‘shma lotdagi "
                    "takliflarini isbotlangan kartellar takliflari bilan solishtiradi. Model bahosi {p}, ballga hissasi "
                    "{max} dan {pts}."),
        "ml_absent": ("ML signali hisoblanmadi: ishtirokchilarda turli narxli {n} tadan kam qo‘shma lot bor. "
                      "Ball faqat qonun mezonlaridan."),
        "value": "Qiymat", "cartel": "Kartellarda", "honest": "Halol savdolarda", "why": "Nega",
        "base": "Modelning boshlang‘ich bahosi (bu uchlik belgilarisiz)",
        "other": "Qolgan {n} ta belgi birgalikda",
        "ml_note": ("Mezonlar bo‘yicha ballar TreeSHAP hissalaridan olingan va jami ML ballini beradi. «Kartellarda» va "
                    "«Halol savdolarda» — o‘quv ma’lumotlaridagi (Shveytsariya, Yaponiya, Italiya) belgi medianalari."),
        "h_missing": "4. Ma’lumot yetishmagani uchun hisoblanmadi", "needs": "Kerakli ma’lumotlar",
        "missing_note": "Hisoblanmagan tekshiruv xavf yo‘q degani emas.",
        "h_bids": "5. Ishtirokchilar va takliflar", "bidder": "Ishtirokchi", "bid": "Taklif", "result": "Natija",
        "winner": "g‘olib", "participant": "ishtirokchi", "disq": "rad etilgan", "reserve": "zaxira",
        "h_todo": "6. Nimani tekshirish kerak", "h_limits": "7. Cheklovlar",
        "sum": "so‘m", "no": "ma’lumot yo‘q",
    },
}


def _n(x: Any, digits: int = 2) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return ""
    s = f"{v:,.{digits}f}".replace(",", " ").replace(".", ",")
    return s.rstrip("0").rstrip(",") if digits and "," in s else s


def _date(x: Any) -> str:
    if not x:
        return ""
    try:
        return dt.datetime.fromisoformat(str(x)[:19]).strftime("%d.%m.%Y")
    except ValueError:
        return str(x)


def _e(x: Any) -> str:
    return escape("" if x is None else str(x))


def lot_report_html(d: dict, ex: dict, lang: str = "ru", generated_at: str | None = None) -> str:
    """d — ответ GET /tenders/{id}, ex — ответ /explain."""
    t, tx = d["tender"], T[lang]
    no = tx["no"]
    f, ml, cov = d["final"], d.get("ml"), d["coverage"]
    tid = t.get("lot_number") or t.get("tender_id")
    title_key = "title_uz" if lang == "uz" else "title_ru"
    lvl = (f.get("level_name") or {}).get(lang, f.get("level") or no)
    money = lambda v: f"{_n(v, 0)} {tx['sum']}" if v is not None else no  # noqa: E731
    url = d.get("protocol_url") or d.get("source_url")

    facts = [
        (tx["lot"], tid), (tx["subject"], d.get("title")),
        (tx["customer"], f"{d.get('customer_name') or no}" + (f" ({tx['inn']} {t['customer_stir']})" if t.get("customer_stir") else "")),
        (tx["region"], t.get("region")), (tx["start"], money(d.get("starting_price_uzs"))),
        (tx["win"], money(t.get("winning_price_uzs"))), (tx["award"], _date(t.get("award_date")) or no),
    ]
    h = [f"""<!doctype html><html lang="{'uz-Latn' if lang == 'uz' else 'ru'}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(tx['title'].format(id=tid))}</title>
<style>
@page {{ size: A4; margin: 16mm 14mm; }}
body {{ font: 11pt/1.45 system-ui, 'Segoe UI', Arial, sans-serif; color: #14181f; max-width: 980px; margin: 24px auto; padding: 0 16px; }}
header {{ border-bottom: 3px solid #1b3a6b; padding-bottom: 10px; margin-bottom: 14px; }}
.org {{ font-size: 9.5pt; color: #525b6b; }} h1 {{ font-size: 17pt; margin: 4px 0; }}
h2 {{ font-size: 13pt; margin: 22px 0 8px; color: #1b3a6b; }}
.note {{ border-left: 4px solid #1b3a6b; background: #f4f6fa; padding: 6px 10px; font-size: 10pt; }}
table {{ width: 100%; border-collapse: collapse; font-size: 10pt; }} th, td {{ border: 1px solid #d9dee6; padding: 5px 7px; text-align: left; vertical-align: top; }}
th {{ background: #f3f5f8; }} td.r, th.r {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
dl {{ display: grid; grid-template-columns: 190px 1fr; gap: 3px 12px; margin: 0; }} dt {{ color: #525b6b; }}
.big {{ font-size: 22pt; font-weight: 700; }} .muted {{ color: #525b6b; font-size: 9.5pt; }} tr.sum td {{ font-weight: 700; }}
.pos {{ color: #a8431b; }} .neg {{ color: #1b3a6b; }}
</style></head><body>
<header><div class="org">{_e(tx['org'])}</div><h1>{_e(tx['title'].format(id=tid))}</h1>
<div class="muted">{_e(tx['made'].format(date=dt.datetime.now().strftime('%d.%m.%Y %H:%M'), gen=_date(generated_at) or no))}</div></header>
<p class="note">{_e(tx['disclaimer'])}</p>
<dl>{''.join(f'<dt>{_e(k)}</dt><dd>{_e(v or no)}</dd>' for k, v in facts)}"""
         + (f'<dt>{_e(tx["protocol"])}</dt><dd><a href="{_e(url)}">{_e(url)}</a></dd>' if url else "") + "</dl>"]

    # 1. итоговый балл
    k = _n(1 - f["ml_max"] / 100) if f.get("ml_points") is not None else "1"
    h.append(f"<h2>{_e(tx['h_score'])}</h2><p><span class='big'>{_n(f.get('score'), 1)} / 100</span> &nbsp; "
             f"{_e(tx['level'])}: <b>{_e(lvl)}</b></p><table><tbody>"
             f"<tr><td>{_e(tx['rules_part'].format(d=_n(d.get('score_during'), 0), a=_n(d.get('score_after'), 0)))}"
             f"{' × ' + k if f.get('ml_points') is not None else ''}</td>"
             f"<td class='r'>{_n(f.get('rules_points') if f.get('rules_points') is not None else f.get('rules_score'), 1)}</td></tr>"
             f"<tr><td>{_e(tx['ml_part'].format(max=f['ml_max']))}</td>"
             f"<td class='r'>{_n(f['ml_points'], 1) if f.get('ml_points') is not None else _e(tx['ml_none'])}</td></tr>"
             f"<tr class='sum'><td>{_e(tx['total'])}</td><td class='r'>{_n(f.get('score'), 1)}</td></tr></tbody></table>"
             f"<p class='muted'>{_e(tx['coverage'].format(n=cov['computed'], m=cov['total']))}</p>")

    # 2. критерии закона
    fired = sorted((c for c in d["checks"] if c.get("status") == "fired"), key=lambda c: -c.get("points", 0))
    h.append(f"<h2>{_e(tx['h_rules'])}</h2>")
    if fired:
        h.append(f"<table><thead><tr><th>{tx['id']}</th><th>{tx['criterion']}</th><th class='r'>{tx['points']}</th>"
                 f"<th>{tx['stage']}</th><th>{tx['reason']}</th><th>{tx['law']}</th></tr></thead><tbody>")
        for c in fired:
            h.append(f"<tr><td><b>{_e(c['id'])}</b></td><td>{_e(c.get(title_key))}</td>"
                     f"<td class='r'>{c['points']} / {c['max']}</td><td>{_e(tx[c['phase']])}</td>"
                     f"<td>{_e(c.get('reason'))}</td><td>{_e(c.get('law'))}</td></tr>")
        h.append("</tbody></table>")
    else:
        h.append(f"<p>{_e(tx['none_fired'])}</p>")

    # 3. критерии ML
    h.append(f"<h2>{_e(tx['h_ml'])}</h2>")
    crit = (ml or {}).get("criteria")
    if ml and crit:
        h.append("<p>" + _e(tx["ml_lead"].format(members=", ".join(ml.get("member_names") or ml["members"]), n=ml["n_lots"],
                                                p=_n(ml["score"]), pts=_n(crit["points"], 1), max=crit["points_max"])) + "</p>")
        h.append(f"<table><thead><tr><th>{tx['criterion']}</th><th class='r'>{tx['value']}</th><th class='r'>{tx['cartel']}</th>"
                 f"<th class='r'>{tx['honest']}</th><th class='r'>{tx['points']}</th><th>{tx['why']}</th></tr></thead><tbody>")
        h.append(f"<tr><td>{_e(tx['base'])}</td><td></td><td></td><td></td><td class='r'>{_n(crit['base_points'])}</td><td></td></tr>")
        for c in crit["criteria"]:
            cls = "pos" if c["points"] >= 0 else "neg"
            h.append(f"<tr><td>{_e(c['name'][lang])}</td><td class='r'>{_n(c['value'])}</td>"
                     f"<td class='r'>{_n(c['cartel_median'])}</td><td class='r'>{_n(c['competitive_median'])}</td>"
                     f"<td class='r {cls}'>{'+' if c['points'] >= 0 else '−'}{_n(abs(c['points']))}</td><td>{_e(c['why'][lang])}</td></tr>")
        h.append(f"<tr><td>{_e(tx['other'].format(n=crit['n_other_features']))}</td><td></td><td></td><td></td>"
                 f"<td class='r'>{'+' if crit['other_points'] >= 0 else '−'}{_n(abs(crit['other_points']))}</td><td></td></tr>")
        h.append(f"<tr class='sum'><td>{_e(tx['total'])}</td><td></td><td></td><td></td><td class='r'>{_n(crit['points'])}</td><td></td></tr>")
        h.append(f"</tbody></table><p class='muted'>{_e(tx['ml_note'])}</p>")
    else:
        h.append(f"<p>{_e(tx['ml_absent'].format(n=f.get('ml_min_lots', 3)))}</p>")

    # 4. не посчитано
    if cov["missing"]:
        h.append(f"<h2>{_e(tx['h_missing'])}</h2><table><thead><tr><th>{tx['id']}</th><th>{tx['criterion']}</th>"
                 f"<th>{tx['needs']}</th></tr></thead><tbody>")
        for m in cov["missing"]:
            h.append(f"<tr><td>{_e(m['id'])}</td><td>{_e(m['title'][lang])}</td>"
                     f"<td>{_e((m.get('source_name') or {}).get(lang) or m.get('source'))}</td></tr>")
        h.append(f"</tbody></table><p class='muted'>{_e(tx['missing_note'])}</p>")

    # 5. участники
    if d.get("bids"):
        h.append(f"<h2>{_e(tx['h_bids'])}</h2><table><thead><tr><th>{tx['bidder']}</th><th>{tx['inn']}</th>"
                 f"<th class='r'>{tx['bid']}</th><th>{tx['result']}</th></tr></thead><tbody>")
        for b in d["bids"]:
            res = tx["winner"] if b.get("is_winner") else tx["disq"] if b.get("is_disqualified") else \
                tx["reserve"] if b.get("is_reserve") else tx["participant"]
            h.append(f"<tr><td>{_e(b.get('bidder_name') or b['bidder_id'])}</td><td>{_e(b['bidder_id'])}</td>"
                     f"<td class='r'>{money(b.get('bid_amount'))}</td><td>{_e(res)}</td></tr>")
        h.append("</tbody></table>")

    # 6-7. что проверить и ограничения — из шаблонного объяснения
    x = ex[lang]
    h.append(f"<h2>{_e(tx['h_todo'])}</h2><ul>{''.join(f'<li>{_e(c)}</li>' for c in x['check'])}</ul>")
    h.append(f"<h2>{_e(tx['h_limits'])}</h2><ul>{''.join(f'<li>{_e(c)}</li>' for c in x['limits'])}</ul>")
    h.append("</body></html>")
    return "\n".join(h)
