"""
scraper.py — RivalWatch Web Scraper
=====================================
Responsibility: Fetch competitor product pages and extract product data
(name, price, in-stock status, product URL).

Rules (see AGENTS.md §3):
  - No Django ORM imports. No Gemini API calls. No print().
  - All HTTP is done via _fetch_page(url) — the ONLY function that calls
    requests.get(). This makes the entire scraper testable by mocking
    just _fetch_page() without touching requests directly.
  - scrape_competitor(competitor_dict) is the only public function.
  - Returns list[dict] — never raises on partial failure; logs warnings.
  - Prices are always returned as floats (₹ symbol and commas stripped).
  - If a page cannot be parsed, returns an empty list (graceful degradation).

Scraping strategy:
  The scraper targets Shopify-based D2C store patterns, which most Indian
  mobile accessory brands use. It tries two extraction strategies:
    1. Shopify JSON API (/products.json) — structured, reliable
    2. HTML BeautifulSoup fallback — generic product card patterns
"""

import logging
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

from intelligence.config import SCRAPE_REQUEST_TIMEOUT, SCRAPE_USER_AGENT

logger = logging.getLogger(__name__)

# Max products to extract per competitor per run (prevents runaway scrapes)
MAX_PRODUCTS_PER_RUN = 50


def _fetch_page(url: str) -> requests.Response:
    """
    Fetch a URL and return the Response object.

    This is the ONLY function in this module that calls requests.get().
    Patch this in tests: @patch('intelligence.scraper._fetch_page').

    Raises:
        requests.RequestException: On network failure or timeout.
    """
    headers = {'User-Agent': SCRAPE_USER_AGENT}
    response = requests.get(url, headers=headers, timeout=SCRAPE_REQUEST_TIMEOUT)
    response.raise_for_status()
    return response


def _clean_price(raw: Any) -> float:
    """
    Convert a raw price value to a float.

    Handles:
      - int / float passthrough
      - Strings like "₹1,299", "1299.00", "Rs. 999", "1,299.99"
      - Returns 0.0 if parsing fails.
    """
    if isinstance(raw, (int, float)):
        return float(raw)
    if not isinstance(raw, str):
        return 0.0
    cleaned = re.sub(r'[^\d.]', '', raw).lstrip('.')
    try:
        return float(cleaned) if cleaned else 0.0
    except ValueError:
        return 0.0


def _scrape_shopify_json(base_url: str) -> list[dict]:
    """
    Attempt to fetch Shopify's /products.json endpoint.

    Shopify stores expose structured product data at /products.json?limit=250.
    This is the preferred scraping method — structured and reliable.

    Returns:
        list[dict] of normalised product dicts, or [] if endpoint unavailable.
    """
    products_json_url = base_url.rstrip('/') + '/products.json?limit=250'
    try:
        response = _fetch_page(products_json_url)
        data = response.json()
    except Exception as exc:
        logger.debug("Shopify JSON endpoint not available for %s: %s", base_url, exc)
        return []

    products = data.get('products', [])
    if not products:
        return []

    results = []
    for product in products[:MAX_PRODUCTS_PER_RUN]:
        try:
            variants = product.get('variants', [])
            price = _clean_price(variants[0].get('price', 0)) if variants else 0.0
            available = any(v.get('available', True) for v in variants)
            handle = product.get('handle', '')
            product_url = f"{base_url.rstrip('/')}/products/{handle}" if handle else ''

            results.append({
                'name':        str(product.get('title', '')).strip(),
                'price':       price,
                'is_in_stock': available,
                'product_url': product_url,
            })
        except Exception as exc:
            logger.warning("Could not parse Shopify product: %s", exc)
            continue

    return results


def _scrape_html_fallback(url: str) -> list[dict]:
    """
    Generic BeautifulSoup HTML scraper for non-Shopify stores.

    Tries common product card patterns used by WooCommerce and custom stores:
      - Elements with class names containing 'product'
      - Price elements containing ₹ or Rs
      - Title/name elements near price elements

    Returns:
        list[dict] of normalised product dicts, or [] on failure.
    """
    try:
        response = _fetch_page(url)
        soup = BeautifulSoup(response.text, 'html.parser')
    except Exception as exc:
        logger.warning("HTML scrape failed for %s: %s", url, exc)
        return []

    results = []

    # Strategy: find elements whose class names suggest product cards
    product_containers = soup.find_all(
        attrs={'class': re.compile(r'product|item|card', re.IGNORECASE)},
        limit=MAX_PRODUCTS_PER_RUN,
    )

    for container in product_containers:
        try:
            # Extract name from h2, h3, or class containing 'title'/'name'
            name_el = (
                container.find(['h2', 'h3', 'h4'])
                or container.find(attrs={'class': re.compile(r'title|name', re.IGNORECASE)})
            )
            if not name_el:
                continue
            name = name_el.get_text(strip=True)
            if not name or len(name) < 3:
                continue

            # Extract price from elements containing ₹ or Rs
            price_el = container.find(
                string=re.compile(r'[₹₨]|Rs\.?\s*\d', re.IGNORECASE)
            )
            price = _clean_price(price_el.strip() if price_el else '0')

            # Check stock: look for "out of stock" text
            text_lower = container.get_text().lower()
            is_in_stock = 'out of stock' not in text_lower and 'sold out' not in text_lower

            # Extract product URL from nearest anchor
            anchor = container.find('a', href=True)
            product_url = anchor['href'] if anchor else ''

            results.append({
                'name':        name[:300],
                'price':       price,
                'is_in_stock': is_in_stock,
                'product_url': product_url,
            })
        except Exception as exc:
            logger.debug("Could not parse product container: %s", exc)
            continue

    return results


def scrape_competitor(competitor_dict: dict) -> list[dict]:
    """
    Scrape product listings for one competitor.

    This is the only public function in this module. Called by the
    run_watch management command once per active competitor.

    Args:
        competitor_dict: Dict with keys:
          - 'name'         : str  — competitor name (for logging)
          - 'website_url'  : str  — base URL
          - 'products_url' : str  — product catalogue URL (optional, falls back to website_url)

    Returns:
        list[dict] — each dict has keys: name, price, is_in_stock, product_url
        Returns [] on complete failure (never raises).

    Strategy order:
        1. Try Shopify JSON API on products_url (or website_url)
        2. If Shopify returns nothing, try HTML fallback on products_url
        3. If still nothing, try HTML fallback on website_url
    """
    name = competitor_dict.get('name', 'Unknown')
    website_url   = competitor_dict.get('website_url', '').rstrip('/')
    products_url  = competitor_dict.get('products_url', '').rstrip('/') or website_url

    if not website_url:
        logger.warning("Competitor '%s' has no website_url — skipping.", name)
        return []

    logger.info("Scraping competitor: %s (%s)", name, products_url)

    # Strategy 1: Shopify JSON
    results = _scrape_shopify_json(products_url)
    if results:
        logger.info("  ✓ Shopify JSON: %d products found for %s", len(results), name)
        return results

    # Strategy 2: HTML fallback on products_url
    results = _scrape_html_fallback(products_url)
    if results:
        logger.info("  ✓ HTML fallback (products): %d products for %s", len(results), name)
        return results

    # Strategy 3: HTML fallback on website_url (last resort)
    if products_url != website_url:
        results = _scrape_html_fallback(website_url)
        if results:
            logger.info("  ✓ HTML fallback (homepage): %d products for %s", len(results), name)
            return results

    logger.warning("  ✗ No products found for %s — all strategies failed.", name)
    return []
