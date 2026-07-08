from __future__ import annotations

import math
import os

from app.schemas import CartLineItem, CartResult, PlanRequest, ProductCandidate, ShoppingList
from app.tools.grocery_search import search_products


def _mock_candidate(ingredient: str) -> ProductCandidate:
    return ProductCandidate(
        product_id=f"mock-{ingredient.lower().replace(' ', '-')}",
        name=f"{ingredient.title()} (placeholder)",
        price_gbp=2.5,
        source="cli",
    )


def _pick_candidate(ingredient: str, candidates: list[ProductCandidate]) -> ProductCandidate:
    if not candidates:
        return _mock_candidate(ingredient)
    return min(candidates, key=lambda candidate: candidate.price_gbp)


def _estimate_purchase_quantity(quantity: float, unit: str) -> int:
    normalized = unit.strip().lower()
    if normalized in {"g", "gram", "grams", "ml"}:
        return max(1, math.ceil(quantity / 500))
    if normalized in {"kg", "kilogram", "kilograms", "l", "litre", "litres"}:
        return max(1, math.ceil(quantity))
    if normalized in {"wraps"}:
        return max(1, math.ceil(quantity / 8))
    if normalized in {"fillets"}:
        return max(1, math.ceil(quantity / 2))
    return max(1, math.ceil(quantity))


class BudgetShopperAgent:
    def build_cart(self, request: PlanRequest, shopping_list: ShoppingList) -> CartResult:
        line_items: list[CartLineItem] = []
        notes: list[str] = []
        live_match_failures: list[str] = []
        require_live = os.getenv("REQUIRE_LIVE_GROCERY", "false").lower() in {"1", "true", "yes"}

        for item in shopping_list.items:
            candidates, source_path = search_products(request.shop, item.ingredient)
            candidate = _pick_candidate(item.ingredient, candidates)
            if not candidates:
                notes.append(f"No live result for {item.ingredient}; used a placeholder estimate.")
                live_match_failures.append(f"{item.ingredient} ({source_path})")

            qty = _estimate_purchase_quantity(item.quantity, item.unit)
            total = round(candidate.price_gbp * qty, 2)
            line_items.append(
                CartLineItem(
                    ingredient=item.ingredient,
                    product_id=candidate.product_id,
                    name=candidate.name,
                    price_gbp=candidate.price_gbp,
                    qty=qty,
                    total_gbp=total,
                    source="mock" if not candidates else candidate.source,
                    substitution_note=None if source_path == "cli" else f"Resolved via {source_path}",
                )
            )

        total_gbp = round(sum(line.total_gbp for line in line_items), 2)
        if total_gbp > request.budget_gbp:
            notes.append("Cart total is above budget; cheapest available matches were selected.")

        if require_live and live_match_failures:
            unresolved = ", ".join(live_match_failures)
            raise RuntimeError(
                "Live grocery lookup is required but unavailable for: "
                f"{unresolved}. Ensure uk-grocery-cli is installed/authenticated or enable browser fallback."
            )

        return CartResult(
            line_items=line_items,
            total_gbp=total_gbp,
            budget_gbp=request.budget_gbp,
            within_budget=total_gbp <= request.budget_gbp,
            notes=notes,
        )

