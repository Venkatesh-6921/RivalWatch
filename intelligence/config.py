"""
config.py — RivalWatch Configuration
=======================================
Responsibility: Load all environment variables and expose get_gemini_api_key().

Rules (see AGENTS.md §5):
  - get_gemini_api_key() is a FUNCTION — never a module-level constant.
  - Tests import analyzer.py without a .env present.
  - _get_client() is only called when a real API call is about to be made.
"""

import os


def get_gemini_api_key() -> str:
    """
    Return the Gemini API key from the environment.

    This is a function (not a constant) so that tests can import
    analyzer.py without needing GEMINI_API_KEY set.

    Raises:
        EnvironmentError: If GEMINI_API_KEY is not set.
    """
    key = os.getenv('GEMINI_API_KEY', '')
    if not key:
        raise EnvironmentError(
            'GEMINI_API_KEY is not set. Add it to your .env file.'
        )
    return key


# ── Model and retry configuration ────────────────────────────────────────────
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-1.5-flash')
MAX_RETRIES = int(os.getenv('MAX_RETRIES', '3'))
RETRY_DELAY_SECONDS = int(os.getenv('RETRY_DELAY_SECONDS', '2'))

# ── Scraper configuration ────────────────────────────────────────────────────
SCRAPE_REQUEST_TIMEOUT = int(os.getenv('SCRAPE_REQUEST_TIMEOUT', '15'))
SCRAPE_USER_AGENT = os.getenv(
    'SCRAPE_USER_AGENT',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
    '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
)

# ── Alert threshold configuration ────────────────────────────────────────────
PRICE_DROP_ALERT_THRESHOLD = int(os.getenv('PRICE_DROP_ALERT_THRESHOLD', '10'))
PRICE_RISE_ALERT_THRESHOLD = int(os.getenv('PRICE_RISE_ALERT_THRESHOLD', '15'))
