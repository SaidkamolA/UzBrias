"""Генератор обучающих фраз классификатора намерений: app/intents/train.csv и test.csv.

    python -m app.intents.make_data

Фразы — шаблоны на русском и узбекском (латиница: sh, ch, o‘, g‘;
ş ç ó ğ классификатор приводит к ним сам) с разными номерами лотов, ИНН, регионами и
периодами. Номера и ИНН выдуманные. Отложенная выборка (test.csv) — 20 % фраз каждого класса, seed фиксирован.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 7

REGIONS_RU = ["Ташкентской области", "Самаркандской области", "Ферганской области", "Бухарской области",
              "Каракалпакстане", "городе Ташкенте", "Андижанской области", "Хорезмской области",
              "Кашкадарьинской области", "Навоийской области"]
REGIONS_UZ = ["Toshkent viloyatida", "Samarqand viloyatida", "Farg‘ona viloyatida", "Buxoro viloyatida",
              "Qoraqalpog‘istonda", "Toshkent shahrida", "Andijon viloyatida", "Xorazm viloyatida",
              "Qashqadaryo viloyatida", "Navoiy viloyatida"]
CHECK_IDS = ["A1", "A3", "A4", "B3", "B4", "B5", "C1", "C2", "C4", "C6", "C7", "C8", "D1", "D2", "D4", "D5", "D7",
             "D8"]
CUSTOMERS = ["Sharq Yulduzi", "Yashil Vodiy", "Bunyodkor Makon", "Istiqbol Makoni", "Zamin Obod", "Yangi Hayot"]

T: dict[str, list[str]] = {
    "explain_lot": [
        "Почему лот {lot} в очереди?", "Объясни лот {lot}", "Почему у {lot} такой высокий балл?",
        "За что {lot} получил баллы?", "Какие признаки сработали в лоте {lot}?", "Объясни простыми словами {lot}",
        "Почему {lot} помечен как срочный?", "Что подозрительного в лоте {lot}?", "Разбери балл лота {lot}",
        "Откуда у лота {lot} баллы риска?", "Почему лот {lot} надо проверить?", "Какой уровень у {lot} и почему?",
        "{lot} loti nima uchun navbatda?", "{lot} lotini tushuntir", "Nega {lot} loti yuqori ball olgan?",
        "{lot} lotida qaysi belgilar ishladi?", "{lot} lotining ballini oddiy so‘zlar bilan tushuntir",
        "Nima uchun {lot} shoshilinch deb belgilangan?", "{lot} lotida nima shubhali?",
        "{lot} lotini nega tekshirish kerak?",
    ],
    "lot_participants": [
        "Кто участвовал в {lot} и кто выиграл?", "Участники лота {lot}", "Кто победил в лоте {lot}?",
        "Какие ставки были в {lot}?", "Покажи заявки по лоту {lot}", "Сколько участников было в {lot}?",
        "Кто подавал заявки на {lot}?", "Какая цена победителя в {lot}?", "Покажи карточку лота {lot}",
        "Стартовая цена и победитель лота {lot}", "Кто заказчик лота {lot}?",
        "{lot} lotida kim qatnashgan va kim yutgan?", "{lot} lotining ishtirokchilari", "{lot} lotida kim g‘olib?",
        "{lot} lotida qanday takliflar bo‘lgan?", "{lot} bo‘yicha takliflarni ko‘rsat",
        "{lot} lotida nechta ishtirokchi bo‘lgan?", "{lot} lotida g‘olib narxi qancha?",
        "{lot} lotining buyurtmachisi kim?",
    ],
    "company_profile": [
        "Где ещё участвовала фирма {inn}?", "Расскажи о компании {inn}", "Профиль фирмы {inn}",
        "Сколько побед у {inn}?", "В каких лотах участвовала {inn}?", "Покажи историю участия компании {inn}",
        "Сколько заявок подала фирма {inn}?", "С кем чаще всего участвует {inn}?", "Кто такая компания {inn}?",
        "У каких заказчиков выигрывает {inn}?", "Информация по ИНН {inn}",
        "{inn} firmasi yana qayerda qatnashgan?", "{inn} kompaniyasi haqida ma’lumot", "{inn} firmasi profili",
        "{inn} nechta g‘alaba qozongan?", "{inn} qaysi lotlarda qatnashgan?", "{inn} STIR bo‘yicha ma’lumot",
        "{inn} kim bilan ko‘proq qatnashadi?", "{inn} qaysi buyurtmachilardan yutadi?",
    ],
    "company_pairs": [
        "Где вместе участвовали {inn} и {inn2}?", "Общие лоты {inn} и {inn2}", "{inn} и {inn2} встречались в торгах?",
        "Сколько раз {inn} и {inn2} подавали заявки вместе?", "Кто выигрывал, когда участвовали {inn} и {inn2}?",
        "Покажи лоты, где были обе фирмы {inn} и {inn2}", "История совместного участия {inn} и {inn2}",
        "Чередуются ли победы у {inn} и {inn2}?", "В каких лотах пересекались {inn} и {inn2}?",
        "{inn} va {inn2} qayerda birga qatnashgan?", "{inn} va {inn2} umumiy lotlari",
        "{inn} va {inn2} necha marta birga taklif bergan?", "{inn} va {inn2} birga qatnashganda kim yutgan?",
        "{inn} va {inn2} qaysi lotlarda uchrashgan?", "{inn} bilan {inn2} birga qatnashgan lotlar",
    ],
    "top_pairs_customer": [
        "Самые частые пары у заказчика {cust}", "Какие фирмы чаще всего участвуют вместе у {cust}?",
        "Частые пары участников у заказчика {cust}", "Кто постоянно ходит парами в закупках {cust}?",
        "Топ пар компаний у {cust}", "Самые частые пары участников", "Какие пары фирм встречаются чаще всего?",
        "Покажи частые пары по всей базе", "Пары, которые часто участвуют вместе",
        "{cust} buyurtmachisida eng ko‘p birga qatnashgan juftlar", "{cust} buyurtmachisida tez-tez uchraydigan juftlar",
        "Qaysi firmalar {cust} xaridlarida ko‘p birga qatnashadi?", "Eng ko‘p birga qatnashgan firmalar juftlari",
        "Tez-tez birga qatnashadigan juftlarni ko‘rsat", "{cust} buyurtmachisidagi top juftlar",
    ],
    "search_lots": [
        "Покажи срочные лоты в {region_ru}", "Найди лоты по ремонту школ в {region_ru}", "Какие лоты в {region_ru}?",
        "Лоты дороже 1 млрд сум в {region_ru}", "Найди лоты заказчика {cust}", "Покажи лоты с высоким уровнем",
        "Список лотов по капремонту", "Найди лоты по строительству дорог", "Какие лоты требуют проверки в {region_ru}?",
        "Покажи последние лоты в {region_ru}", "Лоты со средним уровнем риска в {region_ru}",
        "{region_uz} shoshilinch lotlarni ko‘rsat", "{region_uz} maktab ta’mirlash lotlarini top",
        "{region_uz} qaysi lotlar bor?", "{cust} buyurtmachisining lotlarini top", "Yuqori darajadagi lotlarni ko‘rsat",
        "Kapital ta’mirlash lotlari ro‘yxati", "{region_uz} tekshirish kerak bo‘lgan lotlar",
        "Yo‘l qurilishi bo‘yicha lotlarni top",
    ],
    "stats": [
        "Сколько лотов с 2 участниками по регионам за {year} год?", "Сколько лотов в {region_ru} за {year} год?",
        "Сумма стартовых цен по регионам", "Средняя скидка победителя по месяцам",
        "Сколько срочных лотов по регионам?", "Распределение лотов по уровням риска",
        "Средний балл по категориям", "Какая доля лотов с одним участником?", "Сколько всего лотов за {year} год?",
        "Сумма цен победителей по заказчикам", "Медианная скидка в {region_ru}", "Сколько лотов по месяцам в {year}?",
        "{year} yilda viloyatlar bo‘yicha 2 ishtirokchili lotlar soni", "{region_uz} {year} yilda nechta lot bo‘lgan?",
        "Viloyatlar bo‘yicha boshlang‘ich narxlar yig‘indisi", "Oylar bo‘yicha g‘olibning o‘rtacha chegirmasi",
        "Daraja bo‘yicha lotlar taqsimoti", "Toifalar bo‘yicha o‘rtacha ball", "Nechta shoshilinch lot bor?",
        "{year} yilda jami nechta lot?",
    ],
    "methodology": [
        "Какие модели использует UzBrias и насколько они точны?", "Как считается балл?", "Какие признаки в шкале?",
        "Что такое Балл 1 и Балл 2?", "Какие пороги у уровней риска?", "На каких данных обучена модель?",
        "Какая точность у модели ставок?", "Сколько баллов даёт ML?",
        "Как работает UzBrias?", "Что такое ROC-AUC модели?", "Как считается итоговый балл лота?",
        "UzBrias qaysi modellardan foydalanadi va ular qanchalik aniq?", "Ball qanday hisoblanadi?",
        "Shkalada qaysi belgilar bor?", "1-ball va 2-ball nima?", "Daraja chegaralari qanday?",
        "Model qaysi ma’lumotlarda o‘qitilgan?", "Takliflar modelining aniqligi qanday?",
        "UzBrias qanday ishlaydi?", "Lotning yakuniy bali qanday hisoblanadi?",
    ],
    "law": [
        "Что означает проверка {chk}?", "Какая статья закона у признака {chk}?", "Что такое {chk} и какой порог?",
        "Какие статьи закона в основе проверок?", "Сколько рабочих дней даётся на подачу заявок?",
        "Какой минимальный срок подачи заявок на конкурсе?", "Какие способы закупки бывают?",
        "Чем конкурс отличается от отбора?", "Что говорит закон о государственных закупках про сроки?",
        "Можно ли члену комиссии быть связанным с участником?", "Что запрещает закон о конкуренции?",
        "Что делать инспектору с лотом из очереди?", "Какие бывают схемы сговора на торгах?",
        "Можно ли поднимать цену договора после подписания?", "Что такое субподряд проигравшего?",
        "Когда можно запросить звонки участников?", "Что значит заточенные требования?",
        "Почему новая фирма — это риск?", "Что такое постоянный победитель?", "Какой закон нарушает картель?",
        "Как проверить, что требования написаны под одну фирму?", "Объясни признак {chk} простыми словами",
        "{chk} tekshiruvi nimani bildiradi?", "{chk} belgisi qaysi qonun moddasiga asoslangan?",
        "{chk} nima va chegarasi qanday?", "Tekşiruvlar qaysi qonun moddalariga asoslangan?",
        "Takliflar berish uchun necha ish kuni beriladi?", "Tenderda minimal muddat qancha?",
        "Qanday xarid usullari bor?", "Tender tanlovdan nimasi bilan farq qiladi?",
        "Davlat xaridlari to‘g‘risidagi qonun muddatlar haqida nima deydi?",
        "Komissiya a’zosi ishtirokchi bilan bog‘liq bo‘lishi mumkinmi?", "Raqobat qonuni nimani taqiqlaydi?",
        "Navbatdagi lot bilan inspektor nima qiladi?", "Savdolarda qanday til biriktirish sxemalari bor?",
        "Shartnoma narxini imzodan keyin oshirish mumkinmi?", "Yutqazgan ishtirokchi subpudratchi bo‘lsa nima bo‘ladi?",
        "Yangi firma nega xavfli?", "Doimiy g‘olib nima degani?", "Qonun bo‘yicha taklif muddati qancha?",
        "Davlat xaridlari tóğrisidagi qonun", "Tekşiruv {chk} nima?", "Xarid usullari va muddatlari",
    ],
    "unknown": [
        "Какая завтра погода?", "Расскажи анекдот", "Кто выиграл чемпионат мира по футболу?", "Напиши стихотворение",
        "Как приготовить плов?", "Привет", "Сколько будет 2+2?", "Переведи на английский слово дом",
        "Напиши код на Python", "Кто президент Франции?", "Посоветуй фильм", "Как дела?", "Что ты умеешь?",
        "Ertaga ob-havo qanday?", "Latifa aytib ber", "Salom", "Palov qanday tayyorlanadi?", "She’r yoz",
        "Qanday film ko‘rsam bo‘ladi?", "Ishlaring qalay?", "Futbol bo‘yicha jahon chempioni kim?",
        "Python’da kod yoz", "Inglizchaga tarjima qil",
    ],
}


def _fill(tpl: str, rnd: random.Random) -> str:
    lot = rnd.choice([f"SYN-{rnd.randint(1, 1500):06d}", f"MC-{rnd.randint(200000, 399999)}",
                      f"SYN-{rnd.randint(1, 1500):06d}", f"syn-{rnd.randint(1, 1500):06d}"])
    return tpl.format(lot=lot, inn=str(rnd.randint(900_000_000, 999_999_999)),
                      inn2=str(rnd.randint(900_000_000, 999_999_999)), region_ru=rnd.choice(REGIONS_RU),
                      region_uz=rnd.choice(REGIONS_UZ), cust=rnd.choice(CUSTOMERS), year=rnd.choice([2025, 2026]),
                      chk=rnd.choice(CHECK_IDS))


def build(per_class: int = 56) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    rnd = random.Random(SEED)
    train, test = [], []
    for intent, tpls in T.items():
        phrases: list[str] = []
        i = 0
        while len(phrases) < per_class:
            p = _fill(tpls[i % len(tpls)], rnd)
            if rnd.random() < 0.3:
                p = p.lower()
            if rnd.random() < 0.2:
                p = p.rstrip("?")
            if p not in phrases:
                phrases.append(p)
            i += 1
        rnd.shuffle(phrases)
        cut = int(len(phrases) * 0.8)
        train += [(p, intent) for p in phrases[:cut]]
        test += [(p, intent) for p in phrases[cut:]]
    return train, test


def write(rows: list[tuple[str, str]], path: Path) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["text", "intent"])
        w.writerows(rows)


def main() -> None:
    train, test = build()
    write(train, HERE / "train.csv")
    write(test, HERE / "test.csv")
    print(f"train.csv: {len(train)} фраз, test.csv: {len(test)} фраз, классов: {len(T)}")


if __name__ == "__main__":
    main()
