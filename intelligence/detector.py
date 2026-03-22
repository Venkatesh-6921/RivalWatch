"""
detector.py — RivalWatch Change Detector
==========================================
Responsibility: Compare newly scraped product data against the existing
database and detect price changes and new products.

Rules (see AGENTS.md §3):
  - No API calls in this module.
  - Django ORM is imported and used here (unlike scraper/analyzer).
  - Two public functions: detect_changes() and compute_alert_type().
  - This module is the ONLY place that computes price deltas for the report.
  - All threshold comparisons use constants from config.py.
"""

import logging
from decimal import Decimal

from intelligence.config import (
    PRICE_DROP_ALERT_THRESHOLD,
    PRICE_RISE_ALERT_THRESHOLD,
)

logger = logging.getLogger(__name__)


def detect_changes(
    competitor_id: int,
    scraped_products: list[dict],
) -> tuple[list[dict], list[str]]:
    """
    Compare scraped products against the current DB state.

    Imports Django ORM models locally to avoid circular imports and to
    keep this module testable in isolation.

    Args:
        competitor_id   : PK of the Competitor being processed.
        scraped_products: List of product dicts from scraper.scrape_competitor().

    Returns:
        Tuple of:
          - price_changes : list[dict] — products with a changed price.
            Each dict: {name, old_price, new_price, delta_pct}
          - new_product_names : list[str] — names of newly seen products.
    """
    # Import here to avoid circular imports at module load time
    from intelligence.models import ProductListing

    existing = {
        p.name: p
        for p in ProductListing.objects.filter(competitor_id=competitor_id)
    }

    price_changes: list[dict] = []
    new_product_names: list[str] = []

    for product in scraped_products:
        name = str(product.get('name', '')).strip()
        new_price = Decimal(str(product.get('price', 0)))

        if name in existing:
            old_price = existing[name].current_price
            if old_price and old_price > 0 and new_price != old_price:
                delta_pct = float((new_price - old_price) / old_price * 100)
                price_changes.append({
                    'name':      name,
                    'old_price': float(old_price),
                    'new_price': float(new_price),
                    'delta_pct': round(delta_pct, 2),
                })
        else:
            new_product_names.append(name)

    return price_changes, new_product_names


def compute_alert_type(
    price_changes: list[dict],
    new_product_names: list[str],
) -> str:
    """
    Determine the most important alert type for this scrape run.

    Priority order (highest first):
      1. PRICE_DROP  — any product dropped >= PRICE_DROP_ALERT_THRESHOLD %
      2. PRICE_RISE  — any product rose   >= PRICE_RISE_ALERT_THRESHOLD %
      3. NEW_PRODUCT — any new product detected
      4. NONE        — no significant changes

    Returns one of: 'PRICE_DROP', 'PRICE_RISE', 'NEW_PRODUCT', 'NONE'
    """
    for change in price_changes:
        delta = change.get('delta_pct', 0)
        if delta <= -PRICE_DROP_ALERT_THRESHOLD:
            return 'PRICE_DROP'

    for change in price_changes:
        delta = change.get('delta_pct', 0)
        if delta >= PRICE_RISE_ALERT_THRESHOLD:
            return 'PRICE_RISE'

    if new_product_names:
        return 'NEW_PRODUCT'

    return 'NONE'
