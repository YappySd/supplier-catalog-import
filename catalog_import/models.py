"""Модель товара, общая для всех источников и выгрузок."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class Stock(str, Enum):
    IN_STOCK = "in_stock"
    LOW = "low"  # «закінчується», мало на складі
    PREORDER = "preorder"  # під замовлення, є срок поставки
    OUT = "out"
    UNKNOWN = "unknown"


@dataclass
class Spec:
    name: str
    value: str
    unit: str = ""


@dataclass
class Product:
    url: str
    sku: str = ""
    name: str = ""
    description: str = ""  # HTML, уже очищенный
    brand: str = ""
    category: list[str] = field(default_factory=list)  # путь: ["Зарядки", "Мережеві"]
    supplier_price: float | None = None  # цена поставщика в его валюте
    supplier_old_price: float | None = None
    currency: str = "UAH"
    price: float | None = None  # цена для магазина после наценки, UAH
    old_price: float | None = None
    stock: Stock = Stock.UNKNOWN
    quantity: int | None = None
    lead_days: int | None = None  # срок поставки для «под заказ»
    images: list[str] = field(default_factory=list)  # URL у поставщика
    local_images: list[str] = field(default_factory=list)  # скачанные файлы
    specs: list[Spec] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)  # что не удалось разобрать

    @property
    def key(self) -> str:
        """Ключ товара для дедупликации и сравнения прогонов."""
        return self.sku or self.url

    def to_dict(self) -> dict:
        data = asdict(self)
        data["stock"] = self.stock.value
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Product:
        data = dict(data)
        data["stock"] = Stock(data.get("stock", "unknown"))
        data["specs"] = [Spec(**s) for s in data.get("specs", [])]
        return cls(**data)
