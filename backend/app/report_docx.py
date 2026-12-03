"""Справка UzBrias по лоту в формате Word (.docx) — по правилам оформления служебного документа.

A4, Times New Roman 12 пт, поля 30/15/20/20 мм; гриф, наименование органа, поле для регистрационного номера и даты,
заголовок «СПРАВКА», нумерованные разделы с таблицами, блок подписей, нумерация страниц «Стр. X из Y».
Подписи, печать и регистрационный номер не подставляются — их ставит сотрудник.

Содержание то же, что у HTML-справки (app/report.py): числа берутся из ответов GET /tenders/{id} и /explain
и только форматируются.
"""
from __future__ import annotations

import datetime as dt
import io
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.report import T, _date, _n

FONT = "Times New Roman"
GREY = RGBColor(0x55, 0x5B, 0x66)

# Реквизиты служебного документа, которых нет в HTML-справке.
D = {
    "ru": {
        "stamp": "Для служебного пользования",
        "doc": "СПРАВКА",
        "about": ["о результатах автоматизированного анализа закупки", "на признаки сговора участников", "(лот № {id})"],
        "reg": "№ ____________", "reg_date": "«____» ______________ 20___ г.",
        "place": "г. Ташкент",
        "h_lot": "Сведения о закупке",
        "basis": ("Настоящая справка подготовлена информационной системой UzBrias по данным закупки. Балл риска "
                  "является основанием для проверки инспектором и не является доказательством нарушения. "
                  "Решение принимает уполномоченное должностное лицо."),
        "made": "Сформировано системой UzBrias {date}. Данные расчёта от {gen}.",
        "prepared": "Подготовил:", "inspector": "Инспектор", "approved": "Согласовано:", "head": "Начальник отдела",
        "sign": "(подпись)", "fio": "(Ф. И. О.)",
        "page": ("Стр. ", "PAGE", " из ", "NUMPAGES", ""),
        "levels": {"urgent": "срочно", "high": "высокий", "medium": "средний", "low": "низкий"},
        "n": "№",
    },
    "uz": {
        "stamp": "Xizmat foydalanishi uchun",
        "doc": "MA’LUMOTNOMA",
        "about": ["xaridni ishtirokchilar til biriktirishi belgilariga",
                  "avtomatlashtirilgan tahlil qilish natijalari to‘g‘risida", "(lot № {id})"],
        "reg": "№ ____________", "reg_date": "«____» ______________ 20___ y.",
        "place": "Toshkent sh.",
        "h_lot": "Xarid to‘g‘risida ma’lumotlar",
        "basis": ("Ushbu ma’lumotnoma UzBrias axborot tizimi tomonidan xarid ma’lumotlari asosida tayyorlandi. Xavf balli "
                  "inspektor tekshiruvi uchun asos bo‘lib, qoidabuzarlik isboti hisoblanmaydi. Qarorni vakolatli "
                  "mansabdor shaxs qabul qiladi."),
        "made": "UzBrias tizimi tomonidan {date} da tuzilgan. Hisob sanasi: {gen}.",
        "prepared": "Tayyorladi:", "inspector": "Inspektor", "approved": "Kelishildi:", "head": "Bo‘lim boshlig‘i",
        "sign": "(imzo)", "fio": "(F. I. Sh.)",
        "page": ("", "NUMPAGES", " betdan ", "PAGE", "-bet"),
        "levels": {"urgent": "shoshilinch", "high": "yuqori", "medium": "o‘rta", "low": "past"},
        "n": "№",
    },
}


# ------------------------------------------------------------------ помощники


def _font(run, size: float = 12, bold: bool = False, italic: bool = False, color: RGBColor | None = None):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for k in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(k), FONT)
    return run


def _para(box, text: str = "", *, size: float = 12, bold: bool = False, italic: bool = False,
          align=WD_ALIGN_PARAGRAPH.JUSTIFY, before: float = 0, after: float = 6, indent: bool = False,
          color: RGBColor | None = None):
    p = box.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before, pf.space_after, pf.line_spacing = Pt(before), Pt(after), 1.15
    if indent:
        pf.first_line_indent = Mm(12.5)
    if text:
        _font(p.add_run(text), size, bold, italic, color)
    return p


def _field(paragraph, code: str, size: float = 10):
    """Поле Word (PAGE / NUMPAGES) — Word пересчитывает его при открытии и печати."""
    def run_with(el):
        r = paragraph.add_run()
        _font(r, size, color=GREY)
        r._element.append(el)

    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    run_with(b)
    ins = OxmlElement("w:instrText")
    ins.set(qn("xml:space"), "preserve")
    ins.text = f" {code} "
    run_with(ins)
    s = OxmlElement("w:fldChar")
    s.set(qn("w:fldCharType"), "separate")
    run_with(s)
    _font(paragraph.add_run("1"), size, color=GREY)
    e = OxmlElement("w:fldChar")
    e.set(qn("w:fldCharType"), "end")
    run_with(e)


def _shade(cell, fill: str):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    cell._element.get_or_add_tcPr().append(shd)


def _no_borders(tbl):
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tbl._tbl.tblPr.append(borders)


def _table(doc, header: list[str] | None, rows: list[list[Any]], widths_mm: list[float],
           right: set[int] = frozenset(), bold_last: bool = False, size: float = 10.5, label_col: bool = False):
    """Таблица в рамках: шапка серым и повторяется на каждой странице, числа — по правому краю."""
    tbl = doc.add_table(rows=0, cols=len(widths_mm))
    tbl.style = "Table Grid"
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False

    def fill(cells, values, bold=False, head=False):
        for i, (cell, v) in enumerate(zip(cells, values)):
            cell.width = Mm(widths_mm[i])
            p = cell.paragraphs[0]
            p.alignment = (WD_ALIGN_PARAGRAPH.CENTER if head else
                           WD_ALIGN_PARAGRAPH.RIGHT if i in right else WD_ALIGN_PARAGRAPH.LEFT)
            p.paragraph_format.space_after = Pt(0)
            _font(p.add_run("" if v is None else str(v)), size, bold=bold or head)
            if head or (label_col and i == 0):
                _shade(cell, "EEF0F4")

    if header:
        r = tbl.add_row()
        fill(r.cells, header, head=True)
        h = OxmlElement("w:tblHeader")
        h.set(qn("w:val"), "true")
        r._tr.get_or_add_trPr().append(h)
    for k, vals in enumerate(rows):
        fill(tbl.add_row().cells, vals, bold=bold_last and k == len(rows) - 1)
    _para(doc, after=2)
    return tbl


def _heading(doc, text: str, num: list | None = None):
    """num — счётчик разделов: «N. » из текста заменяется сквозным номером (разделы бывают пропущены)."""
    if num is not None:
        num[0] += 1
        text = f"{num[0]}. {text.split('. ', 1)[-1]}"
    p = _para(doc, text, size=12, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, before=8, after=4)
    p.paragraph_format.keep_with_next = True
    return p



# ------------------------------------------------------------------ общие части документа


def _start_doc(lang: str, title: str, about: list[str], basis: str):
    """A4, поля, колонтитул «Стр. X из Y», гриф, наименование органа, № и дата, заголовок, вводный абзац."""
    tx, dx = T[lang], D[lang]
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Mm(30), Mm(15), Mm(20), Mm(20)
    doc.styles["Normal"].font.name = FONT
    doc.styles["Normal"].font.size = Pt(12)
    props = doc.core_properties
    props.title = title
    props.author = "UzBrias"
    props.language = "uz-Latn" if lang == "uz" else "ru-RU"

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for k, part in enumerate(dx["page"]):
        if k % 2:
            _field(fp, part)
        elif part:
            _font(fp.add_run(part), 10, color=GREY)

    _para(doc, dx["stamp"], size=10, italic=True, align=WD_ALIGN_PARAGRAPH.RIGHT, after=10)
    org = _para(doc, tx["org"].upper(), size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=4)
    pbdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "double"), ("w:sz", "6"), ("w:space", "4"), ("w:color", "1B3A6B")):
        bottom.set(qn(k), v)
    pbdr.append(bottom)
    org._p.get_or_add_pPr().append(pbdr)

    reg = doc.add_table(rows=1, cols=2)
    _no_borders(reg)
    reg.autofit = False
    for cell, txt, al, w in ((reg.rows[0].cells[0], dx["reg"], WD_ALIGN_PARAGRAPH.LEFT, 80),
                             (reg.rows[0].cells[1], dx["reg_date"], WD_ALIGN_PARAGRAPH.RIGHT, 85)):
        cell.width = Mm(w)
        cell.paragraphs[0].alignment = al
        _font(cell.paragraphs[0].add_run(txt), 12)
    _para(doc, dx["place"], size=12, align=WD_ALIGN_PARAGRAPH.LEFT, before=2, after=14)

    _para(doc, dx["doc"], size=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
    for line in about:
        _para(doc, line, size=12, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=0)
    _para(doc, after=6)
    _para(doc, basis, indent=True)
    return doc


def _list(doc, items):
    """Нумерованный список с висячим отступом; возвращает последний абзац."""
    p = None
    for k, item in enumerate(items, 1):
        p = _para(doc, after=3)
        p.paragraph_format.left_indent = Mm(7)
        p.paragraph_format.first_line_indent = Mm(-7)
        _font(p.add_run(f"{k}.\t{item}"), 12)
    return p


def _finish_doc(doc, lang: str, generated_at: str | None, last) -> bytes:
    """Отметка о формировании, подписи (не отрываются от последнего пункта), байты .docx."""
    dx = D[lang]
    mark = _para(doc, dx["made"].format(date=dt.datetime.now().strftime("%d.%m.%Y %H:%M"),
                                        gen=_date(generated_at) or T[lang]["no"]),
                 size=10, italic=True, color=GREY, before=10, after=16)
    sig = doc.add_table(rows=0, cols=3)
    _no_borders(sig)
    sig.autofit = False
    widths = (65, 45, 55)
    for role_head, role in ((dx["prepared"], dx["inspector"]), (dx["approved"], dx["head"])):
        line, cap, gap = sig.add_row().cells, sig.add_row().cells, sig.add_row().cells
        for row in (line, cap, gap):
            for c, w in zip(row, widths):
                c.width = Mm(w)
        _font(line[0].paragraphs[0].add_run(role_head), 12, bold=True)
        lp = line[0].add_paragraph()
        _font(lp.add_run(role), 12)
        for c, txt in ((line[1], "_________________"), (line[2], "______________________")):
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            c.add_paragraph().alignment = WD_ALIGN_PARAGRAPH.CENTER
            _font(c.paragraphs[1].add_run(txt), 12)
        for c, txt in ((cap[1], dx["sign"]), (cap[2], dx["fio"])):
            c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            _font(c.paragraphs[0].add_run(txt), 9, italic=True, color=GREY)
        gap[0].paragraphs[0].paragraph_format.space_after = Pt(12)

    tail = ([last] if last is not None else []) + [mark]
    for row in sig.rows[:-1]:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        tail += [par for cell in row.cells for par in cell.paragraphs]
    for par in tail:
        par.paragraph_format.keep_with_next = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ------------------------------------------------------------------ справка по лоту


def lot_report_docx(d: dict, ex: dict, lang: str = "ru", generated_at: str | None = None) -> bytes:
    """d — ответ GET /tenders/{id}, ex — ответ /explain. Возвращает байты .docx."""
    tx, dx = T[lang], D[lang]
    no = tx["no"]
    t, f, cov = d["tender"], d["final"], d["coverage"]
    num = [0]
    tid = t.get("lot_number") or t.get("tender_id")
    title_key = "title_uz" if lang == "uz" else "title_ru"
    lvl = dx["levels"].get(f.get("level") or "") or (f.get("level_name") or {}).get(lang) or no
    money = lambda v: f"{_n(v, 0)} {tx['sum']}" if v is not None else no  # noqa: E731
    url = d.get("protocol_url") or d.get("source_url")

    doc = _start_doc(lang, tx["title"].format(id=tid), [x.format(id=tid) for x in dx["about"]], dx["basis"])

    _heading(doc, dx["h_lot"])
    inn = f" ({tx['inn']} {t['customer_stir']})" if t.get("customer_stir") else ""
    facts = [
        (tx["lot"], tid), (tx["subject"], d.get("title")),
        (tx["customer"], (d.get("customer_name") or no) + inn),
        (tx["region"], t.get("region")), (tx["start"], money(d.get("starting_price_uzs"))),
        (tx["win"], money(t.get("winning_price_uzs"))), (tx["award"], _date(t.get("award_date")) or no),
    ]
    if url:
        facts.append((tx["protocol"], url))
    _table(doc, None, [[k, v or no] for k, v in facts], [50, 115], label_col=True)

    # итоговый балл (модель ставок входит в него отдельной строкой)
    _heading(doc, tx["h_score"], num)
    p = _para(doc, align=WD_ALIGN_PARAGRAPH.LEFT, after=4)
    _font(p.add_run(f"{tx['score']}: "), 12)
    _font(p.add_run(f"{_n(f.get('score'), 1)} / 100"), 13, bold=True)
    _font(p.add_run(f".   {tx['level']}: "), 12)
    _font(p.add_run(lvl), 12, bold=True)
    rules_pts = f.get("rules_points") if f.get("rules_points") is not None else f.get("rules_score")
    _table(doc, None, [
        [tx["rules_part"].format(d=_n(d.get("score_during"), 0), a=_n(d.get("score_after"), 0)), _n(rules_pts, 1)],
        [tx["ml_part"].format(max=f["ml_max"]), _n(f["ml_points"], 1) if f.get("ml_points") is not None else tx["ml_none"]],
        [tx["total"], _n(f.get("score"), 1)],
    ], [135, 30], right={1}, bold_last=True)
    _para(doc, tx["coverage"].format(n=cov["computed"], m=cov["total"]), size=10, italic=True, color=GREY)

    _heading(doc, tx["h_rules"], num)
    fired = sorted((c for c in d["checks"] if c.get("status") == "fired"), key=lambda c: -c.get("points", 0))
    if fired:
        _table(doc, [dx["n"], tx["id"], tx["criterion"], tx["points"], tx["reason"], tx["law"]],
               [[i, c["id"], c.get(title_key), f"{c['points']} / {c['max']}", c.get("reason"), c.get("law")]
                for i, c in enumerate(fired, 1)],
               [8, 11, 38, 16, 60, 32], right={3}, size=10)
    else:
        _para(doc, tx["none_fired"], indent=True)

    if cov["missing"]:
        _heading(doc, tx["h_missing"], num)
        _table(doc, [tx["id"], tx["criterion"], tx["needs"]],
               [[m["id"], m["title"][lang], (m.get("source_name") or {}).get(lang) or m.get("source")] for m in cov["missing"]],
               [15, 75, 75], size=10)
        _para(doc, tx["missing_note"], size=10, italic=True, color=GREY)

    if d.get("bids"):
        _heading(doc, tx["h_bids"], num)
        rows = []
        for i, b in enumerate(d["bids"], 1):
            res = tx["winner"] if b.get("is_winner") else tx["disq"] if b.get("is_disqualified") else \
                tx["reserve"] if b.get("is_reserve") else tx["participant"]
            rows.append([i, b.get("bidder_name") or b["bidder_id"], b["bidder_id"], money(b.get("bid_amount")), res])
        _table(doc, [dx["n"], tx["bidder"], tx["inn"], tx["bid"], tx["result"]], rows, [8, 67, 27, 38, 25], right={3})

    x = ex[lang]
    last = None
    for head, items in ((tx["h_todo"], x["check"]), (tx["h_limits"], x["limits"])):
        _heading(doc, head, num)
        last = _list(doc, items) or last
    return _finish_doc(doc, lang, generated_at, last)


# ------------------------------------------------------------------ справка по компании

C = {
    "ru": {
        "title": "Справка UzBrias по компании {name}",
        "about": ["о результатах автоматизированного анализа участия компании", "в государственных закупках",
                  "({name}, ИНН {inn})"],
        "basis": ("Настоящая справка подготовлена информационной системой UzBrias по данным всех закупок, в которых "
                  "участвовала компания. Баллы и признаки являются основанием для проверки инспектором и не являются "
                  "доказательством нарушения. Решение принимает уполномоченное должностное лицо."),
        "h_firm": "Сведения о компании", "inn": "ИНН", "name": "Наименование", "region": "Регион", "address": "Адрес",
        "registered": "Дата регистрации", "capital": "Уставный капитал", "status": "Статус",
        "h_summary": "1. Итоги участия в закупках",
        "tenders": "Тендеров с участием", "wins": "Побед", "win_rate": "Доля побед", "won_sum": "Сумма выигранных лотов",
        "avg_score": "Средний балл лотов", "max_score": "Наибольший балл лота",
        "discount": "Среднее снижение цены в заявках", "levels_row": "Лоты по уровню риска", "conclusion": "Вывод",
        "concl": ("Компания участвовала в {n} тендерах, победила в {w} ({wr}). Признаки сговора сработали в {k} из них; "
                  "чаще всего: {top}. Компания входит в {g} групп (пар и троек) с положительным баллом совместного "
                  "участия."),
        "concl_none": ("Компания участвовала в {n} тендерах, победила в {w} ({wr}). Признаки сговора в её лотах не "
                       "сработали. Групп с положительным баллом совместного участия: {g}."),
        "h_checks": "2. Признаки сговора в лотах компании", "check": "Признак", "lots": "Лотов", "share": "Доля",
        "law": "Основание", "no_checks": "Ни в одном лоте компании признаки не сработали.",
        "h_groups": "3. Связи с другими участниками (пары и тройки)", "group": "Группа", "partners": "Партнёры",
        "shared": "Совм. лотов", "gscore": "Балл", "evidence": "Что видно", "no_groups": "Групп с положительным баллом нет.",
        "h_customers": "4. Заказчики", "customer": "Заказчик", "n_lots": "Лотов", "n_wins": "Побед",
        "h_list": "5. Перечень тендеров", "lot": "Лот", "subject": "Предмет", "date": "Дата", "bid": "Ставка",
        "result": "Итог", "score": "Балл", "fired": "Признаки",
        "winner": "победа", "participant": "участие", "disq": "отклонена", "reserve": "резерв",
        "h_todo": "6. Что проверить",
        "todo_group": "Связи с партнёрами по группам {g}: общих учредителей, адреса, телефоны, IP и порядок подачи заявок.",
        "todo_wins": "Обоснованность побед: {w} побед из {n} участий — сравнить с другими участниками тех же рынков.",
        "h_limits": "7. Ограничения",
        "limits": ["Сработавший признак — повод для проверки инспектором, а не доказательство сговора.",
                   "Справка составлена по данным, загруженным в систему; закупки вне базы не учтены.",
                   "Перечень тендеров ограничен последними {m} записями."],
        "sum": "сум", "no": "нет данных",
    },
    "uz": {
        "title": "{name} kompaniyasi bo‘yicha UzBrias ma’lumotnomasi",
        "about": ["kompaniyaning davlat xaridlarida ishtirokini",
                  "avtomatlashtirilgan tahlil qilish natijalari to‘g‘risida", "({name}, STIR {inn})"],
        "basis": ("Ushbu ma’lumotnoma UzBrias axborot tizimi tomonidan kompaniya ishtirok etgan barcha xaridlar "
                  "ma’lumotlari asosida tayyorlandi. Ballar va belgilar inspektor tekshiruvi uchun asos bo‘lib, "
                  "qoidabuzarlik isboti hisoblanmaydi. Qarorni vakolatli mansabdor shaxs qabul qiladi."),
        "h_firm": "Kompaniya to‘g‘risida ma’lumotlar", "inn": "STIR", "name": "Nomi", "region": "Hudud",
        "address": "Manzil", "registered": "Ro‘yxatdan o‘tgan sana", "capital": "Ustav kapitali", "status": "Holati",
        "h_summary": "1. Xaridlarda ishtirok yakunlari",
        "tenders": "Ishtirok etgan tenderlar", "wins": "G‘alabalar", "win_rate": "G‘alabalar ulushi",
        "won_sum": "Yutilgan lotlar summasi", "avg_score": "Lotlarning o‘rtacha bali",
        "max_score": "Lotning eng yuqori bali", "discount": "Takliflarda narxning o‘rtacha pasayishi",
        "levels_row": "Xavf darajasi bo‘yicha lotlar", "conclusion": "Xulosa",
        "concl": ("Kompaniya {n} ta tenderda qatnashgan, {w} tasida g‘olib bo‘lgan ({wr}). Til biriktirish belgilari "
                  "ulardan {k} tasida ishlagan; eng ko‘p: {top}. Kompaniya birgalikdagi ishtirok bali musbat bo‘lgan "
                  "{g} ta guruhga (juftlik va uchlik) kiradi."),
        "concl_none": ("Kompaniya {n} ta tenderda qatnashgan, {w} tasida g‘olib bo‘lgan ({wr}). Uning lotlarida til "
                       "biriktirish belgilari ishlamagan. Birgalikdagi ishtirok bali musbat guruhlar: {g}."),
        "h_checks": "2. Kompaniya lotlaridagi til biriktirish belgilari", "check": "Belgi", "lots": "Lotlar",
        "share": "Ulush", "law": "Asos", "no_checks": "Kompaniyaning birorta lotida belgilar ishlamagan.",
        "h_groups": "3. Boshqa ishtirokchilar bilan bog‘liqlik (juftlik va uchliklar)", "group": "Guruh",
        "partners": "Hamkorlar", "shared": "Qo‘shma lotlar", "gscore": "Ball", "evidence": "Nima ko‘rinadi",
        "no_groups": "Bali musbat guruhlar yo‘q.",
        "h_customers": "4. Buyurtmachilar", "customer": "Buyurtmachi", "n_lots": "Lotlar", "n_wins": "G‘alabalar",
        "h_list": "5. Tenderlar ro‘yxati", "lot": "Lot", "subject": "Predmet", "date": "Sana", "bid": "Taklif",
        "result": "Natija", "score": "Ball", "fired": "Belgilar",
        "winner": "g‘alaba", "participant": "ishtirok", "disq": "rad etilgan", "reserve": "zaxira",
        "h_todo": "6. Nimani tekshirish kerak",
        "todo_group": ("{g} guruhlaridagi hamkorlar bilan bog‘liqlik: umumiy ta’sischilar, manzillar, telefonlar, IP "
                       "va takliflar topshirish tartibi."),
        "todo_wins": ("G‘alabalar asosliligi: {n} ta ishtirokdan {w} ta g‘alaba — shu bozorlardagi boshqa "
                      "ishtirokchilar bilan solishtirish."),
        "h_limits": "7. Cheklovlar",
        "limits": ["Ishlagan belgi — inspektor tekshiruvi uchun asos, til biriktirish isboti emas.",
                   "Ma’lumotnoma tizimga yuklangan ma’lumotlar bo‘yicha tuzilgan; bazadan tashqari xaridlar hisobga "
                   "olinmagan.",
                   "Tenderlar ro‘yxati oxirgi {m} ta yozuv bilan cheklangan."],
        "sum": "so‘m", "no": "ma’lumot yo‘q",
    },
}


def _codes(*cells) -> list[str]:
    """«A1:8;C7:6» -> ["A1", "C7"]."""
    out = []
    for s in cells:
        if isinstance(s, str):
            out += [x.split(":")[0].strip() for x in s.split(";") if x.strip()]
    return out


def _f(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if x != x else x


def company_report_docx(c: dict, history: list[dict], groups: list[dict], lang: str = "ru",
                        generated_at: str | None = None, list_limit: int = 300) -> bytes:
    """c — карточка компании, history — её заявки с данными лотов (Store.company_history), groups — её группы."""
    from app.explain import TODO
    from bidrig import rules

    cx, dx = C[lang], D[lang]
    num = [0]
    no = cx["no"]
    name = c.get("name") or c.get("company_id")
    inn = c.get("company_id")
    title_key = "title_uz" if lang == "uz" else "title_ru"
    money = lambda v: f"{_n(v, 0)} {cx['sum']}" if _f(v) is not None else no  # noqa: E731

    doc = _start_doc(lang, cx["title"].format(name=name), [x.format(name=name, inn=inn) for x in cx["about"]],
                     cx["basis"])

    _heading(doc, cx["h_firm"])
    _table(doc, None, [[k, v if v not in (None, "") else no] for k, v in (
        (cx["name"], name), (cx["inn"], inn), (cx["region"], c.get("region")), (cx["address"], c.get("address")),
        (cx["registered"], _date(c.get("registration_date"))), (cx["capital"], money(c.get("charter_capital_uzs"))),
        (cx["status"], c.get("status")))], [50, 115], label_col=True)

    # 1. итоги
    n = len(history)
    wins = [h for h in history if h.get("is_winner")]
    win_rate = f"{100 * len(wins) / n:.0f}%" if n else no
    won_sum = sum(_f(h.get("winning_price_uzs")) or _f(h.get("bid_amount")) or 0 for h in wins)
    scores = [_f(h.get("risk_score")) for h in history if _f(h.get("risk_score")) is not None]
    disc = []
    for h in history:
        s0 = _f(h.get("starting_price_uzs"))
        b = _f(h.get("bid_amount") if h.get("bid_amount") is not None else h.get("bid_price_uzs"))
        if s0 and b is not None:
            disc.append(100 * (s0 - b) / s0)
    lv = {k: sum(1 for h in history if h.get("risk_level") == k) for k in ("urgent", "high", "medium", "low")}
    _heading(doc, cx["h_summary"], num)
    _table(doc, None, [
        [cx["tenders"], n], [cx["wins"], len(wins)], [cx["win_rate"], win_rate], [cx["won_sum"], money(won_sum)],
        [cx["avg_score"], _n(sum(scores) / len(scores), 1) if scores else no],
        [cx["max_score"], _n(max(scores), 1) if scores else no],
        [cx["discount"], f"{_n(sum(disc) / len(disc), 1)}%" if disc else no],
        [cx["levels_row"], "; ".join(f"{dx['levels'][k]} — {v}" for k, v in lv.items() if v) or no],
    ], [100, 65], right={1})

    freq: dict[str, int] = {}
    lots_fired = 0
    for h in history:
        ids = set(_codes(h.get("checks_during"), h.get("checks_after")))
        lots_fired += bool(ids)
        for i in ids:
            freq[i] = freq.get(i, 0) + 1
    top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))

    def title(i):
        return getattr(rules.CHECKS[i], title_key) if i in rules.CHECKS else i

    p = _para(doc, after=6, indent=True)
    _font(p.add_run(f"{cx['conclusion']}. "), 12, bold=True)
    concl = (cx["concl"].format(n=n, w=len(wins), wr=win_rate, k=lots_fired, g=len(groups),
                                top=", ".join(f"{i} ({title(i)}) — {k}" for i, k in top[:3]))
             if top else cx["concl_none"].format(n=n, w=len(wins), wr=win_rate, g=len(groups)))
    _font(p.add_run(concl), 12)

    # 2. признаки
    _heading(doc, cx["h_checks"], num)
    if top:
        _table(doc, [dx["n"], "ID", cx["check"], cx["lots"], cx["share"], cx["law"]],
               [[k, i, title(i), v, f"{100 * v / n:.0f}%", rules.CHECKS[i].law if i in rules.CHECKS else ""]
                for k, (i, v) in enumerate(top, 1)], [8, 11, 66, 16, 16, 48], right={3, 4}, size=10)
    else:
        _para(doc, cx["no_checks"], indent=True)

    # 3. группы
    _heading(doc, cx["h_groups"], num)
    if groups:
        rows = []
        for g in groups:
            partners = [nm for m, nm in zip(g["members"], g.get("member_names") or g["members"]) if str(m) != str(inn)]
            rows.append([g["group_id"], ", ".join(partners), g.get("n_shared_tenders") or "", _n(g.get("score"), 1),
                         "; ".join(g.get("evidence") or [])])
        _table(doc, [cx["group"], cx["partners"], cx["shared"], cx["gscore"], cx["evidence"]], rows,
               [16, 50, 16, 13, 70], right={2, 3}, size=10)
    else:
        _para(doc, cx["no_groups"], indent=True)

    # 4. заказчики
    cust: dict[str, list[int]] = {}
    for h in history:
        k = h.get("customer_name") or h.get("procuring_entity") or no
        v = cust.setdefault(k, [0, 0])
        v[0] += 1
        v[1] += bool(h.get("is_winner"))
    if cust:
        _heading(doc, cx["h_customers"], num)
        _table(doc, [dx["n"], cx["customer"], cx["n_lots"], cx["n_wins"]],
               [[k, nm, v[0], v[1]] for k, (nm, v) in enumerate(sorted(cust.items(), key=lambda kv: -kv[1][0])[:15], 1)],
               [8, 117, 20, 20], right={2, 3}, size=10)

    # 5. перечень тендеров (новые сверху)
    _heading(doc, cx["h_list"], num)
    rows = []
    for k, h in enumerate(list(reversed(history))[:list_limit], 1):
        res = cx["winner"] if h.get("is_winner") else cx["disq"] if h.get("is_disqualified") else \
            cx["reserve"] if h.get("is_reserve") else cx["participant"]
        bid = h.get("bid_amount") if h.get("bid_amount") is not None else h.get("bid_price_uzs")
        rows.append([k, h.get("lot_number") or h.get("tender_id"), h.get("title") or "",
                     _date(h.get("award_date") or h.get("published_date") or h.get("submitted_at")),
                     money(bid), res, _n(h.get("risk_score"), 1),
                     ", ".join(_codes(h.get("checks_during"), h.get("checks_after")))])
    _table(doc, [dx["n"], cx["lot"], cx["subject"], cx["date"], cx["bid"], cx["result"], cx["score"], cx["fired"]],
           rows, [7, 20, 45, 17, 25, 15, 10, 26], right={4, 6}, size=8.5)

    # 6–7. что проверить, ограничения
    todo = [f"{i}: {TODO[i][0 if lang == 'ru' else 1]}" for i, _ in top[:6] if i in TODO]
    if groups:
        todo.append(cx["todo_group"].format(g=", ".join(g["group_id"] for g in groups[:5])))
    if n >= 3 and len(wins) / n >= 0.5:
        todo.append(cx["todo_wins"].format(w=len(wins), n=n))
    _heading(doc, cx["h_todo"], num)
    last = _list(doc, todo or [cx["no_checks"]])
    _heading(doc, cx["h_limits"], num)
    limits = cx["limits"][:2] + ([cx["limits"][2].format(m=list_limit)] if n > list_limit else [])
    last = _list(doc, limits) or last
    return _finish_doc(doc, lang, generated_at, last)
