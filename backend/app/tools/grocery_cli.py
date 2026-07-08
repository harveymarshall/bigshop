from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from app.schemas import ProductCandidate, Shop


ROOT_DIR = Path(__file__).resolve().parents[3]
CLI_DIR = ROOT_DIR / "vendor" / "uk-grocery-cli"


class GroceryCliError(RuntimeError):
    pass


def _extract_json_payload(raw_text: str) -> str:
    text = raw_text.strip()
    if not text:
        return ""
    match = re.search(r"(\{.*\}|\[.*\])", text, re.DOTALL)
    if not match:
        raise ValueError("No JSON payload found in CLI output")
    return match.group(1)


def _coerce_price(raw: object) -> float:
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, dict):
        nested_price = raw.get("price")
        if isinstance(nested_price, (int, float, str)):
            return _coerce_price(nested_price)
    if isinstance(raw, str):
        return float(raw.replace("£", "").strip())
    raise ValueError(f"Unsupported price value: {raw!r}")


def _coerce_text(raw: object) -> str | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        return raw
    if isinstance(raw, dict):
        parts = []
        for key in ("price", "measure_amount", "measure"):
            value = raw.get(key)
            if value not in (None, ""):
                parts.append(str(value))
        return " ".join(parts) if parts else json.dumps(raw)
    if isinstance(raw, list):
        return ", ".join(str(item) for item in raw if item not in (None, ""))
    return str(raw)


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

    payload = _extract_json_payload(completed.stdout)
    if not payload:
        return []

    parsed = json.loads(payload)
    if isinstance(parsed, dict):
        items = parsed.get("items") or parsed.get("products") or []
    else:
        items = parsed

    candidates = []
    for item in items:
        try:
            candidates.append(
                ProductCandidate(
                    product_id=str(item.get("id") or item.get("product_id") or item.get("sku") or item.get("name")),
                    name=str(item.get("name") or item.get("title")),
                    price_gbp=_coerce_price(
                        item.get("price") or item.get("price_gbp") or item.get("retail_price")
                    ),
                    unit_price=_coerce_text(item.get("unit_price") or item.get("retail_price")),
                    size=_coerce_text(item.get("size") or item.get("description")),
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
    payload = _extract_json_payload(completed.stdout)
    return json.loads(payload) if payload else {"items": []}


def diagnose_cli(shop: Shop) -> dict[str, str | bool]:
    if not is_cli_available():
        return {
            "available": False,
            "authenticated": False,
            "status": "unavailable",
            "detail": "uk-grocery-cli is missing or npm is not available.",
        }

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
    except subprocess.TimeoutExpired:
        return {
            "available": True,
            "authenticated": False,
            "status": "timeout",
            "detail": "uk-grocery-cli timed out. Check network and provider login.",
        }
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        return {
            "available": True,
            "authenticated": False,
            "status": "error",
            "detail": stderr or "uk-grocery-cli command failed. Login may be required.",
        }

    payload = _extract_json_payload(completed.stdout)
    if not payload:
        return {
            "available": True,
            "authenticated": False,
            "status": "empty",
            "detail": "uk-grocery-cli returned no output.",
        }

    try:
        parsed = json.loads(payload)
    except json.JSONDecodeError:
        return {
            "available": True,
            "authenticated": False,
            "status": "invalid-json",
            "detail": "uk-grocery-cli returned invalid JSON output.",
        }

    items = parsed.get("items", []) if isinstance(parsed, dict) else []
    return {
        "available": True,
        "authenticated": True,
        "status": "ok",
        "detail": f"CLI reachable for {shop}. Basket items found: {len(items)}.",
    }

