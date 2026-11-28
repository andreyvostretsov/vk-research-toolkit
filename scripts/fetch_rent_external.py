"""Собрать внешние ряды для раздела «почему» в тетради аренды Красноярска.

Источники: Банк России (ключевая ставка, ставки по ипотеке по регионам) и
Росстат (месячная инфляция и годовой ввод жилья по регионам). Скачанные
исходники кладутся в `raw/`, разобранные ряды — рядом, в `external/`. Исходники
в репозиторий не попадают: их пересобирает эта же команда.

    python scripts/fetch_rent_external.py
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rent import external  # noqa: E402

USER_AGENT = "Mozilla/5.0 (research; rent-project)"

CBR_PAGE = "https://www.cbr.ru/hd_base/KeyRate/"
CBR_RATES = "https://www.cbr.ru/vfs/statistics/BankSector/Mortgage/02_08_Rates_housing.xlsx"
ROSSTAT_PRICE_PAGE = "https://rosstat.gov.ru/statistics/price"
ROSSTAT_CONSTRUCTION_PAGE = "https://rosstat.gov.ru/folder/14458"
ROSSTAT_CPI = "https://rosstat.gov.ru/storage/mediabank/ipc_RF_fo_sub_10-2026.xlsx"
ROSSTAT_HOUSING = "https://rosstat.gov.ru/storage/mediabank/Vvod_jil_dom_RF_2025.xls"
CPI_LINK_RE = re.compile(r"/storage/mediabank/(ipc_RF_fo_sub_(\d{2})-(\d{4})\.xlsx)")
HOUSING_LINK_RE = re.compile(r"/storage/mediabank/(Vvod_jil_dom_RF_(\d{4})\.xls)")

KEY_PAGE_QUERY = "?UniDbQuery.Posted=True&UniDbQuery.From=01.09.2021&UniDbQuery.To=31.12.2026"


def download(url: str, path: Path) -> Path:
    """Скачать файл один раз: повторный запуск берёт кэш из `raw/`."""
    if path.is_file() and path.stat().st_size > 1000:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    root = "/".join(url.split("/")[:3])
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Referer": root})
    with urllib.request.urlopen(request, timeout=180) as response:
        path.write_bytes(response.read())
    return path


def latest_file(page_url: str, pattern: re.Pattern[str], known: str) -> str:
    """Найти на странице Росстата самую свежую версию файла.

    Имена файлов версионированы (месяц у инфляции, год у ввода жилья), поэтому
    жёсткая ссылка протухла бы после следующей публикации. Если страница не
    отдалась или ссылок не нашлось, остаётся известная ссылка `known`.
    """
    try:
        request = urllib.request.Request(page_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(request, timeout=90) as response:
            html = response.read().decode("utf-8", errors="replace")
    except Exception:
        return known
    matches = pattern.findall(html)
    if not matches:
        return known
    name = max(matches, key=lambda hit: [int(part) for part in hit[1:]])[0]
    return "https://rosstat.gov.ru/storage/mediabank/" + name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "projects/krasnoyarsk_rent/data/rent/external"))
    parser.add_argument("--force", action="store_true", help="перекачать исходники")
    args = parser.parse_args(argv)

    out = Path(args.out)
    raw = out / "raw"
    if args.force and raw.is_dir():
        for item in raw.iterdir():
            item.unlink()

    page = download(CBR_PAGE + KEY_PAGE_QUERY, raw / "keyrate.html")
    rates = download(CBR_RATES, raw / "02_08_Rates_housing.xlsx")
    cpi_url = latest_file(ROSSTAT_PRICE_PAGE, CPI_LINK_RE, ROSSTAT_CPI)
    housing_url = latest_file(ROSSTAT_CONSTRUCTION_PAGE, HOUSING_LINK_RE, ROSSTAT_HOUSING)
    cpi_file = download(cpi_url, raw / cpi_url.rsplit("/", 1)[-1])
    housing = download(housing_url, raw / housing_url.rsplit("/", 1)[-1])

    key_monthly = external.monthly_from_daily(
        external.parse_key_rate_html(page.read_text(encoding="utf-8", errors="replace"))
    )
    key_monthly.to_csv(out / external.KEY_RATE, index=False, encoding="utf-8")

    rate = external.parse_cbr_monthly(
        pd.read_excel(rates, sheet_name="ставка в рублях", header=None)
    ).rename(columns={"value": "rate_pct"})
    rate.to_csv(out / external.MORTGAGE_RATE, index=False, encoding="utf-8")

    book = pd.ExcelFile(cpi_file)
    frames = {name: pd.read_excel(cpi_file, sheet_name=name, header=None) for name in book.sheet_names}
    cpi = external.parse_cpi_frames(frames)
    cpi.to_csv(out / external.CPI, index=False, encoding="utf-8")

    area = external.parse_housing_annual(pd.read_excel(housing, sheet_name="1", header=None))
    area.to_csv(out / external.HOUSING, index=False, encoding="utf-8")

    (out / external.SOURCES).write_text(
        _sources(key_monthly, rate, cpi, area, cpi_url, housing_url), encoding="utf-8"
    )
    print(f"готово: {out}")
    print(f"  ключевая ставка: {len(key_monthly)} мес.")
    print(f"  ставка по ипотеке: {len(rate)} мес.")
    print(f"  инфляция: {len(cpi)} мес.")
    print(f"  ввод жилья: {len(area)} лет")
    return 0


def _sources(
    key: pd.DataFrame,
    rate: pd.DataFrame,
    cpi: pd.DataFrame,
    area: pd.DataFrame,
    cpi_url: str,
    housing_url: str,
) -> str:
    return "\n".join(
        [
            "# Внешние ряды",
            "",
            f"Скачано {date.today().isoformat()} скриптом `scripts/fetch_rent_external.py`.",
            "",
            "| Файл | Что это | Единица | Период | Источник |",
            "| --- | --- | --- | --- | --- |",
            f"| `{external.KEY_RATE}` | ключевая ставка Банка России, средняя за месяц | % годовых | {key['month'].iloc[0]}…{key['month'].iloc[-1]} | {CBR_PAGE} |",
            f"| `{external.MORTGAGE_RATE}` | средневзвешенная ставка по ипотеке, Красноярский край | % годовых | {rate['month'].iloc[0]}…{rate['month'].iloc[-1]} | {CBR_RATES}, лист «ставка в рублях» |",
            f"| `{external.CPI}` | ИПЦ на товары и услуги, Красноярский край, к предыдущему месяцу | % | {cpi['month'].iloc[0]}…{cpi['month'].iloc[-1]} | {cpi_url} |",
            f"| `{external.HOUSING}` | введено жилья, Красноярский край | млн кв. м | {area['year'].iloc[0]}…{area['year'].iloc[-1]} | {housing_url}, лист «1» |",
            "",
            "## Как считано",
            "",
            "- Ключевая ставка: решение действует до следующего, поэтому ставка разнесена",
            "  по дням вперёд и усреднена по календарному месяцу.",
            "- Ипотека: строка «Красноярский край» из региональной таблицы ЦБ, месяцы подряд",
            "  с января 2019 года.",
            "- Инфляция: месячные индексы к предыдущему месяцу; в панели они сцепляются",
            "  в накопленный индекс с января 2022 года, раньше Росстат эти листы не публикует.",
            "- Ввод жилья: только годовые значения, помесячной региональной статистики",
            "  в открытом доступе нет, поэтому ряд идёт отдельно от месячных корреляций.",
            "",
            "Исходники лежат в `raw/` и не коммитятся.",
            "",
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())
