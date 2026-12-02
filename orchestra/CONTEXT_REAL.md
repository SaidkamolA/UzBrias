# Реальные данные (раздел для CONTEXT.md, второй этап)

В корне репозитория лежит `Uzbek_BRIAS_Data/` — реальные данные под AI-10. **Это основной источник; синтетика (`bidrig/synth.py`) остаётся только для тестов.** Сначала прочитай `Uzbek_BRIAS_Data/README.md`, `HACKATHON_GUIDE.md`, `docs/PROJECT_NOTES.md`, `evidence/coverage.md`. Файлы в `Uzbek_BRIAS_Data/` не изменять.

## Узбекские данные (Shaffof Qurilish, tender.mc.uz)
- `data/processed/tenders.csv` — 5 448 лотов: tender_id (MC-…), lot_number, title, customer_stir, customer_name, region, category, lot_type, starting_price_uzs, published_date, award_date, winner_stir, winning_price_uzs, portal_bidders, status, cohort, bid_coverage, source_url, protocol_url.
- `data/processed/bids.csv` — 871 заявка: tender_id, company_stir, bid_price_uzs, is_winner, is_reserve, is_disqualified, submitted_date, source_url.
- `data/processed/companies.csv` — 104 компании по company_stir (ИНН): company_name, region, address, location_status…
- `data/processed/company_links.csv` — пары co_bid: company_a_stir, company_b_stir, joint_tender_count, first_seen, last_seen.
- `data/processed/features.parquet` — признаки на лот: n_bidders, cv_bids, rel_distance, rel_distance_vs_history, discount, group_repeat, winner_rotation, linked_bidders (пусто).
- Полные заявки только у 120 лотов: `cohort == "catalog_2026" & bid_coverage == "complete"`. STIR и номера лотов — строки.
- **Меток сговора по Узбекистану нет.** Результат на узбекских данных — приоритизация для проверки, не точность.
- **Ловушка:** скидка ≈5% в 115 из 120 лотов — это законный предел скидки (постановление № 46, прил. 2: 5/10/15/20% в зависимости от суммы). Одинаковая цена на пределе — НЕ самостоятельный сигнал. Сигналы: повтор того же состава участников у того же заказчика, один и тот же победитель/чередование, «прикрывающая» ставка на стартовой цене, история пары.
- Демо-кейс: лот `MC-293439` — пара компаний, 5 лотов (`MC-291884`, `MC-293441`, `MC-293435`, `MC-293433`, `MC-293439`), где одна ставит стартовую цену, другая на 5% ниже и выигрывает. Система обязана его находить в топе.
- Каждый сигнал показывать рядом с `protocol_url`/`source_url`. Названия компаний можно показывать, на графиках для слайдов — коды C001…

## Размеченный бенчмарк (Mendeley, Imhof/Wallimann/Huber)
`Uzbek_BRIAS_Data/data/raw/benchmark/`: `Swissdata.csv` (1 542), `Japanesedata.csv` (2 000), `Italiandata.csv` (20 252, одна строка без метки — исключить), `ReadMe.txt`, `Code_Imhof_Wallimann.R`, `SOURCE.md`.
- Единица наблюдения — **коалиция из 3 фирм** (`idfirm_`), признаки — min/max/mean/median по совместным тендерам скринингов: cvbid, skew1, D, RD1, RDnorm, RDalter, Diffperc, Spread, Kolmo_stat; `number_project`; метка `cartelperiod`.
- Определения скринингов — в R-коде авторов; повторить их на узбекских ставках точно так же.
- Честная валидация: leave-one-country-out (обучение на двух странах, тест на третьей) + внутри страны GroupKFold по фирмам.
