"""Справочник для чата: что значит каждая проверка, её порог и статья закона, как устроены процедуры закупок.

Работает без языковой модели и без сети: карточки собраны из bidrig.rules (пороги, баллы, статьи) и коротких
пояснений. Поиск — по номеру проверки (A1…D8, C9) и ключевым словам на русском и узбекском (старая и новая
латиница). Тексты на узбекском — новой латиницей (ş, ç, ó, ğ).

Это не юридическая консультация: точный текст статей — на lex.uz, решение принимает инспектор.
"""

from __future__ import annotations

import re

from bidrig import rules

LAWS = {
    "DX qonuni": ("Закон Республики Узбекистан «О государственных закупках»",
                  "Ózbekiston Respublikasining «Davlat xaridlari tóğrisida»gi qonuni"),
    "Raqobat qonuni": ("Закон Республики Узбекистан «О конкуренции»",
                       "Ózbekiston Respublikasining «Raqobat tóğrisida»gi qonuni"),
    "Soliq kodeksi": ("Налоговый кодекс Республики Узбекистан", "Ózbekiston Respublikasi Soliq kodeksi"),
}
LEX = "https://lex.uz"


def _checks() -> dict:
    """id: (порог ru, порог uz, зачем ru, зачем uz, что проверить ru, что проверить uz, ключевые слова).
    Собирается при каждом вызове: пороги и баллы меняются на странице «Критерии» (bidrig.criteria)."""
    B4X = f"{rules.B4_MARKUP:g}".replace(".", ",")
    d1, d1h = rules.CHECKS["D1"].points, rules.half("D1")
    d8, d8h = rules.CHECKS["D8"].points, rules.half("D8")
    return {
    "A1": (f"в лоте {rules.A1_MAX_BIDDERS} участника или меньше",
           f"lotda {rules.A1_MAX_BIDDERS} ta yoki undan kam iştirokçi",
           "мало участников — слабая конкуренция; при сговоре второй участник часто «для вида»",
           "iştirokçilar kam — raqobat zaif; til biriktirilganda ikkinçi iştirokçi kópinça «kórinişi uçun» bóladi",
           "почему не пришли другие фирмы: требования, срок, объявление",
           "boşqa firmalar nega kelmagan: talablar, muddat, e’lon",
           "участник мало минимум ishtirokchi soni kam ikki 2"),
    "A3": (f"срок подачи меньше минимума: конкурс — {rules.MIN_WORKING_DAYS['tender']} рабочих дней, отбор и "
           f"аукцион — {rules.MIN_WORKING_DAYS['selection']}; для стройки на tender.mc.uz — меньше "
           f"{rules.MIN_WORKING_DAYS['construction']}",
           f"taklif berish muddati minimumdan kam: tender — {rules.MIN_WORKING_DAYS['tender']} iş kuni, tanlov va "
           f"auksion — {rules.MIN_WORKING_DAYS['selection']}; tender.mc.uz qurilişida — "
           f"{rules.MIN_WORKING_DAYS['construction']} kundan kam",
           "короткий срок успевает выполнить только тот, кто знал о лоте заранее",
           "qisqa muddatga faqat lotdan oldindan xabardor bólgan firma ulguradi",
           "даты публикации и окончания приёма, продлевался ли срок",
           "e’lon va qabul tugaşi sanalari, muddat uzaytirilganmi",
           "срок дней рабочих короткий подача muddat kun qisqa ish"),
    "A4": ("в техтребованиях есть условие под одну фирму: конкретная марка без «или аналог», редкая лицензия, "
           "опыт на конкретном объекте, нереальная мобилизация, офис в определённом районе",
           "texnik talablarda bitta firma uçun şart bor: «yoki analog»siz aniq marka, kerak bólmagan litsenziya, "
           "aniq obyektdagi tajriba, nereal mobilizatsiya, aniq tumandagi ofis",
           "«заточенные» требования отсекают конкурентов законно на вид",
           "«moslaştirilgan» talablar raqobatçilarni qonuniy kóringan yól bilan çetlatadi",
           "нужно ли это условие для работ; сколько фирм ему соответствует",
           "bu şart işlar uçun kerakmi; unga neçta firma mos keladi",
           "требования техническ заточ марка лицензия talab texnik marka litsenziya"),
    "B4": (f"стартовая цена не меньше {B4X} × рыночной цены за единицу (категория, регион, месяц)",
           f"boşlanğiç narx birlik uçun bozor narxidan kamida {B4X} barobar (toifa, hudud, oy)",
           "завышенная смета оставляет запас для «договорённой» цены",
           "oşirilgan smeta «kelişilgan» narx uçun zaxira qoldiradi",
           "смету и объёмы, сравнить с аналогичными лотами",
           "smeta va hajmlarni, óxşaş lotlar bilan soliştiriş",
           "цена рынок смета завышен стартовая narx bozor qimmat smeta"),
    "C1": ("у двух участников общий учредитель или директор, либо он входит в комиссию заказчика",
           "ikki iştirokçining umumiy muassisi yoki direktori bor, yoki u buyurtmaçi komissiyasida",
           "связанные фирмы не конкурируют; член комиссии не может быть связан с участником",
           "boğliq firmalar raqobatlaşmaydi; komissiya a’zosi iştirokçi bilan boğliq bólmasligi kerak",
           "реестр учредителей и директоров, состав комиссии, заявления о конфликте интересов",
           "muassis va direktorlar reyestri, komissiya tarkibi, manfaatlar toqnaşuvi haqida arizalar",
           "связан учредитель директор комиссия конфликт интерес bog‘liq muassis direktor komissiya manfaat"),
    "C2": ("у участников совпадает телефон, e-mail, адрес или IP подачи заявки",
           "iştirokçilarning telefoni, e-mail, manzili yoki taklif yuborilgan IP manzili bir xil",
           "заявки «конкурентов» готовит один человек или офис",
           "«raqobatçilar» takliflarini bitta odam yoki ofis tayyorlaydi",
           "реквизиты в заявках, логи площадки по IP и устройствам",
           "takliflardagi rekvizitlar, maydonçaning IP va qurilma loglari",
           "телефон адрес email ip общий telefon manzil umumiy"),
    "C6": (f"у документов заявок один автор или тексты почти одинаковые (SimHash ≤ {rules.C6_SIMHASH_BITS} бит)",
           f"takliflar hujjatlarining muallifi bitta yoki matnlari deyarli bir xil (SimHash ≤ {rules.C6_SIMHASH_BITS} bit)",
           "одинаковые сметы и описания — признак общего исполнителя",
           "bir xil smeta va tavsiflar — umumiy ijroçi belgisi",
           "свойства файлов, совпадающие ошибки и опечатки",
           "fayl xususiyatlari, bir xil xato va imlo xatolari",
           "документ автор файл смета одинаков hujjat muallif fayl"),
    "C7": (f"две заявки поданы с разницей не больше {rules.C7_MINUTES} минут",
           f"ikki taklif {rules.C7_MINUTES} daqiqadan oshmagan farq bilan yuborilgan",
           "подача «пачкой» — заявки отправляет один человек",
           "«bir yóla» yuborish — takliflarni bitta odam jónatadi",
           "время подачи, IP и сертификаты ЭЦП",
           "yuborish vaqti, IP va ERI sertifikatlari",
           "минут время подачи одновременно daqiqa vaqt bir vaqtda"),
    "D1": (f"победитель зарегистрирован меньше {rules.D1_YOUNG} месяцев назад ({d1h} балл.); {d1} балл. — если меньше "
           f"{rules.D1_NEW} месяцев и уставный фонд не меньше {rules.D1_CAPITAL_SHARE:.0%} стартовой цены",
           f"ğolib {rules.D1_YOUNG} oydan kam vaqt oldin róyxatdan ótgan ({d1h} ball); {d1} ball — {rules.D1_NEW} oydan "
           f"kam va ustav fondi boşlanğiç narxning {rules.D1_CAPITAL_SHARE:.0%} dan kam bólmasa",
           "новая фирма без опыта и ресурсов выигрывает крупный лот",
           "tajriba va resurssiz yangi firma yirik lotni yutadi",
           "опыт, персонал, техника, кто учредители",
           "tajriba, xodimlar, texnika, muassislar kim",
           "новая фирма зарегистрирована однодневка yangi firma ro‘yxat"),
    "D2": ("ОКЭД победителя не подходит к категории работ",
           "ğolibning IFUT kodi iş toifasiga mos emas",
           "фирма-посредник выигрывает и отдаёт работы другим",
           "vositaçi firma yutib, işni boşqalarga beradi",
           "лицензии, виды деятельности, субподрядчиков",
           "litsenziyalar, faoliyat turlari, subpudratçilar",
           "окэд вид деятельности faoliyat turi ifut okved"),
    "D4": ("победитель в списке налоговых рисков на дату итогов",
           "ğolib natijalar sanasida soliq xavfi róyxatida",
           "риск фиктивной деятельности и ухода от налогов",
           "soxta faoliyat va soliqdan qoçiş xavfi",
           "статус в налоговом органе, отчётность",
           "soliq organidagi holati, hisobotlari",
           "налог список риск soliq xavf ro‘yxat"),
    "D5": (f"победитель получил больше {rules.D5_SHARE:.0%} объёма закупок заказчика за {rules.D5_DAYS} дней "
           f"(при {rules.D5_MIN_LOTS}+ лотах)",
           f"ğolib {rules.D5_DAYS} kunda buyurtmaçi xaridlari hajmining {rules.D5_SHARE:.0%} dan kópini olgan "
           f"({rules.D5_MIN_LOTS}+ lot bólsa)",
           "«свой» подрядчик у заказчика",
           "buyurtmaçining «óz» pudratçisi",
           "лоты заказчика за год, кто ещё участвовал",
           "buyurtmaçining yillik lotlari, yana kim qatnaşgan",
           "постоянный победитель заказчик доля doimiy g‘olib buyurtmachi ulush"),
    "D7": ("остаток по действующим договорам плюс новый лот больше выручки фирмы за прошлый год",
           "amaldagi şartnomalar qoldiği va yangi lot firma ótgan yilgi tuşumidan kóp",
           "фирма не потянет объём — риск срыва или перепродажи работ",
           "firma hajmni kótara olmaydi — işni buziş yoki qayta sotiş xavfi",
           "финотчётность, персонал, графики по другим договорам",
           "moliyaviy hisobot, xodimlar, boşqa şartnomalar jadvali",
           "нагрузка выручка возможност мощност yuk tushum imkoniyat"),
    "D8": (f"средний Балл 1 фирмы и связанных с ней фирм за {rules.D8_DAYS} дней ≥ {rules.D8_LOW:g} ({d8h} балл.) "
           f"или ≥ {rules.D8_HIGH:g} либо решение «confirmed» ({d8} балл.)",
           f"firma va unga boğliq firmalarning {rules.D8_DAYS} kundagi órtaça 1-bali ≥ {rules.D8_LOW:g} ({d8h} ball) "
           f"yoki ≥ {rules.D8_HIGH:g} yoki «confirmed» qarori ({d8} ball)",
           "повторные нарушения, в том числе через новую фирму того же директора",
           "takroriy qoidabuzarlik, şu jumladan şu direktorning yangi firmasi orqali",
           "прошлые решения инспекторов и лоты связанных фирм",
           "inspektorlarning oldingi qarorlari va boğliq firmalar lotlari",
           "репутация история прошлые решения reputatsiya tarix oldingi"),
    "B3": (f"цена договора после подписания выросла больше чем на {rules.B3_RISE:.0%}",
           f"imzodan keyin şartnoma narxi {rules.B3_RISE:.0%} dan kóp oşgan",
           "низкая цена на торгах, а потом «досогласование» — победа демпингом с последующим ростом",
           "savdoda past narx, keyin «qóşimça kelişuv» — demping bilan yutib, keyin oşiriş",
           "основания допсоглашений, акты и смета",
           "qóşimça kelişuvlar asoslari, dalolatnomalar va smeta",
           "допсоглашение рост цены договор qo‘shimcha kelishuv narx oshgan"),
    "B5": (f"{rules.B5_MIN_AGREEMENTS} и больше допсоглашений или продление срока",
           f"{rules.B5_MIN_AGREEMENTS} va undan kóp qóşimça kelişuv yoki muddat uzaytirilgan",
           "условия договора меняются после торгов, другие участники такого не получили",
           "şartnoma şartlari savdodan keyin ózgaradi, boşqa iştirokçilar buni olmagan",
           "причины продления и изменений, переписку с заказчиком",
           "uzaytiriş va ózgariş sabablari, buyurtmaçi bilan yozişmalar",
           "продление срок допсоглашения uzaytirish muddat kelishuv"),
    "C4": ("проигравший участник стал субподрядчиком победителя",
           "yutqazgan iştirokçi ğolibning subpudratçisi bólgan",
           "классическая «плата» за поддакивающую заявку",
           "«qóllab-quvvatlovçi» taklif uçun klassik «haq»",
           "договоры субподряда, суммы и даты",
           "subpudrat şartnomalari, summalar va sanalar",
           "субподряд проигра subpudrat yutqaz"),
    "C8": (f"между участниками {rules.C8_MIN_CONTACTS}+ звонков и сообщений за период лота",
           f"iştirokçilar orasida lot davrida {rules.C8_MIN_CONTACTS}+ qónğiroq va xabar",
           "участники согласовывали заявки",
           "iştirokçilar takliflarni kelişib olgan",
           "данные операторов связи запрашиваются только в рамках законной проверки с санкцией суда; в демо — синтетика",
           "aloqa operatorlari ma’lumotlari faqat sud ruxsati bilan qonuniy tekşiruvda sóraladi; demoda — sintetik",
           "звонки контакты переписка связь qo‘ng‘iroq xabar aloqa operator"),
    }

# Процедуры и общие вопросы: (id, заголовок ru, заголовок uz, текст ru, текст uz, ключевые слова)
_TOPICS = [
    ("methods", "Способы закупки и сроки подачи", "Xarid usullari va taklif muddatlari",
     [f"Конкурс (tender) — открытая процедура; в шкале минимум {rules.MIN_WORKING_DAYS['tender']} рабочих дней на подачу.",
      f"Отбор наилучших предложений (selection) и аукцион — минимум {rules.MIN_WORKING_DAYS['selection']} рабочих дней.",
      f"Строительные лоты на tender.mc.uz (Shaffof Qurilish) идут по своим правилам площадки, поэтому для них "
      f"проверка A3 срабатывает только при нереальном сроке — меньше {rules.MIN_WORKING_DAYS['construction']} рабочих дней.",
      "Основа — Закон «О государственных закупках» (в карточках — «DX qonuni», статьи 53, 58, 66)."],
     [f"Tender — oçiq tartib; şkalada taklif uçun kamida {rules.MIN_WORKING_DAYS['tender']} iş kuni.",
      f"Eng yaxşi takliflarni tanlaş (selection) va auksion — kamida {rules.MIN_WORKING_DAYS['selection']} iş kuni.",
      f"tender.mc.uz (Shaffof Qurilish) qurilişi lotlari maydonça qoidalari bilan ótadi, şuning uçun A3 faqat nereal "
      f"muddatda — {rules.MIN_WORKING_DAYS['construction']} iş kunidan kam bólsa işlaydi.",
      "Asos — «Davlat xaridlari tóğrisida»gi qonun (kartalarda «DX qonuni», 53, 58, 66-moddalar)."],
     "способ метод конкурс тендер отбор аукцион срок подачи сколько дней процедура usul tender tanlov auksion muddat "
     "necha kun tartib"),
    ("laws", "Законы, на которые опираются проверки", "Tekşiruvlar asoslangan qonunlar",
     [f"«DX qonuni» — {LAWS['DX qonuni'][0]}: участники, сроки, требования, цена, изменения договора "
      "(проверки A1, A3, A4, B4, D1, D2, D7, B3, B5).",
      f"«Raqobat qonuni» — {LAWS['Raqobat qonuni'][0]}, статья 19 о соглашениях конкурентов "
      "(C1, C2, C4, C6, C7, C8, D5).",
      f"«Soliq kodeksi» — {LAWS['Soliq kodeksi'][0]} (D4).",
      f"Точный действующий текст статей — на {LEX}. UzBrias показывает повод для проверки, а не правовую оценку."],
     [f"«DX qonuni» — {LAWS['DX qonuni'][1]}: iştirokçilar, muddatlar, talablar, narx, şartnoma ózgarişlari "
      "(A1, A3, A4, B4, D1, D2, D7, B3, B5).",
      f"«Raqobat qonuni» — {LAWS['Raqobat qonuni'][1]}, raqobatçilar kelişuvlari haqidagi 19-modda "
      "(C1, C2, C4, C6, C7, C8, D5).",
      f"«Soliq kodeksi» — {LAWS['Soliq kodeksi'][1]} (D4).",
      f"Moddalarning amaldagi aniq matni — {LEX} saytida. UzBrias tekşiruv uçun asos kórsatadi, huquqiy baho emas."],
     "закон статья кодекс правов норма lex qonun modda kodeks huquq raqobat dx"),
    ("levels", "Баллы и уровни риска", "Ballar va xavf darajalari",
     ["У лота два балла 0–100: Балл 1 — до подписания договора (14 проверок), Балл 2 — после (4 проверки).",
      f"Итог = больший из двух × {1 - rules.ML_POINTS / 100:.2f} + сигнал модели ставок C9 × {rules.ML_POINTS}; "
      "без сигнала C9 — просто больший из двух.".replace(".", ",", 1),
      "Уровни: " + ", ".join(f"{rules.LEVEL_NAMES[n][0]} ≥ {lo}" for n, lo in rules.LEVELS) + ".",
      "«Не посчитано» означает нехватку данных, а не нулевой риск."],
     ["Lotda ikki ball 0–100: 1-ball — şartnoma imzolangunça (14 tekşiruv), 2-ball — keyin (4 tekşiruv).",
      f"Yakuniy ball = ikkitasidan kattasi × {1 - rules.ML_POINTS / 100:.2f} + C9 takliflar modeli signali × "
      f"{rules.ML_POINTS}; C9 bólmasa — ikkitasidan kattasi.".replace(".", ",", 1),
      "Darajalar: " + ", ".join(f"{rules.LEVEL_NAMES[n][1]} ≥ {lo}" for n, lo in rules.LEVELS) + ".",
      "«Hisoblanmagan» — ma’lumot yetişmaydi degani, xavf nol degani emas."],
     "балл уровень срочно высокий средний низкий порог итог ball daraja shoshilinch yuqori o‘rta past chegara"),
    ("ml", "Сигнал модели ставок C9", "C9 takliflar modeli signali",
     ["C9 — модель градиентного бустинга по ценам ставок; объяснение вклада — SHAP.",
      "Обучена на открытых данных о сговорах Швейцарии, Японии и Италии; для узбекских лотов — справочно.",
      f"Даёт до {rules.ML_POINTS} баллов из 100 и считается, только если у участников есть 3+ совместных лота "
      "с разными ценами."],
     ["C9 — takliflar narxlari bóyiça gradient busting modeli; hissa izohi — SHAP.",
      "Şveytsariya, Yaponiya va Italiyaning ochiq ma’lumotlarida óqitilgan; ózbek lotlari uçun — ma’lumot uçun.",
      f"100 dan {rules.ML_POINTS} ballgaça beradi va iştirokçilarning turli narxli 3+ umumiy loti bólsagina "
      "hisoblanadi."],
     "c9 модель ml машинн обучени shap бустинг model mashina"),
    ("workflow", "Что делать инспектору с лотом из очереди", "Navbatdagi lot bilan inspektor nima qiladi",
     ["1. Открыть карточку лота: какие проверки сработали и на каких данных.",
      "2. Проверить первичные документы: протокол, заявки, смету, состав комиссии, договор и допсоглашения.",
      "3. Посмотреть связи фирм: общие лоты, учредители, субподряды.",
      "4. Запросы операторам связи (C8) — только в рамках законной проверки с санкцией суда.",
      "5. Записать решение: подтверждено, отклонено или предупреждение. Подтверждённые решения влияют на D8."],
     ["1. Lot kartasini oçiş: qaysi tekşiruvlar qaysi ma’lumotlarda işlagan.",
      "2. Birlamçi hujjatlarni tekşiriş: bayonnoma, takliflar, smeta, komissiya tarkibi, şartnoma va kelişuvlar.",
      "3. Firmalar boğliqligini kóriş: umumiy lotlar, muassislar, subpudratlar.",
      "4. Aloqa operatorlariga sórov (C8) — faqat sud ruxsati bilan qonuniy tekşiruvda.",
      "5. Qarorni yoziş: tasdiqlandi, rad etildi yoki ogohlantiriş. Tasdiqlangan qarorlar D8 ga ta’sir qiladi."],
     "что делать инспектор проверка порядок шаги решение жалоба inspektor nima qilish tartib qadam qaror"),
    ("collusion", "Какие бывают схемы сговора на торгах", "Savdolarda til biriktiriş sxemalari",
     ["Ротация побед: одни и те же фирмы выигрывают по очереди (C1, C2, C6, C7, D8).",
      "Подставные заявки: второй участник подаёт заведомо дорогую заявку, потом становится субподрядчиком (A1, C4).",
      "Свой человек в комиссии и требования под одну фирму (C1, A4, A3).",
      "Завышенная смета и рост цены после подписания (B4, B3, B5).",
      "Фирмы-однодневки и перепродажа работ (D1, D2, D4, D7)."],
     ["Ğalabalar rotatsiyasi: bir xil firmalar navbat bilan yutadi (C1, C2, C6, C7, D8).",
      "Soxta takliflar: ikkinçi iştirokçi ataylab qimmat taklif beradi, keyin subpudratçi bóladi (A1, C4).",
      "Komissiyadagi «óz odam» va bitta firma uçun talablar (C1, A4, A3).",
      "Oşirilgan smeta va imzodan keyin narx oşişi (B4, B3, B5).",
      "Bir kunlik firmalar va işni qayta sotiş (D1, D2, D4, D7)."],
     "схема сговор картель ротация подставн однодневк sxema til biriktirish kartel rotatsiya soxta"),
]

_ID_RE = re.compile(r"(?<![A-Za-z0-9])([ABCDabcd])\s?(\d)(?!\d)")
_TO_OLD = str.maketrans({"ş": "sh", "ç": "ch", "ó": "o‘", "ğ": "g‘", "Ş": "Sh", "Ç": "Ch", "Ó": "O‘", "Ğ": "G‘"})


def _norm(text: str) -> str:
    t = (text or "").translate(_TO_OLD).replace("’", "‘").replace("'", "‘").replace("`", "‘")
    return t.lower()


def check_card(cid: str) -> dict:
    c = rules.CHECKS[cid]
    th_ru, th_uz, why_ru, why_uz, todo_ru, todo_uz, _ = _checks()[cid]
    phase = "1" if c.phase == rules.DURING else "2"
    return {"id": cid, "kind": "check", "stage": phase, "points": c.points, "enabled": c.enabled,
            "title": {"ru": c.title_ru, "uz": c.title_uz}, "law": c.law,
            "threshold": {"ru": th_ru, "uz": th_uz}, "why": {"ru": why_ru, "uz": why_uz},
            "verify": {"ru": todo_ru, "uz": todo_uz}}


def topic_card(tid: str) -> dict:
    t = next(x for x in _TOPICS if x[0] == tid)
    return {"id": t[0], "kind": "topic", "title": {"ru": t[1], "uz": t[2]}, "text": {"ru": t[3], "uz": t[4]}}


def search(query: str, limit: int = 3) -> list[dict]:
    """Карточки по вопросу: сначала явно названные проверки (A1…D8), затем темы и проверки по ключевым словам."""
    q = _norm(query)
    ids = []
    for m in _ID_RE.finditer(query or ""):
        cid = (m.group(1) + m.group(2)).upper()
        if cid in rules.CHECKS and cid not in ids:
            ids.append(cid)
    out = [check_card(c) for c in ids]
    if re.search(r"(?<![a-z0-9])c\s?9(?!\d)", q):
        out.append(topic_card("ml"))
    if out:
        return out[:max(limit, len(ids))]
    scored = []
    for tid, *_, kw in _TOPICS:
        s = sum(1 for w in kw.split() if w in q)
        if s:
            scored.append((s + 0.5, "topic", tid))
    for cid, row in _checks().items():
        c = rules.CHECKS[cid]
        s = sum(1 for w in row[6].split() if len(w) > 2 and w in q)
        s += sum(1 for w in re.findall(r"\w{5,}", _norm(c.title_ru + " " + c.title_uz)) if w in q)
        if s:
            scored.append((s, "check", cid))
    scored.sort(key=lambda x: -x[0])
    return [topic_card(i) if k == "topic" else check_card(i) for _, k, i in scored[:limit]]


def overview() -> list[dict]:
    return [check_card(cid) for cid in rules.CHECKS]


def get_knowledge(query: str = "", check_id: str | None = None) -> dict:
    """Инструмент для чата: карточки справочника по вопросу или номеру проверки."""
    if check_id and check_id.upper() in rules.CHECKS:
        cards = [check_card(check_id.upper())]
    else:
        cards = search(query)
    return {"query": query, "found": bool(cards), "cards": cards or [topic_card("laws"), topic_card("levels")],
            "all_checks": [{"id": c.id, "title": c.title_ru, "law": c.law, "points": c.points, "enabled": c.enabled}
                           for c in rules.CHECKS.values()],
            "law_texts": LEX, "note": "Справка, не юридическая консультация; решение принимает инспектор.",
            "sources": ["/how"]}
