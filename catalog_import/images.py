"""Скачивание фото: проверка, что это картинка, перевод в JPEG, уменьшение, имена по артикулу."""

from __future__ import annotations

import asyncio
import io
import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .config import ImageSettings
from .http import Fetcher, FetchError
from .models import Product

_SAFE = re.compile(r"[^A-Za-z0-9_-]+")


def safe_name(sku: str) -> str:
    return _SAFE.sub("-", sku).strip("-") or "item"


def to_jpeg(data: bytes, max_side: int, quality: int) -> bytes:
    with Image.open(io.BytesIO(data)) as img:
        img.load()
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[-1])
            img = background
        else:
            img = img.convert("RGB")
        img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        # без EXIF и прочих метаданных
        img.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
        return out.getvalue()


async def download_images(
    products: list[Product],
    fetcher: Fetcher,
    settings: ImageSettings,
    target: Path,
    errors: list[dict],
) -> dict:
    target.mkdir(parents=True, exist_ok=True)
    stats = {"downloaded": 0, "skipped_existing": 0, "failed": 0}

    async def one(product: Product, index: int, url: str) -> str | None:
        name = f"{safe_name(product.sku)}-{index}.jpg"
        path = target / name
        if path.exists() and path.stat().st_size > 0:
            stats["skipped_existing"] += 1
            return name
        try:
            data = await fetcher.get_bytes(url, use_cache=False)
            jpeg = await asyncio.to_thread(to_jpeg, data, settings.max_side, settings.quality)
        except FetchError as exc:
            errors.append({"url": url, "error": f"фото: {exc.reason}", "sku": product.sku})
            stats["failed"] += 1
            return None
        except (UnidentifiedImageError, OSError):
            errors.append({"url": url, "error": "фото: файл не является картинкой", "sku": product.sku})
            stats["failed"] += 1
            return None
        path.write_bytes(jpeg)
        stats["downloaded"] += 1
        return name

    async def per_product(product: Product) -> None:
        urls = product.images[: settings.max_per_product]
        names = await asyncio.gather(*(one(product, i + 1, u) for i, u in enumerate(urls)))
        product.local_images = [n for n in names if n]
        if urls and not product.local_images:
            product.problems.append("ни одно фото не скачалось")

    await asyncio.gather(*(per_product(p) for p in products))
    return stats
