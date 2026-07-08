from __future__ import annotations

import os
import re
from urllib.parse import quote_plus

from langchain_aws.tools import create_browser_toolkit

from app.schemas import ProductCandidate, Shop
from app.tools.grocery_cli import GroceryCliError, search_products as search_products_via_cli


def _search_url(shop: Shop, query: str) -> str:
    encoded = quote_plus(query)
    if shop == "tesco":
        return f"https://www.tesco.com/groceries/en-GB/search?query={encoded}"
    return f"https://www.sainsburys.co.uk/gol-ui/SearchResults/{encoded}"


def _parse_browser_results(raw_text: str) -> list[ProductCandidate]:
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    matches: list[ProductCandidate] = []
    for index, line in enumerate(lines):
        price_match = re.search(r"£\s?(\d+(?:\.\d{1,2})?)", line)
        if not price_match:
            continue
        name = line
        if len(name) < 4 and index > 0:
            name = lines[index - 1]
        matches.append(
            ProductCandidate(
                product_id=f"browser-{index}",
                name=name[:120],
                price_gbp=float(price_match.group(1)),
                source="browser",
            )
        )
    return matches[:10]


def _browser_enabled() -> bool:
    return os.getenv("ENABLE_AGENTCORE_BROWSER", "false").lower() in {"1", "true", "yes"}


def search_products(shop: Shop, query: str) -> tuple[list[ProductCandidate], str]:
    try:
        cli_results = search_products_via_cli(shop, query)
    except GroceryCliError:
        cli_results = []

    if cli_results:
        return cli_results, "cli"

    if not _browser_enabled():
        return [], "browser-disabled"

    toolkit, browser_tools = create_browser_toolkit(region=os.getenv("AWS_REGION", "eu-central-1"))
    del toolkit
    tool_map = {tool.name: tool for tool in browser_tools}

    try:
        tool_map["navigate_browser"].invoke({"url": _search_url(shop, query)})
        page_text = tool_map["extract_text"].invoke({})
    except Exception:
        return [], "browser-error"

    if isinstance(page_text, dict):
        combined = " ".join(str(value) for value in page_text.values())
    else:
        combined = str(page_text)

    return _parse_browser_results(combined), "browser"

