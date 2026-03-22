"""
run_watch.py — RivalWatch Scrape + Analyse Cycle
==================================================
Management command that:
  1. Iterates over all active competitors
  2. Scrapes their product listings
  3. Saves/updates ProductListings and creates PriceSnapshots
  4. Detects price changes and new products
  5. Calls Gemini to generate an IntelligenceReport
  6. Prints a structured summary to the terminal

Usage:
    python manage.py run_watch                    # All active competitors
    python manage.py run_watch --competitor "Spigen India"  # One only
    python manage.py run_watch --dry-run          # Scrape only, no AI, no DB writes

Schedule via cron:
    0 9 * * 1 /path/to/venv/bin/python manage.py run_watch  # Weekly Monday 9am
"""

import logging
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from intelligence.analyzer import analyse_competitor
from intelligence.config import PRICE_DROP_ALERT_THRESHOLD, PRICE_RISE_ALERT_THRESHOLD
from intelligence.detector import compute_alert_type, detect_changes
from intelligence.models import (
    Competitor, IntelligenceReport, PriceSnapshot, ProductListing,
)
from intelligence.scraper import scrape_competitor

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Run a full competitive intelligence scrape + analysis cycle.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--competitor',
            type=str,
            default=None,
            help='Name of a specific competitor to run. Runs all if omitted.',
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            default=False,
            help='Scrape and detect changes but do NOT call Gemini or write to DB.',
        )

    def handle(self, *args, **options):
        target_name = options.get('competitor')
        dry_run     = options.get('dry_run', False)

        if dry_run:
            self.stdout.write(self.style.WARNING('DRY RUN — no DB writes, no Gemini calls.'))

        qs = Competitor.objects.filter(is_active=True)
        if target_name:
            qs = qs.filter(name__iexact=target_name)
            if not qs.exists():
                self.stderr.write(self.style.ERROR(f"No active competitor named '{target_name}'."))
                return

        competitors = list(qs)
        if not competitors:
            self.stdout.write(self.style.WARNING('No active competitors found.'))
            return

        self.stdout.write(
            self.style.SUCCESS(f'\n▶ RivalWatch — processing {len(competitors)} competitor(s)\n')
        )

        total_products = 0
        total_changes  = 0
        total_new      = 0
        total_alerts   = 0

        for competitor in competitors:
            self.stdout.write(f'── {competitor.name}')
            result = self._process_competitor(competitor, dry_run)
            total_products += result['products']
            total_changes  += result['changes']
            total_new      += result['new']
            if result['alert'] != 'NONE':
                total_alerts += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'\n✓ Complete — '
                f'{total_products} products · '
                f'{total_changes} price changes · '
                f'{total_new} new products · '
                f'{total_alerts} alert(s)\n'
            )
        )

    def _process_competitor(
        self, competitor: Competitor, dry_run: bool,
    ) -> dict:
        """Process one competitor. Returns summary dict."""
        # Step 1: Scrape
        scraped = scrape_competitor({
            'name':         competitor.name,
            'website_url':  competitor.website_url,
            'products_url': competitor.products_url,
        })
        self.stdout.write(f'   Scraped: {len(scraped)} products')

        if not scraped:
            self.stdout.write(self.style.WARNING('   No products found — skipping.\n'))
            return {'products': 0, 'changes': 0, 'new': 0, 'alert': 'NONE'}

        # Step 2: Detect changes (reads DB)
        price_changes, new_product_names = detect_changes(competitor.id, scraped)
        self.stdout.write(
            f'   Changes: {len(price_changes)} price · {len(new_product_names)} new'
        )

        if not dry_run:
            # Step 3: Persist products and snapshots
            self._save_products(competitor, scraped, price_changes, new_product_names)
            competitor.last_scraped_at = timezone.now()
            competitor.save(update_fields=['last_scraped_at'])

        # Step 4: Compute local alert type (used if AI analysis skipped)
        local_alert = compute_alert_type(price_changes, new_product_names)

        # Step 5: Gemini analysis
        alert_type = local_alert
        if not dry_run:
            try:
                analysis = analyse_competitor(
                    competitor_name=competitor.name,
                    our_brand='Creslia',
                    product_data=scraped,
                    price_changes=price_changes,
                    new_products=new_product_names,
                )
                alert_type = analysis['alert_type']
                IntelligenceReport.objects.create(
                    competitor=competitor,
                    report_text=analysis['report_text'],
                    key_insights=analysis['key_insights'],
                    alert_type=analysis['alert_type'],
                    alert_detail=analysis['alert_detail'],
                    products_tracked=len(scraped),
                    price_changes=len(price_changes),
                    new_products=len(new_product_names),
                )
                self.stdout.write(
                    f'   Alert: {self.style.SUCCESS(analysis["alert_type"])}'
                    if analysis['alert_type'] != 'NONE'
                    else '   Alert: None'
                )
            except (EnvironmentError, ValueError, RuntimeError) as exc:
                self.stderr.write(self.style.WARNING(f'   AI analysis failed: {exc}'))
        else:
            self.stdout.write(f'   [DRY RUN] Alert would be: {local_alert}')

        self.stdout.write('')
        return {
            'products': len(scraped),
            'changes':  len(price_changes),
            'new':      len(new_product_names),
            'alert':    alert_type,
        }

    def _save_products(
        self,
        competitor: Competitor,
        scraped: list[dict],
        price_changes: list[dict],
        new_product_names: list[str],
    ) -> None:
        """Upsert ProductListings and create PriceSnapshots."""
        changed_names = {c['name'] for c in price_changes}

        for product in scraped:
            name      = str(product.get('name', '')).strip()
            new_price = Decimal(str(product.get('price', 0)))
            in_stock  = bool(product.get('is_in_stock', True))
            url       = str(product.get('product_url', ''))

            if not name:
                continue

            listing, created = ProductListing.objects.get_or_create(
                competitor=competitor,
                name=name,
                defaults={
                    'current_price':  new_price,
                    'previous_price': new_price,
                    'is_in_stock':    in_stock,
                    'product_url':    url,
                },
            )

            if not created:
                listing.previous_price = listing.current_price
                listing.current_price  = new_price
                listing.is_in_stock    = in_stock
                if url:
                    listing.product_url = url
                listing.save()

            # Always create a snapshot for trend charts
            PriceSnapshot.objects.create(
                product=listing,
                price=new_price,
                is_in_stock=in_stock,
            )
