"""Объяснение лота по шаблону, без языковой модели.

Текст собирается только из сработавших проверок `bidrig/rules.py` (ID, баллы, причина, статья закона) и ссылки
на протокол. Четыре раздела: «Коротко / Почему / Что проверить / Ограничения», на русском и узбекском (латиница).
"""
from __future__ import annotations

from typing import Any

PHASES = ("during", "after")

PHASE_NAME = {
    "ru": {"during": "во время тендера", "after": "после тендера"},
    "uz": {"during": "tender davomida", "after": "tenderdan keyin"},
}

# Что инспектору проверить, если проверка сработала.
TODO = {
    "A1": ("Почему участников было так мало: охват объявления, требования, срок подачи.",
           "Nega ishtirokchilar kam bo‘lgan: e’lon qamrovi, talablar, topshirish muddati."),
    "A3": ("Срок подачи заявок по закону для этого способа закупки и даты публикации.",
           "Ushbu xarid usuli uchun qonuniy muddat va e’lon sanalari."),
    "A4": ("Техзадание: марка без «или аналог», опыт у одного заказчика, редкие сертификаты.",
           "Texnik topshiriq: «yoki analog»siz marka, bitta buyurtmachidagi tajriba, noyob sertifikatlar."),
    "B3": ("Доп. соглашения к договору и обоснование роста цены.",
           "Shartnomaga qo‘shimcha kelishuvlar va narx oshishining asoslanishi."),
    "B4": ("Расчёт стартовой цены и рыночные цены на ту же работу.",
           "Boshlang‘ich narx hisob-kitobi va xuddi shu ish uchun bozor narxlari."),
    "B5": ("Все доп. соглашения и причины продления срока.",
           "Barcha qo‘shimcha kelishuvlar va muddat uzaytirilishi sabablari."),
    "C1": ("Учредителей и руководителей участников, состав комиссии.",
           "Ishtirokchilarning ta’sischilari va rahbarlari, komissiya tarkibi."),
    "C2": ("Совпадающие телефон, адрес, e-mail или IP у участников.",
           "Ishtirokchilardagi bir xil telefon, manzil, e-mail yoki IP."),
    "C4": ("Договор субподряда между победителем и проигравшим участником.",
           "G‘olib va yutqazgan ishtirokchi o‘rtasidagi subpudrat shartnomasi."),
    "C6": ("Автора и текст файлов заявок разных участников.",
           "Turli ishtirokchilar taklif fayllarining muallifi va matni."),
    "C7": ("Время подачи заявок и устройства, с которых они поданы.",
           "Takliflar topshirilgan vaqt va qurilmalar."),
    "C8": ("Звонки и переписку участников — только в рамках законной проверки.",
           "Ishtirokchilarning qo‘ng‘iroq va yozishmalari — faqat qonuniy tekshiruv doirasida."),
    "D1": ("Дату регистрации, уставный фонд и опыт победителя.",
           "G‘olibning ro‘yxatdan o‘tgan sanasi, ustav fondi va tajribasi."),
    "D2": ("Виды деятельности (ОКЭД) победителя и предмет закупки.",
           "G‘olibning faoliyat turlari (IFUT) va xarid predmeti."),
    "D4": ("Статус победителя в списке налоговых рисков на дату итогов.",
           "Natijalar sanasida g‘olibning soliq xavfi ro‘yxatidagi holati."),
    "D5": ("Закупки этого заказчика за окно проверки D5 и долю победителя.",
           "Buyurtmachining D5 tekshiruvi davridagi xaridlari va g‘olib ulushi."),
    "D7": ("Выручку победителя за прошлый год и его другие активные договоры.",
           "G‘olibning o‘tgan yilgi tushumi va boshqa faol shartnomalari."),
    "D8": ("Прошлые лоты фирмы и связанных с ней фирм за окно проверки D8.",
           "Firma va unga bog‘liq firmalarning D8 tekshiruvi davridagi oldingi lotlari."),
}

TEXT = {
    "ru": {
        "short_none": "По лоту {tid} не сработала ни одна проверка: балл во время тендера {d}, после тендера {a}.",
        "short": "Лот {tid}: балл во время тендера {d} из 100, после тендера {a} из 100. "
                 "Сработало проверок: {n}, больше всего баллов дала {top}.",
        "why_none": "Ни одна из посчитанных проверок не сработала.",
        "todo_none": "Специальных действий не требуется; лот остаётся в общей очереди.",
        "todo_protocol": "Протокол лота: {url}",
        "limits": [
            "Сработавшая проверка — повод для проверки инспектором, а не доказательство сговора.",
            "Текст собран по шаблону из правил bidrig/rules.py, без языковой модели.",
        ],
        "limit_na": "Не посчитано из-за нехватки данных ({n}): {ids}. Это не означает нулевой риск.",
        "limit_reason": "Причина в разделе «Почему» записана правилом на узбекском языке.",
        "final": "Итоговый балл {s} из 100, уровень «{lvl}».",
        "ml_why": "ML · модель ставок — {pts} из {max} баллов: тройка участников ({members}) в {n} совместных лотах "
                  "похожа на картели из обучающих данных (оценка модели {p}). Сильнее всего повлияло: {top}.",
        "ml_todo": "ML: сравните ставки тройки участников в их совместных лотах.",
        "ml_na": "ML-сигнал не посчитан: у участников меньше {n} совместных лотов с разными ценами. Балл — только правила.",
        "ml_limit": "Модель ставок обучена на картелях Швейцарии, Японии и Италии; на узбекских решениях не проверена.",
        "points": "баллов", "law": "основание",
        "h": ("Коротко", "Почему", "Что проверить", "Ограничения"),
    },
    "uz": {
        "short_none": "{tid} lot bo‘yicha birorta tekshiruv ishlamadi: tender davomida ball {d}, tenderdan keyin {a}.",
        "short": "{tid} lot: tender davomida ball {d}/100, tenderdan keyin {a}/100. "
                 "Ishlagan tekshiruvlar: {n}, eng ko‘p ball bergani — {top}.",
        "why_none": "Hisoblangan tekshiruvlarning birortasi ishlamadi.",
        "todo_none": "Alohida harakat talab qilinmaydi; lot umumiy navbatda qoladi.",
        "todo_protocol": "Lot bayonnomasi: {url}",
        "limits": [
            "Ishlagan tekshiruv — inspektor tekshiruvi uchun asos, til biriktirish isboti emas.",
            "Matn bidrig/rules.py qoidalari asosida shablon bo‘yicha tuzilgan, til modelisiz.",
        ],
        "limit_na": "Ma’lumot yetishmagani uchun hisoblanmadi ({n}): {ids}. Bu xavf nolga teng degani emas.",
        "limit_reason": None,
        "final": "Yakuniy ball {s}/100, daraja «{lvl}».",
        "ml_why": "ML · takliflar modeli — {pts}/{max} ball: ishtirokchilar uchligi ({members}) {n} ta qo‘shma lotda "
                  "o‘quv ma’lumotlaridagi kartellarga o‘xshaydi (model bahosi {p}). Eng ko‘p ta’sir qilgan: {top}.",
        "ml_todo": "ML: uchlikning qo‘shma lotlaridagi takliflarini solishtiring.",
        "ml_na": ("ML signali hisoblanmadi: ishtirokchilarda turli narxli {n} tadan kam qo‘shma lot bor. "
                  "Ball faqat qoidalardan."),
        "ml_limit": ("Takliflar modeli Shveytsariya, Yaponiya va Italiya kartellarida o‘qitilgan; "
                     "o‘zbek qarorlarida tekshirilmagan."),
        "points": "ball", "law": "asos",
        "h": ("Qisqacha", "Nega", "Nimani tekshirish kerak", "Cheklovlar"),
    },
}


def _num(v: Any) -> int:
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return 0


def _dec(x: float, digits: int = 2) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _lang(lang: str, tid: str, during: int, after: int, fired: list[dict], na: list[str], url: str | None,
          final: dict | None = None, ml: dict | None = None) -> dict:
    tx, ru = TEXT[lang], lang == "ru"
    title = "title_ru" if ru else "title_uz"
    why = [{"id": c["id"], "phase": c["phase"], "phase_name": PHASE_NAME[lang][c["phase"]],
            "points": _num(c.get("points")), "max": _num(c.get("max")), "title": c.get(title) or c["id"],
            "reason": c.get("reason") or "", "law": c.get("law") or "—", "url": url} for c in fired]
    if why:
        top = why[0]
        short = tx["short"].format(tid=tid, d=during, a=after, n=len(why),
                                   top=f"{top['id']} «{top['title']}» ({top['points']} {tx['points']})")
    else:
        short = tx["short_none"].format(tid=tid, d=during, a=after)
    if final and final.get("score") is not None:
        short = tx["final"].format(s=_num(final["score"]), lvl=final.get("level_name", {}).get(lang, "")) + " " + short
    ml_line = None
    if final is not None and ml:
        top = "; ".join(x["name"][lang] for x in ml.get("top_shap", [])[:2] if x.get("contribution", 0) > 0) or "—"
        ml_line = tx["ml_why"].format(pts=_dec(final.get("ml_points") or 0, 1), max=final.get("ml_max", 15),
                                      members=", ".join(ml.get("member_names") or ml.get("members", [])),
                                      n=ml.get("n_lots"), p=_dec(ml.get("score", 0)), top=top)
    todo = [f"{w['id']}: {TODO[w['id']][0 if ru else 1]}" for w in why if w["id"] in TODO]
    if ml_line:
        todo.append(tx["ml_todo"])
    if not todo:
        todo = [tx["todo_none"]]
    if url:
        todo.append(tx["todo_protocol"].format(url=url))
    limits = list(tx["limits"])
    if na:
        limits.append(tx["limit_na"].format(n=len(na), ids=", ".join(na)))
    if ru and why and tx["limit_reason"]:
        limits.append(tx["limit_reason"])
    if final is not None:
        limits.append(tx["ml_limit"] if ml else tx["ml_na"].format(n=final.get("ml_min_lots", 3)))

    h = tx["h"]
    lines = [f"**{h[0]}.** {short}", "", f"**{h[1]}:**"]
    lines += [f"- {w['id']} · {w['title']} — {w['points']}/{w['max']} {tx['points']} ({w['phase_name']}). "
              f"{w['reason']} {tx['law'].capitalize()}: {w['law'].rstrip('.')}." for w in why] or [f"- {tx['why_none']}"]
    if ml_line:
        lines.append(f"- {ml_line}")
    lines += ["", f"**{h[2]}:**", *[f"- {x}" for x in todo], "", f"**{h[3]}:**", *[f"- {x}" for x in limits]]
    return {"headings": list(h), "short": short, "why": why, "ml": ml_line, "check": todo, "limits": limits,
            "text": "\n".join(lines)}


def explain_lot(tender_id: str, checks: list[dict], score_during: Any = None, score_after: Any = None,
                protocol_url: str | None = None, final: dict | None = None, ml: dict | None = None) -> dict:
    """Объяснение лота из готовых результатов проверок (как в checks.json и карточке лота)."""
    fired = sorted((c for c in checks if c.get("status") == "fired"),
                   key=lambda c: (PHASES.index(c.get("phase", "during")), -_num(c.get("points")), c["id"]))
    na = [c["id"] for c in checks if c.get("status") == "na"]
    during, after = _num(score_during), _num(score_after)
    return {"tender_id": tender_id, "score_during": during, "score_after": after, "method": "template",
            "protocol_url": protocol_url, "fired": [c["id"] for c in fired], "not_computed": na,
            "final": final,
            "ru": _lang("ru", tender_id, during, after, fired, na, protocol_url, final, ml),
            "uz": _lang("uz", tender_id, during, after, fired, na, protocol_url, final, ml)}
