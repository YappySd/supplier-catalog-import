"""Рисует картинки для README из результатов настоящего демо-прогона.

    python -m catalog_import demo -o examples/output > examples/run-1.txt
    python -m catalog_import demo --scenario update -o examples/output > examples/run-2.txt
    python tools/render_screenshots.py examples/output docs/screenshots

Картинки строятся из реальных файлов (prom_import.xlsx, changes.csv, вывод командной строки),
ничего не дорисовывается руками.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = [Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/TTF"), Path("C:/Windows/Fonts")]


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for folder in FONT_DIRS:
        path = folder / name
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default(size)


MONO = "DejaVuSansMono.ttf"
SANS = "DejaVuSans.ttf"
SANS_B = "DejaVuSans-Bold.ttf"


def fit(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> str:
    text = str(text)
    if draw.textlength(text, font=fnt) <= width:
        return text
    while text and draw.textlength(text + "…", font=fnt) > width:
        text = text[:-1]
    return text + "…"


def terminal(log_files: list[Path], out: Path) -> None:
    lines: list[tuple[str, str]] = []
    commands = ["python -m catalog_import demo", "python -m catalog_import demo --scenario update"]
    for cmd, log in zip(commands, log_files):
        lines.append(("cmd", f"$ {cmd}"))
        for line in log.read_text(encoding="utf-8").splitlines():
            line = line.replace(str(log.parent) + "/", "")
            lines.append(("out", line))
        lines.append(("out", ""))
    fnt = font(MONO, 19)
    width, line_h, pad = 1400, 29, 34
    height = 56 + pad * 2 + line_h * len(lines)
    img = Image.new("RGB", (width, height), (24, 26, 31))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, width, 44), fill=(42, 45, 52))
    for i, color in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
        d.ellipse((20 + i * 26, 14, 36 + i * 26, 30), fill=color)
    d.text((width // 2, 22), "supplier-catalog-import", font=font(SANS, 16), fill=(170, 174, 182), anchor="mm")
    y = 44 + pad
    for kind, text in lines:
        color = (130, 220, 150) if kind == "cmd" else (215, 218, 224)
        if "Изменения" in text or "Товаров" in text:
            color = (250, 210, 120)
        if "Ошибок" in text or "не скачались" in text:
            color = (215, 218, 224)
        d.text((pad, y), text, font=fnt, fill=color)
        y += line_h
    img.save(out, "PNG", optimize=True)


def prom_sheet(xlsx: Path, out: Path, rows_count: int = 18) -> None:
    ws = load_workbook(xlsx)["Export Products Sheet"]
    rows = list(ws.iter_rows(values_only=True))
    header = list(rows[0])
    wanted = [
        ("Код_товара", 130),
        ("Название_позиции", 560),
        ("Цена", 90),
        ("Наличие", 95),
        ("Количество", 125),
        ("Название_группы", 175),
        ("Название_Характеристики", 210),
        ("Измерение_Характеристики", 215),
        ("Значение_Характеристики", 205),
    ]
    idx = [header.index(name) for name, _ in wanted]
    head_font, cell_font = font(SANS_B, 15), font(SANS, 15)
    small = font(SANS, 13)
    row_h, left, top = 34, 46, 92
    width = left + sum(w for _, w in wanted) + 30
    height = top + row_h * (rows_count + 2) + 60
    img = Image.new("RGB", (width, height), (255, 255, 255))
    d = ImageDraw.Draw(img)
    # «вкладка» файла и полоса с буквами колонок, как в табличном редакторе
    d.rectangle((0, 0, width, 50), fill=(33, 115, 70))
    d.text((24, 25), "prom_import.xlsx — Export Products Sheet", font=font(SANS_B, 18), fill="white", anchor="lm")
    d.rectangle((0, 58, width, top), fill=(240, 240, 240))
    x = left
    for i, (_, w) in enumerate(wanted):
        letter = ws.cell(row=1, column=idx[i] + 1).column_letter
        d.text((x + w / 2, 75), letter, font=small, fill=(90, 90, 90), anchor="mm")
        x += w
    data = [header] + rows[1 : rows_count + 1]
    for r, row in enumerate(data):
        y = top + r * row_h
        d.rectangle((0, y, left, y + row_h), fill=(240, 240, 240))
        d.text((left / 2, y + row_h / 2), str(r + 1), font=small, fill=(90, 90, 90), anchor="mm")
        if r == 0:
            d.rectangle((left, y, width, y + row_h), fill=(255, 232, 217))
        x = left
        for i, (_, w) in enumerate(wanted):
            value = row[idx[i]]
            text = "" if value is None else str(value)
            fnt = head_font if r == 0 else cell_font
            if r == 0 and d.textlength(text, font=fnt) > w - 14:
                fnt = font(SANS_B, 12)  # длинные служебные названия колонок Prom
            fill = (30, 30, 30)
            if r and wanted[i][0] == "Наличие":
                fill = {"+": (20, 130, 60), "-": (190, 40, 40)}.get(text, (180, 120, 0))
            d.text((x + 8, y + row_h / 2), fit(d, text, fnt, w - 14), font=fnt, fill=fill, anchor="lm")
            d.line((x, y, x, y + row_h), fill=(218, 218, 218))
            x += w
        d.line((0, y + row_h, width, y + row_h), fill=(218, 218, 218))
    total = len(rows) - 1
    d.text(
        (left, height - 30),
        f"Строк с товарами: {total}. Показаны первые {rows_count} и первая характеристика из нескольких.",
        font=small,
        fill=(110, 110, 110),
        anchor="lm",
    )
    img.save(out, "PNG", optimize=True)


def changes(csv_path: Path, out: Path) -> None:
    with csv_path.open(encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh, delimiter=";"))
    header, body = rows[0], rows[1:]
    cols = [230, 130, 560, 150, 150]
    head_font, cell_font = font(SANS_B, 16), font(SANS, 16)
    row_h, pad = 38, 30
    width = pad * 2 + sum(cols)
    height = 120 + row_h * (len(body) + 1) + pad
    img = Image.new("RGB", (width, height), (250, 249, 246))
    d = ImageDraw.Draw(img)
    d.text((pad, 40), "changes.csv — что поменялось у поставщика со вчера", font=font(SANS_B, 22), fill=(30, 30, 30))
    d.text((pad, 74), "второй прогон того же конфига", font=font(SANS, 15), fill=(120, 120, 120))
    colors = {
        "новый товар": (225, 243, 228),
        "пропал у поставщика": (250, 226, 224),
        "цена": (255, 243, 214),
        "наличие": (226, 236, 250),
    }
    for r, row in enumerate([header] + body):
        y = 110 + r * row_h
        fill = (235, 235, 235) if r == 0 else colors.get(row[0], (255, 255, 255))
        d.rectangle((pad, y, width - pad, y + row_h - 3), fill=fill)
        x = pad
        for c, w in enumerate(cols):
            fnt = head_font if r == 0 else cell_font
            d.text((x + 10, y + row_h / 2 - 1), fit(d, row[c], fnt, w - 16), font=fnt, fill=(30, 30, 30), anchor="lm")
            x += w
    img.save(out, "PNG", optimize=True)


def main() -> None:
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "examples/output")
    dst = Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
    dst.mkdir(parents=True, exist_ok=True)
    logs = [src.parent / "run-1.txt", src.parent / "run-2.txt"]
    terminal(logs, dst / "01-terminal.png")
    prom_sheet(src / "prom_import.xlsx", dst / "02-prom-xlsx.png")
    if (src / "changes.csv").exists():
        changes(src / "changes.csv", dst / "03-changes.png")
    print(f"готово: {dst}")


if __name__ == "__main__":
    main()
