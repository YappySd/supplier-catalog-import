"""Короткий отчёт о прогоне в Markdown: что собрано, что не удалось, что поменялось."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .models import Stock

if TYPE_CHECKING:
    from .config import Config
    from .pipeline import RunResult

STOCK_NAMES = {
    Stock.IN_STOCK: "в наличии",
    Stock.LOW: "заканчивается",
    Stock.PREORDER: "под заказ",
    Stock.OUT: "нет в наличии",
    Stock.UNKNOWN: "не определено",
}


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float) and value.is_integer():
        return f"{int(value):,}".replace(",", " ")
    return str(value)


def summary_lines(result: RunResult) -> list[str]:
    stock = result.stock_counts
    lines = [
        f"Товаров: {len(result.products)} (дублей отброшено: {result.duplicates})",
        f"Страниц списка: {result.pages}, запросов: {result.http_stats.get('requests', 0)}, "
        f"повторов: {result.http_stats.get('retries', 0)}",
        "Наличие: " + ", ".join(f"{STOCK_NAMES[s]} {n}" for s, n in stock.most_common()),
    ]
    if result.image_stats:
        s = result.image_stats
        lines.append(f"Фото: скачано {s['downloaded']}, уже были {s['skipped_existing']}, не скачались {s['failed']}")
    lines.append(f"Ошибок: {len(result.errors)}, время: {result.seconds:.1f} с")
    return lines


def write_report(cfg: Config, result: RunResult, path: Path) -> Path:
    out: list[str] = [
        f"# Импорт каталога: {cfg.name}",
        "",
        f"Прогон {result.started:%d.%m.%Y %H:%M}",
        "",
    ]
    out += [f"- {line}" for line in summary_lines(result)]
    out += ["", "## Файлы", ""]
    out += [f"- {kind}: `{file.name}`" for kind, file in result.files.items()]

    out += ["", "## Изменения с прошлого прогона", ""]
    ch = result.changes
    if ch.first_run:
        out.append("Первый прогон, сравнивать не с чем.")
    elif ch.total == 0:
        out.append("Ничего не изменилось.")
    else:
        out.append(
            f"Новых: {len(ch.new)}, пропали: {len(ch.gone)}, "
            f"цена изменилась: {len(ch.price)}, наличие: {len(ch.stock)}. Подробно в `changes.csv`."
        )
        if ch.price:
            out += ["", "| Артикул | Товар | Было | Стало |", "|---|---|---:|---:|"]
            for item in ch.price[:15]:
                out.append(f"| {item['sku']} | {item['name']} | {_fmt(item['was'])} | {_fmt(item['now'])} |")

    problems = result.problems
    out += ["", "## Что проверить руками", ""]
    if not problems:
        out.append("Все карточки разобраны полностью.")
    else:
        for problem, count in problems.most_common():
            examples = [p.sku for p in result.products if problem in p.problems][:5]
            out.append(f"- {problem}: {count} ({', '.join(examples)})")

    out += ["", "## Ошибки загрузки", ""]
    if not result.errors:
        out.append("Нет.")
    else:
        out += ["| URL | Ошибка |", "|---|---|"]
        for err in result.errors[:30]:
            out.append(f"| {err['url']} | {err['error']} |")
        if len(result.errors) > 30:
            out.append(f"\n…и ещё {len(result.errors) - 30}")

    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path
