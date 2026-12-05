"""Инварианты текста доклада: бюджет слов, таймкоды, показы и номера разделов."""

from __future__ import annotations

import json
import re
from pathlib import Path

from docs.defence.speech_text import BLOCKS, SUBTITLE, WPM, spoken_words

NOTEBOOK = Path("notebooks/krasnoyarsk_rent.ipynb")
BUDGET = {
    "Вступление": 70,
    "Данные": 95,
    "Рост ставки": 110,
    "Районы": 95,
    "За что платят": 130,
    "Что определяет ставку": 120,
    "Почему росли": 105,
    "Ограничения и вывод": 85,
}
TOLERANCE = 10
CUE_COUNT = 12


def spoken() -> dict[str, int]:
    """Слова по блокам: раздел -> число слов."""
    result: dict[str, int] = {}
    current = ""
    for block in BLOCKS:
        if block[0] == "h":
            current = block[2]
            result.setdefault(current, 0)
        elif block[0] == "p":
            result[current] += spoken_words(block[1])
    return result


def intro_list() -> dict[str, str]:
    """Оглавление из вступления тетради: номер -> строка."""
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    listed: dict[str, str] = {}
    in_toc = False
    for cell in cells:
        if cell["cell_type"] != "markdown":
            continue
        for line in cell["source"]:
            text = line.strip()
            if text.startswith("**Как устроен отчёт**"):
                in_toc = True
                continue
            if not in_toc:
                continue
            match = re.match(r"^(\d+)\. (.+)$", text)
            if match:
                listed[match.group(1)] = match.group(2)
            elif text and listed:
                return listed
    return listed


def test_spoken_words_counts_words_not_dashes():
    assert spoken_words("Пять — десять метров") == 3
    assert spoken_words("тридцать пять–сорок пять метров") == 5
    assert spoken_words("") == 0


def test_notebook_intro_lists_every_section():
    headings = {key: value for key, value in notebook_headings().items() if "." not in key}
    assert sorted(intro_list()) == sorted(headings), (intro_list(), headings)


def timecodes() -> list[tuple[int, int]]:
    pairs = []
    for block in BLOCKS:
        if block[0] == "h":
            start, end = block[1].split("–")
            pairs.append((_seconds(start), _seconds(end)))
    return pairs


def _seconds(stamp: str) -> int:
    left, right = stamp.split(":")
    return int(left) * 60 + int(right)


def block_ref(text: str) -> tuple[str, str]:
    """§8 «Сезонность» -> ('8', 'Сезонность')."""
    return (
        re.search(r"§(\d+(?:\.\d+)?)", text).group(1),
        re.search(r"«(.+?)»", text).group(1),
    )


def notebook_headings() -> dict[str, str]:
    cells = json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    found: dict[str, str] = {}
    for cell in cells:
        if cell["cell_type"] != "markdown":
            continue
        for line in cell["source"]:
            match = re.match(r"^#{2,3} (\d+(?:\.\d+)?)\. (.+)$", line.strip())
            if match:
                found[match.group(1)] = match.group(2).strip()
    return found


def test_total_budget_fits_six_minutes():
    total = sum(spoken().values())
    assert 770 <= total <= 815
    assert total / WPM <= 6.0


def test_each_block_fits_its_own_word_budget():
    counts = spoken()
    assert set(counts) == set(BUDGET)
    for title, cap in BUDGET.items():
        assert abs(counts[title] - cap) <= TOLERANCE, (title, counts[title])


def test_timecodes_are_contiguous_and_end_at_six_minutes():
    pairs = timecodes()
    assert pairs[0][0] == 0
    assert pairs[-1][1] == 360
    for (_, end), (start, _) in zip(pairs, pairs[1:]):
        assert end == start


def test_cue_count_is_twelve():
    assert sum(1 for block in BLOCKS if block[0] == "show") == CUE_COUNT


def test_heading_titles_and_cue_refs_match_the_notebook():
    headings = notebook_headings()
    for block in BLOCKS:
        if block[0] == "show":
            for ref in re.findall(r"§(\d+(?:\.\d+)?)", block[1]):
                assert ref in headings, (ref, block[1])
        elif block[0] == "h":
            ref, title = block_ref(block[3])
            assert headings[ref].startswith(title), (ref, title, headings[ref])


def test_subtitle_names_six_minutes():
    assert "шесть минут" in SUBTITLE
