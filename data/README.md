# data — данные

- `synthetic/` — синтетический демо-набор: все фирмы, лица и лоты выдуманы (описание — `synthetic/README.md`).
  Используется по умолчанию.
- `Uzbek_BRIAS_Data/` — инструменты и документация открытых данных площадки Shaffof Qurilish.
  Скачанные данные (`Uzbek_BRIAS_Data/data/external/`) в git не попадают: в них названия и контакты реальных фирм.

Выходы пайплайна (`ML/artifacts_synthetic/`, `ML/artifacts/`) собираются командой `python -m bidrig.pipeline` и тоже
не хранятся в git.
