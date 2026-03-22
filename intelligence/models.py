"""
models.py — RivalWatch Data Models
=====================================
Responsibility: Define all four Django ORM models.

Rules (see AGENTS.md §3):
  - No logic, no API calls in this module.
  - Choice constants are class attributes — import from the model class.
  - JSONField stores lists (key_insights, alert_product_names).
  - Never rename choice DB values — they are stored as strings in the database.

Model hierarchy:
  Competitor → ProductListing → PriceSnapshot
  IntelligenceReport (standalone, linked to Competitor)
"""

from django.db import models


class Competitor(models.Model):
    """
    A brand being monitored. One competitor can have many ProductListings.

    Examples: Casetify, Spigen India, Ringke, ESR.
    """

    # ── Category choices ──────────────────────────────────────────────────
    CATEGORY_PHONE_CASES    = 'PHONE_CASES'
    CATEGORY_WATCH_BANDS    = 'WATCH_BANDS'
    CATEGORY_SCREEN_PROTECT = 'SCREEN_PROTECT'
    CATEGORY_AIRPODS        = 'AIRPODS'
    CATEGORY_MIXED          = 'MIXED'

    CATEGORY_CHOICES = [
        (CATEGORY_PHONE_CASES,    'Phone Cases'),
        (CATEGORY_WATCH_BANDS,    'Watch Bands'),
        (CATEGORY_SCREEN_PROTECT, 'Screen Protectors'),
        (CATEGORY_AIRPODS,        'AirPods Accessories'),
        (CATEGORY_MIXED,          'Mixed / General'),
    ]

    name            = models.CharField(max_length=150, unique=True)
    website_url     = models.URLField(
        help_text="Base URL of the competitor's website or product listing page.",
    )
    products_url    = models.URLField(
        blank=True,
        help_text="Direct URL to their product catalogue or /collections page.",
    )
    category        = models.CharField(
        max_length=30, choices=CATEGORY_CHOICES, default=CATEGORY_MIXED,
    )
    is_active       = models.BooleanField(
        default=True,
        help_text="Only active competitors are included in scraping runs.",
    )
    notes           = models.TextField(
        blank=True,
        help_text="Internal notes about this competitor.",
    )
    last_scraped_at = models.DateTimeField(
        null=True, blank=True,
        help_text="Timestamp of the most recent successful scrape.",
    )
    created_at      = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Competitor'
        verbose_name_plural = 'Competitors'

    def __str__(self) -> str:
        return self.name


class ProductListing(models.Model):
    """
    One product scraped from a competitor's website.

    Each product can have many PriceSnapshots over time.
    """

    # ── Product category choices ──────────────────────────────────────────
    PRODUCT_PHONE_CASE    = 'PHONE_CASE'
    PRODUCT_WATCH_BAND    = 'WATCH_BAND'
    PRODUCT_SCREEN_PROTECT = 'SCREEN_PROTECT'
    PRODUCT_AIRPODS       = 'AIRPODS'
    PRODUCT_OTHER         = 'OTHER'

    PRODUCT_CATEGORY_CHOICES = [
        (PRODUCT_PHONE_CASE,     'Phone Case'),
        (PRODUCT_WATCH_BAND,     'Watch Band'),
        (PRODUCT_SCREEN_PROTECT, 'Screen Protector'),
        (PRODUCT_AIRPODS,        'AirPods Accessory'),
        (PRODUCT_OTHER,          'Other'),
    ]

    competitor      = models.ForeignKey(
        Competitor,
        on_delete=models.CASCADE,
        related_name='products',
    )
    name            = models.CharField(max_length=300)
    product_url     = models.URLField(
        blank=True,
        help_text="Direct URL to this product's page.",
    )
    product_category = models.CharField(
        max_length=30, choices=PRODUCT_CATEGORY_CHOICES, default=PRODUCT_OTHER,
    )
    current_price   = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text="Most recently scraped price in INR.",
    )
    previous_price  = models.DecimalField(
        max_digits=10, decimal_places=2, default=0,
        help_text="Price from the previous scrape run.",
    )
    is_in_stock     = models.BooleanField(default=True)
    first_seen_at   = models.DateTimeField(auto_now_add=True)
    last_scraped_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-last_scraped_at']
        verbose_name = 'Product Listing'
        verbose_name_plural = 'Product Listings'
        unique_together = [['competitor', 'name']]

    def __str__(self) -> str:
        return f"{self.competitor.name} — {self.name}"

    def price_delta(self) -> float:
        """
        Return the percentage change from previous_price to current_price.
        Returns 0.0 if previous_price is 0 (no prior data).
        """
        if not self.previous_price or self.previous_price == 0:
            return 0.0
        delta = float(self.current_price) - float(self.previous_price)
        return round((delta / float(self.previous_price)) * 100, 2)

    def price_direction(self) -> str:
        """Return 'up', 'down', or 'flat' based on price_delta."""
        delta = self.price_delta()
        if delta > 0:
            return 'up'
        if delta < 0:
            return 'down'
        return 'flat'


class PriceSnapshot(models.Model):
    """
    Historical price record for a ProductListing at a specific point in time.

    Created once per scrape run per product. Enables price trend charts.
    """

    product    = models.ForeignKey(
        ProductListing,
        on_delete=models.CASCADE,
        related_name='price_history',
    )
    price      = models.DecimalField(max_digits=10, decimal_places=2)
    is_in_stock = models.BooleanField(default=True)
    scraped_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-scraped_at']
        verbose_name = 'Price Snapshot'
        verbose_name_plural = 'Price Snapshots'

    def __str__(self) -> str:
        return f"{self.product.name} — ₹{self.price} @ {self.scraped_at.date()}"


class IntelligenceReport(models.Model):
    """
    An AI-generated competitive intelligence brief for one competitor.

    Generated by analyzer.py using Gemini. Stored so the team can
    read past reports without re-running the analysis.
    """

    # ── Alert type choices ────────────────────────────────────────────────
    ALERT_PRICE_DROP   = 'PRICE_DROP'
    ALERT_PRICE_RISE   = 'PRICE_RISE'
    ALERT_NEW_PRODUCT  = 'NEW_PRODUCT'
    ALERT_OUT_OF_STOCK = 'OUT_OF_STOCK'
    ALERT_NONE         = 'NONE'

    ALERT_CHOICES = [
        (ALERT_PRICE_DROP,   'Significant Price Drop'),
        (ALERT_PRICE_RISE,   'Significant Price Rise'),
        (ALERT_NEW_PRODUCT,  'New Product Detected'),
        (ALERT_OUT_OF_STOCK, 'Key Product Out of Stock'),
        (ALERT_NONE,         'No Significant Alerts'),
    ]

    competitor        = models.ForeignKey(
        Competitor,
        on_delete=models.CASCADE,
        related_name='reports',
    )
    report_text       = models.TextField(
        help_text="Full AI-generated competitive intelligence brief.",
    )
    key_insights      = models.JSONField(
        default=list,
        help_text="List of 3-5 key insight strings extracted from the brief.",
    )
    alert_type        = models.CharField(
        max_length=20,
        choices=ALERT_CHOICES,
        default=ALERT_NONE,
    )
    alert_detail      = models.TextField(
        blank=True,
        help_text="Human-readable description of the alert, if any.",
    )
    products_tracked  = models.IntegerField(
        default=0,
        help_text="Number of products included in this report.",
    )
    price_changes     = models.IntegerField(
        default=0,
        help_text="Number of products with a price change since last run.",
    )
    new_products      = models.IntegerField(
        default=0,
        help_text="Number of newly detected products in this run.",
    )
    generated_at      = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-generated_at']
        verbose_name = 'Intelligence Report'
        verbose_name_plural = 'Intelligence Reports'

    def __str__(self) -> str:
        return f"{self.competitor.name} report — {self.generated_at.date()}"

    def has_alert(self) -> bool:
        return self.alert_type != self.ALERT_NONE
