"""
analyzer.py — RivalWatch Gemini AI Analyzer
=============================================
Responsibility: Build analysis prompts, call the Gemini API, parse the
JSON response, and return a structured intelligence dict.

Rules (see AGENTS.md §3):
  - No Django ORM imports. No file I/O. No print().
  - All prompt engineering is ONLY in build_analysis_prompt().
  - GEMINI_API_KEY accessed lazily via _get_client() — never at import time.
  - Uses google-genai (google.genai) — NOT deprecated google.generativeai.
  - All returned scores/counts are clamped or defaulted to safe values.
  - Markdown fences are always stripped before json.loads().
"""

import json
import logging
from typing import Any

from google import genai
from tenacity import retry, stop_after_attempt, wait_fixed, retry_if_exception_type

from intelligence.config import (
    get_gemini_api_key,
    GEMINI_MODEL,
    MAX_RETRIES,
    RETRY_DELAY_SECONDS,
)

logger = logging.getLogger(__name__)

# Valid alert type values — must match IntelligenceReport.ALERT_CHOICES DB values exactly
VALID_ALERT_TYPES = {
    'PRICE_DROP', 'PRICE_RISE', 'NEW_PRODUCT', 'OUT_OF_STOCK', 'NONE',
}


def _get_client() -> genai.Client:
    """Create Gemini client lazily — never at import time."""
    return genai.Client(api_key=get_gemini_api_key())


def build_analysis_prompt(
    competitor_name: str,
    our_brand: str,
    product_data: list[dict],
    price_changes: list[dict],
    new_products: list[dict],
) -> str:
    """
    Build the Gemini prompt for competitive intelligence analysis.

    Instructs Gemini to return ONLY pure JSON — no markdown, no preamble.

    Args:
        competitor_name : Name of the competitor being analysed.
        our_brand       : Our brand name (Creslia) for context.
        product_data    : List of current product dicts (name, price, in_stock).
        price_changes   : List of dicts with name, old_price, new_price, delta_pct.
        new_products    : List of newly detected product name strings.
    """
    products_summary = '\n'.join(
        f"  - {p['name']}: ₹{p.get('price', 0)} ({'In Stock' if p.get('is_in_stock') else 'Out of Stock'})"
        for p in product_data[:20]
    ) or '  (No products detected)'

    price_changes_summary = '\n'.join(
        f"  - {c['name']}: ₹{c['old_price']} → ₹{c['new_price']} ({c['delta_pct']:+.1f}%)"
        for c in price_changes
    ) or '  (No price changes detected)'

    new_products_summary = '\n'.join(
        f"  - {name}"
        for name in new_products[:10]
    ) or '  (No new products detected)'

    return f"""You are a senior competitive intelligence analyst for {our_brand}, a D2C mobile
accessories brand selling phone cases, Apple Watch bands, screen protectors, and AirPods accessories.

Analyse the following data about competitor {competitor_name} and produce a strategic intelligence brief.

COMPETITOR: {competitor_name}
OUR BRAND: {our_brand}

CURRENT PRODUCT CATALOGUE ({len(product_data)} products tracked):
{products_summary}

PRICE CHANGES SINCE LAST RUN:
{price_changes_summary}

NEWLY DETECTED PRODUCTS:
{new_products_summary}

ANALYSIS INSTRUCTIONS:
  - Identify strategic pricing patterns (premium, budget, aggressive discounting).
  - Highlight any price drops or rises that {our_brand} should respond to.
  - Assess new product launches and their competitive threat.
  - Provide actionable recommendations for {our_brand}'s pricing and product strategy.
  - Be specific, data-driven, and avoid generic statements.

ALERT RULES (choose the most important single alert):
  - PRICE_DROP   : A key product dropped in price significantly
  - PRICE_RISE   : A key product increased in price significantly
  - NEW_PRODUCT  : A new product was detected that competes with {our_brand}
  - OUT_OF_STOCK : A key competitor product went out of stock (opportunity)
  - NONE         : No significant alerts this run

OUTPUT INSTRUCTIONS:
  Respond with ONLY a valid JSON object. No markdown. No backticks. No explanation.

{{
  "report_text"  : "<3-4 paragraph professional intelligence brief>",
  "key_insights" : ["<insight 1>", "<insight 2>", "<insight 3>"],
  "alert_type"   : "<one of: PRICE_DROP, PRICE_RISE, NEW_PRODUCT, OUT_OF_STOCK, NONE>",
  "alert_detail" : "<one sentence describing the alert, or empty string if NONE>"
}}
"""


@retry(
    stop=stop_after_attempt(MAX_RETRIES),
    wait=wait_fixed(RETRY_DELAY_SECONDS),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
def _call_gemini_with_retry(client: genai.Client, prompt: str) -> str:
    """Call Gemini and return raw text. Retried up to MAX_RETRIES times."""
    response = client.models.generate_content(model=GEMINI_MODEL, contents=prompt)
    return response.text.strip()


def analyse_competitor(
    competitor_name: str,
    our_brand: str,
    product_data: list[dict],
    price_changes: list[dict],
    new_products: list[dict],
) -> dict[str, Any]:
    """
    Generate a competitive intelligence brief using the Gemini API.

    This is the only public function in this module.
    Called by the run_watch management command after scraping.

    Args:
        competitor_name : Competitor's display name.
        our_brand       : Our brand name for context in the brief.
        product_data    : Current scraped product list.
        price_changes   : List of price change dicts with delta_pct.
        new_products    : List of newly detected product name strings.

    Returns:
        dict with keys: report_text, key_insights (list), alert_type, alert_detail

    Raises:
        EnvironmentError: If GEMINI_API_KEY is not configured.
        RuntimeError: If API call fails after all retries.
        ValueError: If Gemini returns non-JSON or unrecognised structure.
    """
    client = _get_client()
    prompt = build_analysis_prompt(
        competitor_name, our_brand,
        product_data, price_changes, new_products,
    )

    try:
        raw_text = _call_gemini_with_retry(client, prompt)
    except Exception as exc:
        raise RuntimeError(
            f"Gemini API failed for '{competitor_name}' after {MAX_RETRIES} retries: {exc}"
        ) from exc

    # Strip accidental markdown fences
    clean = raw_text.strip()
    if clean.startswith('```'):
        lines = [ln for ln in clean.splitlines() if not ln.strip().startswith('```')]
        clean = '\n'.join(lines).strip()

    try:
        data: dict = json.loads(clean)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Gemini returned non-JSON for '{competitor_name}'.\n"
            f"Raw: {raw_text}\nError: {exc}"
        ) from exc

    # Validate alert_type
    alert_type = str(data.get('alert_type', 'NONE')).upper()
    if alert_type not in VALID_ALERT_TYPES:
        logger.warning(
            "Unknown alert_type '%s' from Gemini — defaulting to NONE", alert_type
        )
        alert_type = 'NONE'

    # Validate key_insights
    insights = data.get('key_insights', [])
    if not isinstance(insights, list):
        insights = []
    insights = [str(i).strip() for i in insights if i]

    return {
        'report_text':  str(data.get('report_text', '')).strip(),
        'key_insights': insights,
        'alert_type':   alert_type,
        'alert_detail': str(data.get('alert_detail', '')).strip(),
    }
