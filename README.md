# CATALONIA ECO-INTELLIGENCE

Навчальний Data Science-проєкт: аналіз спостережень рослин у Каталонії,
лісових пожеж і попередніх тенденцій поширення.

## Важливо про методологію

- GBIF містить записи спостережень, а не перепис чисельності рослин.
- Кількість записів залежить від активності спостерігачів, оцифрування та джерел.
- Прогноз у першій версії — лише лінійна екстраполяція кількості комарок,
  у яких є записи GBIF. Це НЕ прогноз популяції рослин.
- Запити для `Opuntia` і `Carpobrotus` зроблені на рівні роду (GENUS), а не виду.
- Перед екологічними висновками статус кожного таксона потрібно звірити з EXOCAT.
- Дані про пожежі в цьому наборі охоплюють 2011–2024 роки.

## 1. Встановлення в Thonny

1. Створи папку `CATALONIA_ECO_INTELLIGENCE` на комп'ютері.
2. Розпакуй у неї цей ZIP.
3. Відкрий Thonny.
4. Встанови пакети через Tools → Manage packages:
   `pandas`, `numpy`, `requests`, `plotly`, `streamlit`, `geopandas`, `shapely`,
   `scikit-learn`.
5. Переконайся, що Thonny використовує Python environment, у який встановлено пакети.

Альтернатива — у системному терміналі в папці проєкту:

```bash
python -m pip install -r requirements.txt
```

## 2. Завантаження та підготовка даних

У Thonny відкрий `analysis/data_pipeline.py` і натисни Run.

Або в терміналі, перебуваючи в кореневій папці проєкту:

```bash
python analysis/data_pipeline.py
```

Скрипт завантажить:
- офіційний набір пожеж Каталонії 2011–2024;
- GeoJSON меж комарок;
- координатні записи GBIF для видів/родів зі `species_registry.csv`;
- відфільтрує GBIF-точки за офіційними межами комарок.

Результати з'являться у `data/processed/`.

**Перше завантаження може тривати кілька хвилин.** Для GBIF API потрібне інтернет-з'єднання.

## 3. Запуск локального Streamlit-сайту

Thonny — редактор і середовище запуску Python. Streamlit-сайт запускається окремою командою в терміналі.

Відкрий Terminal / Command Prompt, перейди до папки проєкту та виконай:

```bash
python -m streamlit run app.py
```

Після запуску Streamlit покаже локальну адресу, зазвичай:

`http://localhost:8501`

## 4. Публікація через GitHub і Streamlit Community Cloud

1. Створи репозиторій на GitHub.
2. Завантаж `app.py`, `analysis/`, `requirements.txt`, `README.md`,
   `species_registry.csv`.
3. Не додавай великі файли з `data/raw/` та `data/processed/`, якщо вони
   перевищують ліміти GitHub. Додай їх до `.gitignore`.
4. Відкрий Streamlit Community Cloud і під'єднай GitHub.
5. Вибери репозиторій, гілку `main` та головний файл `app.py`.
6. Натисни Deploy.

Примітка: для хмарного запуску дані мають бути доступні застосунку.
У цій стартовій версії `app.py` читає локальні CSV. Тому перед публікацією
потрібно або додати компактні підготовлені CSV до репозиторію, або перенести
завантаження/кешування в окрему функцію запуску. Не завантажуй у GitHub
великі GBIF-файли без перевірки розміру.

## 5. Джерела

- GBIF: https://www.gbif.org/
- GBIF API docs: https://techdocs.gbif.org/en/openapi/v1/occurrence
- EXOCAT: https://exocatdb.creaf.cat/base_dades/
- Forest fires 2011–2024: https://analisi.transparenciacatalunya.cat/d/bks7-dkfd
- Comarca boundaries: https://analisi.transparenciacatalunya.cat/d/aasi-gwnd
- Catalan Forest Laboratory: https://laboratoriforestal.creaf.cat/en/
- geoSABINA (Scientific Data, 2026): https://www.nature.com/articles/s41597-026-06757-8

## Наступні наукові кроки

1. Перевірити якість GBIF-записів (coordinate uncertainty, basis of record,
   датування, дублікати).
2. Додати зусилля спостереження як контрольну змінну.
3. Завантажити кліматичні змінні з Meteocat або CREAF Forest Lab.
4. Додати DEBOSCAT як незалежний індикатор погіршення стану лісів.
5. Виконати часову та просторову валідацію моделей.
6. Лише після цього формувати сильніші висновки про ризик екосистем.
