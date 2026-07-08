from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from app.schemas import ProductCandidate, Shop


ROOT_DIR = Path(__file__).resolve().parents[3]
CLI_DIR = ROOT_DIR / "vendor" / "uk-grocery-cli"


class GroceryCliError(RuntimeError):
    pass


def _coerce_price(raw: object) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        return float(raw.replace("£", "").strip())
    raise ValueError(f"Unsupported price value: {raw!r}")


def is_cli_available() -> bool:
    return CLI_DIR.exists() and (CLI_DIR / "package.json").exists() and shutil.which("npm") is not None


def search_products(shop: Shop, query: str) -> list[ProductCandidate]:
    if not is_cli_available():
        return []

    command = [
        "npm",
        "run",
        "groc",
        "--",
        "--provider",
        shop,
        "search",
        query,
        "--json",
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=CLI_DIR,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise GroceryCliError(str(exc)) from exc

    payload = completed.stdout.strip()
    if not payload:
        return []

    parsed = json.loads(payload)
    if isinstance(parsed, dict):
        items = parsed.get("items", [])
    else:
        items = parsed

    candidates = []
    for item in items:
        try:
            candidates.append(
                ProductCandidate(
                    product_id=str(item.get("id") or item.get("product_id") or item.get("sku") or item.get("name")),
                    name=str(item.get("name") or item.get("title")),
                    price_gbp=_coerce_price(item.get("price") or item.get("price_gbp")),
                    unit_price=item.get("unit_price"),
                    size=item.get("size"),
                    source="cli",
                )
            )
        except Exception:
            continue
    return candidates


def get_basket(shop: Shop) -> dict:
    if not is_cli_available():
        return {"items": []}

    command = [
        "npm",
        "run",
        "groc",
        "--",
        "--provider",
        shop,
        "basket",
        "--json",
    ]
    try:
        completed = subprocess.run(
            command,
            cwd=CLI_DIR,
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return {"items": []}
    payload = completed.stdout.strip()
    return json.loads(payload) if payload else {"items": []}

