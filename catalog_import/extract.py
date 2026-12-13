"""Извлечение полей из HTML по описанию в конфиге.

Поле описывается таблицей:
    css    — CSS-селектор
    attr   — атрибут вместо текста (href, src, data-full …)
    all    — собрать все совпадения в список
    html   — взять внутренний HTML (для описания)
    regex  — регулярка; берётся первая группа
    skip   — сколько первых совпадений пропустить (хлебные крошки)
    spec   — взять значение из таблицы характеристик по названию
    default — значение, если ничего не нашлось
"""

from __future__ import annotations

import re
from urllib.parse import urljoin

from selectolax.lexbor import LexborHTMLParser as HTMLParser
from selectolax.lexbor import LexborNode as Node

from .models import Spec
from .normalize import clean_text, make_spec

URL_ATTRS = {"href", "src", "data-src", "data-full", "data-large", "data-zoom", "srcset"}


def _node_value(node: Node, spec: dict, base_url: str) -> str:
    attr = spec.get("attr")
    if attr:
        value = node.attributes.get(attr) or ""
        if attr == "srcset" and value:
            value = value.split(",")[-1].strip().split(" ")[0]  # самый большой вариант
        if attr in URL_ATTRS and value:
            value = urljoin(base_url, value.strip())
        return value.strip()
    if spec.get("html"):
        return node.inner_html or ""
    return clean_text(node.text(separator=" "))


def _apply_regex(value: str, pattern: str | None) -> str:
    if not pattern or not value:
        return value
    match = re.search(pattern, value, re.S)
    if not match:
        return ""
    return match.group(1) if match.groups() else match.group(0)


def extract_specs(tree: HTMLParser, spec: dict | None) -> list[Spec]:
    if not spec:
        return []
    result: list[Spec] = []
    for row in tree.css(spec["rows"]):
        name_node = row.css_first(spec.get("name", "th"))
        value_node = row.css_first(spec.get("value", "td"))
        if name_node is None or value_node is None:
            continue
        item = make_spec(
            name_node.text(separator=" "),
            value_node.text(separator=" "),
            split_units=spec.get("split_units", True),
        )
        if item:
            result.append(item)
    return result


def spec_lookup(specs: list[Spec], name: str) -> str:
    wanted = name.lower()
    for item in specs:
        if item.name.lower() == wanted:
            return f"{item.value} {item.unit}".strip()
    return ""


def extract_field(tree: HTMLParser, spec: dict | str, base_url: str, specs: list[Spec]):
    if isinstance(spec, str):
        spec = {"css": spec}
    if "spec" in spec:
        return spec_lookup(specs, spec["spec"]) or spec.get("default", "")
    nodes = tree.css(spec["css"]) if spec.get("all") else [tree.css_first(spec["css"])]
    nodes = [n for n in nodes if n is not None][spec.get("skip", 0) :]
    values = [_apply_regex(_node_value(n, spec, base_url), spec.get("regex")) for n in nodes]
    values = [v for v in values if v]
    if spec.get("all"):
        seen: list[str] = []
        for v in values:
            if v not in seen:
                seen.append(v)
        return seen or spec.get("default", [])
    return values[0] if values else spec.get("default", "")


def extract_product_fields(html: str, url: str, product_spec: dict) -> tuple[dict, list[Spec]]:
    tree = HTMLParser(html)
    specs = extract_specs(tree, product_spec.get("specs"))
    data = {}
    for key, spec in product_spec.items():
        if key == "specs":
            continue
        data[key] = extract_field(tree, spec, url, specs)
    exclude = {s.lower() for s in product_spec.get("specs", {}).get("exclude", [])}
    specs = [s for s in specs if s.name.lower() not in exclude]
    return data, specs


def extract_links(html: str, base_url: str, selector: str, attr: str = "href") -> list[str]:
    tree = HTMLParser(html)
    links: list[str] = []
    for node in tree.css(selector):
        href = node.attributes.get(attr)
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        absolute = urljoin(base_url, href.strip()).split("#")[0]
        if absolute not in links:
            links.append(absolute)
    return links
