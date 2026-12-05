"""Отчёт: таблицы, графики и README в каталог вывода."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any, Sequence

import matplotlib

# В ноутбуке Agg отключил бы inline-графики; в консоли файлы надо рисовать без окна.
if "IPython" not in sys.modules:
    matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

if TYPE_CHECKING:  # Styler тянет jinja2, а он нужен только для подсветки строк
    from pandas.io.formats.style import Styler

from .aggregate import (  # noqa: E402
    MIN_DISTRICT_ADS,
    composition_table,
    district_table,
    index_table,
    monthly_table,
    rooms_table,
    seasonality_table,
)
from .clean import clean_ads  # noqa: E402
from .config import ConfigError  # noqa: E402
from .decompose import decompose_gap  # noqa: E402
from .diffwords import DIFF_COLUMNS, differential_phrases  # noqa: E402
from .hedonic import area_curve, effect_table, motive_effects, rooms_premium  # noqa: E402
from .motives import (  # noqa: E402
    FREE,
    MOTIVE_CODES,
    MOTIVE_TITLES,
    RESTRICTION,
    add_motives_column,
    motive_matrix,
    motive_shares,
    text_kind,
)

ADS_FILE = "ads.csv"
HIGHLIGHT = "font-weight: bold; background-color: #fff3cd"

VALIDATION_MONTHS = tuple(f"{year}-{month:02d}" for year in (2025, 2026) for month in range(1, 13))
VALIDATION_COLUMNS = ["group_screen", "scope", "month", "n", "median"]
UNKNOWN_STREETS_COLUMNS = ["street", "count"]
STREET_IN_TEXT_RE = re.compile(
    r"(?:\bул\.?|\bулица)\s+([а-яёa-z][а-яёa-z\-]{2,})", re.IGNORECASE
)


def unknown_streets_table(ads: pd.DataFrame) -> pd.DataFrame:
    """Улицы из объявлений без определённого района — очередь на пополнение словаря."""
    if ads.empty or "text" not in ads.columns:
        return pd.DataFrame(columns=UNKNOWN_STREETS_COLUMNS)
    district = ads["district"] if "district" in ads.columns else pd.Series([None] * len(ads))
    texts = ads.loc[district.isna(), "text"]
    counts: Counter[str] = Counter()
    for text in texts:
        if not isinstance(text, str):
            continue
        for match in STREET_IN_TEXT_RE.finditer(text):
            counts[match.group(1).lower()] += 1
    rows = [{"street": street, "count": count} for street, count in counts.most_common()]
    return pd.DataFrame(rows, columns=UNKNOWN_STREETS_COLUMNS)


def _write_csv(frame: pd.DataFrame, path: Path) -> Path:
    frame.to_csv(path, index=False, encoding="utf-8")
    return path


def _clean_mask(ads: pd.DataFrame) -> pd.Series:
    duplicates = ads["duplicate_of"] if "duplicate_of" in ads.columns else pd.Series([None] * len(ads))
    in_city = ads["in_city"] if "in_city" in ads.columns else pd.Series([None] * len(ads))
    return duplicates.isna() & (in_city != False)  # noqa: E712


def _daily_subset(ads: pd.DataFrame) -> pd.DataFrame:
    """Посуточная аренда: цена берётся из `price_daily_rub`, месячная не подмешивается."""
    if ads.empty:
        return ads
    kind = ads["price_kind"] if "price_kind" in ads.columns else pd.Series(["unknown"] * len(ads))
    per_day = (
        pd.to_numeric(ads["price_daily_rub"], errors="coerce")
        if "price_daily_rub" in ads.columns
        else pd.Series([None] * len(ads))
    )
    subset = ads[((kind == "daily") | per_day.notna()) & _clean_mask(ads)].copy()
    subset["price_rub"] = pd.to_numeric(
        subset["price_daily_rub"] if "price_daily_rub" in subset.columns else None,
        errors="coerce",
    )
    return subset[subset["price_rub"].notna()]


def _rooms_subset(ads: pd.DataFrame) -> pd.DataFrame:
    if ads.empty or "segment" not in ads.columns:
        return ads.iloc[0:0]
    subset = ads[(ads["segment"] == "room") & _clean_mask(ads)]
    return subset[pd.to_numeric(subset["price_rub"], errors="coerce").notna()]


def _validation_table(ads: pd.DataFrame, optional_groups: Sequence[str]) -> pd.DataFrame:
    """Сверка 2025–2026 по группам — на основной выборке, как и тренд."""
    if ads.empty or "group_screen" not in ads.columns:
        return pd.DataFrame(columns=VALIDATION_COLUMNS)
    months = set(VALIDATION_MONTHS)
    frame = clean_ads(ads).copy()
    if frame.empty:
        return pd.DataFrame(columns=VALIDATION_COLUMNS)
    if "month" not in frame.columns:
        frame["month"] = pd.to_datetime(frame["date"], errors="coerce").dt.strftime("%Y-%m")
    frame = frame[frame["month"].isin(months)]
    frame = frame[pd.to_numeric(frame["price_rub"], errors="coerce").notna()]
    if frame.empty:
        return pd.DataFrame(columns=VALIDATION_COLUMNS)
    optional = set(optional_groups)
    frame = frame.assign(
        scope=frame["group_screen"].map(lambda name: "optional" if name in optional else "main")
    )
    rows = []
    for (group, scope, month), part in frame.groupby(["group_screen", "scope", "month"], sort=True):
        prices = pd.to_numeric(part["price_rub"], errors="coerce").dropna()
        if not len(prices):
            continue
        rows.append(
            {
                "group_screen": group,
                "scope": scope,
                "month": month,
                "n": int(len(part)),
                "median": float(prices.median()),
            }
        )
    return pd.DataFrame(rows, columns=VALIDATION_COLUMNS)


def write_tables(
    ads: pd.DataFrame,
    out_dir: Path | str,
    quality: dict,
    *,
    optional_groups: Sequence[str] = (),
    min_ads_per_month: int = 30,
) -> dict[str, Path]:
    """Выгрузить таблицы объявлений и агрегаты в `out_dir`."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)

    paths: dict[str, Path] = {}
    paths["ads"] = _write_csv(ads, target / "ads.csv")
    main = clean_ads(ads)
    paths["ads_clean"] = _write_csv(main, target / "ads_clean.csv")

    paths["rent_monthly"] = _write_csv(
        monthly_table(main, min_n=min_ads_per_month), target / "rent_monthly.csv"
    )

    districts = pd.concat(
        [
            district_table(main, period="month", min_n=MIN_DISTRICT_ADS),
            district_table(main, period="year", min_n=MIN_DISTRICT_ADS),
        ],
        ignore_index=True,
    )
    paths["rent_by_district"] = _write_csv(districts, target / "rent_by_district.csv")
    paths["rent_by_rooms"] = _write_csv(rooms_table(main), target / "rent_by_rooms.csv")
    paths["rent_rooms_segment"] = _write_csv(
        monthly_table(_rooms_subset(ads), min_n=min_ads_per_month), target / "rent_rooms_segment.csv"
    )
    paths["rent_daily"] = _write_csv(
        monthly_table(_daily_subset(ads), min_n=min_ads_per_month), target / "rent_daily.csv"
    )
    paths["rent_seasonality"] = _write_csv(seasonality_table(main), target / "rent_seasonality.csv")
    paths["rent_composition"] = _write_csv(composition_table(ads), target / "rent_composition.csv")
    paths["rent_index"] = _write_csv(index_table(main), target / "rent_index.csv")
    paths["rent_validation"] = _write_csv(
        _validation_table(ads, optional_groups), target / "rent_validation.csv"
    )
    paths["unknown_streets"] = _write_csv(
        unknown_streets_table(ads), target / "unknown_streets.csv"
    )

    quality_path = target / "quality.json"
    quality_path.write_text(
        json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    paths["quality"] = quality_path
    return paths


def _save(fig: plt.Figure, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def monthly_figure(ads: pd.DataFrame) -> plt.Figure:
    """График медианной ставки по месяцам."""
    monthly = monthly_table(ads)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if not monthly.empty:
        ax.plot(monthly["month"], monthly["median"], marker="o", label="медиана")
        ax.plot(monthly["month"], monthly["median_ex_inferred"], marker="s", linestyle="--",
                label="без выведенной цены")
        ax.legend()
    ax.set_title("Медианная месячная ставка аренды, Красноярск")
    ax.set_ylabel("руб./мес.")
    ax.tick_params(axis="x", rotation=90, labelsize=6)
    ax.grid(alpha=0.3)
    return fig


def districts_figure(ads: pd.DataFrame) -> plt.Figure:
    """График медианной ставки по районам."""
    districts = district_table(ads, period="month")
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if not districts.empty:
        for district, part in districts.groupby("district", sort=True):
            ax.plot(part["period"], part["median"], marker=".", label=district)
        ax.legend(fontsize=7, ncol=2)
    ax.set_title("Медианная ставка по районам")
    ax.set_ylabel("руб./мес.")
    ax.tick_params(axis="x", rotation=90, labelsize=6)
    ax.grid(alpha=0.3)
    return fig


def seasonality_figure(ads: pd.DataFrame) -> plt.Figure:
    """Столбики отклонения месяца от годового уровня."""
    season = seasonality_table(ads)
    fig, ax = plt.subplots(figsize=(8, 4))
    if not season.empty:
        ax.bar(season["month_of_year"], season["median_deviation"] * 100, color="#4c72b0")
        ax.axhline(0, color="black", linewidth=0.8)
    ax.set_title("Сезонность: отклонение от годового уровня")
    ax.set_xlabel("месяц года")
    ax.set_ylabel("отклонение, %")
    ax.set_xticks(range(1, 13))
    ax.grid(alpha=0.3)
    return fig


def composition_figure(ads: pd.DataFrame) -> plt.Figure:
    """Доли студий, посуточных, собственников и агентств по месяцам."""
    composition = composition_table(ads)
    fig, ax = plt.subplots(figsize=(10, 4.5))
    if not composition.empty:
        ax.plot(composition["month"], composition["share_studio"], marker="o", label="студии")
        ax.plot(composition["month"], composition["share_daily"], marker="o", label="посуточно")
        ax.plot(composition["month"], composition["share_owner"], marker="o", label="собственники")
        ax.plot(composition["month"], composition["share_agent"], marker="o", label="агентства")
        ax.legend(fontsize=8)
    ax.set_title("Структура предложения")
    ax.set_ylabel("доля объявлений")
    ax.tick_params(axis="x", rotation=90, labelsize=6)
    ax.grid(alpha=0.3)
    return fig


def quality_figure(ads: pd.DataFrame) -> plt.Figure:
    """Три панели: надбавка за комнату, отделка, цена метра против площади."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))

    ax = axes[0]
    rooms = rooms_premium(ads)
    if not rooms.empty:
        labels = ["студия" if value == 0 else f"{value}-комн" for value in rooms["rooms"]]
        effect = rooms["effect_pct"]
        colors = ["#999999" if value < 0 else "#4c72b0" for value in effect]
        ax.bar(range(len(rooms)), effect, color=colors, width=0.6)
        ax.errorbar(
            range(len(rooms)),
            effect,
            yerr=[effect - rooms["lo_pct"], rooms["hi_pct"] - effect],
            fmt="none",
            ecolor="black",
            capsize=4,
            linewidth=1.2,
        )
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_xticks(range(len(rooms)))
        ax.set_xticklabels(labels, fontsize=8)
    ax.set_title("Комната при равной площади")
    ax.set_ylabel("разница в ставке, %")
    ax.grid(alpha=0.3, axis="y")

    ax = axes[1]
    effects = effect_table(ads, ["без мебели", "без ремонта", "евроремонт"])
    if not effects.empty:
        effect = effects["effect_pct"]
        colors = ["#c44e52" if value < 0 else "#55a868" for value in effect]
        ax.bar(range(len(effects)), effect, color=colors, width=0.55)
        ax.errorbar(
            range(len(effects)),
            effect,
            yerr=[effect - effects["lo_pct"], effects["hi_pct"] - effect],
            fmt="none",
            ecolor="black",
            capsize=4,
            linewidth=1.2,
        )
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set_xticks(range(len(effects)))
        ax.set_xticklabels(list(effects["feature"]), fontsize=9)
    ax.set_title("Отделка и мебель")
    ax.set_ylabel("разница в ставке, %")
    ax.grid(alpha=0.3, axis="y")

    ax = axes[2]
    curve = area_curve(ads, min_n=100)
    if not curve.empty:
        labels = [f"{int(row.area_from)}–{int(row.area_to)}" for row in curve.itertuples()]
        ax.plot(range(len(curve)), curve["median_per_m2"], marker="o")
        ax.set_xticks(range(len(curve)))
        ax.set_xticklabels(labels, rotation=90, fontsize=6)
    ax.set_title("Метр в большой квартире дешевле")
    ax.set_xlabel("площадь, м²")
    ax.set_ylabel("медиана, руб./м²")
    ax.grid(alpha=0.3)

    fig.tight_layout()
    return fig


def drivers_figure(panel: pd.DataFrame, housing: pd.DataFrame) -> plt.Figure:
    """Три панели: аренда против инфляции, ставки, ввод жилья по годам."""
    fig, axes = plt.subplots(1, 3, figsize=(16, 4.6))

    known = panel.dropna(subset=["cpi_index"]) if "cpi_index" in panel.columns else panel.iloc[0:0]
    ax = axes[0]
    if len(known):
        base = known["rent_rub"].iloc[0]
        ax.plot(known["month"], known["rent_rub"] / base * 100, marker="o", label="аренда")
        ax.plot(known["month"], known["cpi_index"], marker=".", linestyle="--", label="инфляция")
        ax.plot(
            known["month"], known["rent_real_index"], marker=".", linestyle=":",
            label="аренда в ценах 2022-01",
        )
        ax.legend(fontsize=8)
    ax.set_title("Аренда и инфляция, 2022-01 = 100")
    ax.tick_params(axis="x", rotation=90, labelsize=6)
    ax.grid(alpha=0.3)

    ax = axes[1]
    if "key_rate_pct" in panel.columns:
        ax.plot(panel["month"], panel["key_rate_pct"], marker=".", label="ключевая ставка")
    if "mortgage_rate_pct" in panel.columns:
        ax.plot(panel["month"], panel["mortgage_rate_pct"], marker=".", label="ипотека, край")
    ax.legend(fontsize=8)
    ax.set_title("Ставки, % годовых")
    ax.tick_params(axis="x", rotation=90, labelsize=6)
    ax.grid(alpha=0.3)

    ax = axes[2]
    yearly = (
        panel.assign(year=panel["month"].str.slice(0, 4).astype(int))
        .groupby("year", sort=True)["rent_rub"]
        .agg(["mean", "count"])
        .reset_index()
    )
    merged = yearly.merge(housing, on="year", how="inner")
    if len(merged):
        ax.bar(merged["year"], merged["housing_mln_m2"], color="#4c72b0", alpha=0.6)
        ax.set_ylabel("введено жилья, млн кв. м")
        twin = ax.twinx()
        twin.plot(merged["year"], merged["mean"], marker="o", color="#c44e52")
        twin.set_ylabel("аренда, руб./мес.")
    ax.set_title("Ввод жилья и аренда по годам")
    ax.set_xticks(merged["year"] if len(merged) else [])
    ax.grid(alpha=0.3)
    return fig


def write_plots(ads: pd.DataFrame, out_dir: Path | str) -> list[Path]:
    """Четыре PNG: динамика, районы, сезонность, состав предложения."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    main = clean_ads(ads)
    return [
        _save(monthly_figure(main), target / "rent_monthly.png"),
        _save(districts_figure(main), target / "rent_districts.png"),
        _save(seasonality_figure(main), target / "rent_seasonality.png"),
        _save(composition_figure(ads), target / "rent_composition.png"),
    ]


def mark_row(frame: pd.DataFrame, label: Any) -> "Styler":
    """Тот же фрейм в обёртке Styler: строка подписи `label` выделена целиком."""
    if label not in frame.index:
        raise KeyError(f"Нет строки {label!r} в таблице")
    return frame.style.apply(
        lambda row: [HIGHLIGHT] * len(row) if row.name == label else [""] * len(row),
        axis=1,
    ).map_index(lambda value: HIGHLIGHT if value == label else "", axis=0)


def load_ads(out_dir: Path | str) -> pd.DataFrame:
    """Прочитать `ads.csv` из каталога вывода, подсказав команду сборки таблицы."""
    path = Path(out_dir) / ADS_FILE
    if not path.is_file():
        raise ConfigError(f"Нет таблицы объявлений: {path}. Сначала запустите `rent build`.")
    return pd.read_csv(path, low_memory=False)


def write_readme(out_dir: Path | str, quality: dict, config: Any = None) -> Path:
    """Короткое описание: что посчитано, на каких данных и с какими оговорками."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    posts = quality.get("posts_total", 0)
    ads = quality.get("ads_total", 0)
    period = ""
    if config is not None:
        period = f"{config.period.start.isoformat()}…{config.period.end.isoformat()}"
    lines = [
        "# Аренда Красноярска по объявлениям VK",
        "",
        f"Постов собрано: {posts}. Объявлений жилой аренды: {ads}.",
    ]
    if period:
        lines.append(f"Период: {period}.")
    lines += [
        "",
        "## Что здесь есть",
        "",
        "- `ads.csv` — все разобранные объявления, дубли помечены `duplicate_of`.",
        "- `ads_clean.csv` — основная выборка: квартиры, длительный срок, Красноярск, без дублей.",
        "- `rent_monthly.csv` — медиана, среднее, квартили и цена за м² по месяцам.",
        "- `rent_by_district.csv` — районы и годы; `rent_by_rooms.csv` — комнатность.",
        "- `rent_rooms_segment.csv`, `rent_daily.csv` — комнаты и посуточная аренда отдельно.",
        "- `rent_seasonality.csv`, `rent_composition.csv`, `rent_index.csv` — сезонность, состав, фиксированная корзина.",
        "- `rent_validation.csv` — сверка 2025–2026 по группам, включая дополнительную.",
        "- `rent_motives_district.csv`, `rent_motives_year.csv`, `rent_motives_matrix.csv` —",
        "  доля объявлений с мотивом по районам и двухлетним окнам, с интервалами Уилсона.",
        "- `rent_motives_restrictions.csv` — те же доли для ограничений («только без животных»),",
        "  отдельно от удобств: это разные утверждения о рынке.",
        "- `rent_motives_phrases.csv` — дифференциальная лексика: что каждый район говорит о себе",
        "  чаще остальных (лог-отношение шансов с априорным Дирихле, только свободные тексты).",
        "- `motive_effects.csv` — надбавка к ставке за каждый мотив при том же контроле, что у",
        "  признаков; по две строки на мотив — свободные тексты и все объявления (проверка",
        "  чувствительности к формату публикации).",
        "- `rent_gap.csv` — разложение разрыва Свердловский—Ленинский: сколько даёт состав,",
        "  сколько остаётся на сам район. Окно «недавно» — 24 месяца: за 12 месяцев у Ленинского",
        "  меньше тысячи объявлений, а строка по свободным текстам помечена `thin`.",
        "- `rent_motives.png`, `motives_quality.json` — тепловая карта мотивов и знаменатели разметки.",
        "- `quality.json` — знаменатели и покрытие разбора.",
        "",
        "## Оговорки",
        "",
        "Это запрашиваемые ставки из объявлений, а не сделочные цены: торг и реальные сделки",
        "по объявлениям не видны. Удалённые объявления в историю не попадают, поэтому выборка",
        "смещена в сторону выживших постов. Группы пересекаются, дубли помечены и исключены из",
        "медиан. Реклама и перепосты агентств могли попасть в выборку.",
        "",
    ]
    path = target / "README.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


MOTIVE_PAIR = ("Свердловский", "Ленинский")
PHRASE_LIMIT = 15
# Дифференциальная лексика первой ловит не смысл, а шапку объявления: название района,
# слово «цена» и город. Такие фразы в таблицу не идут — они есть у всех.
PHRASE_STOPWORDS = ("цена", "рублей", "руб", "адрес", "красноярск", "район", "р н", "квартира")


def district_phrases(frame: pd.DataFrame, name: str) -> pd.DataFrame:
    """Что район говорит о себе чаще остальных, без шапки объявления."""
    table = differential_phrases(frame, target=str(name), limit=200)
    if table.empty:
        return table
    pattern = "|".join([str(name).lower(), *PHRASE_STOPWORDS])
    kept = table[~table["phrase"].str.contains(pattern, regex=True)]
    return kept.head(PHRASE_LIMIT).reset_index(drop=True)


def free_only(frame: pd.DataFrame) -> pd.DataFrame:
    """Строки со свободным текстом: только там мотив мог быть назван."""
    if "text" not in frame.columns:
        return frame
    return frame[[text_kind(text) == FREE for text in frame["text"]]]


def _period(month: object) -> str:
    """Двухлетнее окно для таблицы по годам: 2021–2022, 2023–2024, 2025–2026."""
    try:
        year = int(str(month)[:4])
    except ValueError:
        return "unknown"
    start = 2021 + ((year - 2021) // 2) * 2
    return f"{start}–{start + 1}"


def recent_window(frame: pd.DataFrame, months: int = 24) -> tuple[str, str] | None:
    """Последние `months` месяцев данных: (первый месяц, последний месяц).

    Двенадцать месяцев не проходят порог в тысячу объявлений на район, поэтому
    «недавнее» окно по умолчанию двухлетнее.
    """
    if "month" not in frame.columns:
        return None
    values = frame["month"].dropna().astype(str)
    if values.empty:
        return None
    last = pd.Period(values.max(), freq="M")
    return (str(last - (months - 1)), str(last))


def motives_figure(matrix: pd.DataFrame) -> plt.Figure:
    """Тепловая карта: районы по строкам, мотивы по столбцам, цвет — доля объявлений."""
    fig, ax = plt.subplots(figsize=(11, 0.55 * max(len(matrix), 3) + 2))
    if not matrix.empty:
        values = matrix.to_numpy(dtype=float)
        image = ax.imshow(
            values, aspect="auto", cmap="YlGnBu", vmin=0.0, vmax=max(float(values.max()), 1e-9)
        )
        ax.set_xticks(range(matrix.shape[1]))
        ax.set_xticklabels(
            [MOTIVE_TITLES.get(code, code) for code in matrix.columns],
            rotation=40,
            ha="right",
            fontsize=8,
        )
        ax.set_yticks(range(matrix.shape[0]))
        ax.set_yticklabels([str(name) for name in matrix.index], fontsize=9)
        for row in range(values.shape[0]):
            for column in range(values.shape[1]):
                ax.text(
                    column, row, f"{values[row, column]:.0%}",
                    ha="center", va="center", fontsize=6, color="black",
                )
        fig.colorbar(image, ax=ax, label="доля объявлений")
    ax.set_title("За что платят: доля объявлений с мотивом по районам")
    fig.tight_layout()
    return fig


def write_motive_artifacts(ads: pd.DataFrame, out_dir: Path | str) -> dict[str, Path]:
    """Мотивы по районам и годам, надбавки, разложение разрыва и тепловая карта."""
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    frame = add_motives_column(ads)
    if "month" in frame.columns:
        frame["period"] = frame["month"].map(_period)
    free_frame = free_only(frame)
    district = motive_shares(frame, by="district")
    year = motive_shares(frame, by=("district", "period")) if "period" in frame.columns else pd.DataFrame()
    restrictions = motive_shares(frame, by="district", polarity=RESTRICTION)
    matrix = motive_matrix(district)
    effects = pd.concat([motive_effects(frame), motive_effects(frame, kind=None)], ignore_index=True)
    gaps = [decompose_gap(frame, *MOTIVE_PAIR, sample="all")]
    window = recent_window(frame)
    if window is not None:
        gaps.append(decompose_gap(frame, *MOTIVE_PAIR, window=window, sample="all"))
    # Проверка «не портал ли даёт разрыв»: те же районы только на свободных текстах.
    # Порог в тысячу там не набрать, поэтому строка помечена `thin` и в выводы не идёт.
    gaps.append(decompose_gap(free_frame, *MOTIVE_PAIR, min_rows=300, sample="free"))
    gap = pd.concat(gaps, ignore_index=True)
    phrases = [
        district_phrases(free_frame, str(name)) for name in district["district"].dropna().unique()
    ] if not district.empty else []
    phrases_table = pd.concat(phrases, ignore_index=True) if phrases else pd.DataFrame(columns=DIFF_COLUMNS)
    paths = {
        "motives_district": _write_csv(district, target / "rent_motives_district.csv"),
        "motives_year": _write_csv(year, target / "rent_motives_year.csv"),
        "motives_matrix": _write_csv(matrix.reset_index() if not matrix.empty else matrix, target / "rent_motives_matrix.csv"),
        "restrictions": _write_csv(restrictions, target / "rent_motives_restrictions.csv"),
        "phrases": _write_csv(phrases_table, target / "rent_motives_phrases.csv"),
        "motive_effects": _write_csv(effects, target / "motive_effects.csv"),
        "gap": _write_csv(gap, target / "rent_gap.csv"),
        "figure": _save(motives_figure(matrix), target / "rent_motives.png"),
    }
    total = len(frame)
    free = len(free_frame)
    ambiguous = 0
    for hits in frame["motives"]:
        polarities: dict[str, set[str]] = {}
        for hit in hits:
            polarities.setdefault(hit.code, set()).add(hit.polarity)
        if any(len(values) > 1 for values in polarities.values()):
            ambiguous += 1
    thin = sorted(district.loc[district["thin"], "district"].astype(str).unique()) if not district.empty else []
    no_district = int(free_frame["district"].isna().sum()) if "district" in free_frame.columns else 0
    quality = {
        "ads": total,
        "free_texts": free,
        "template_share": float(1 - free / total) if total else 0.0,
        "no_district": no_district,
        "codes": len(MOTIVE_CODES),
        "thin_districts": thin,
        "ambiguous_share": float(ambiguous / total) if total else 0.0,
    }
    path = target / "motives_quality.json"
    path.write_text(json.dumps(quality, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["quality"] = path
    return paths
