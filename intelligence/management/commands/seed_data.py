"""
seed_data.py — Populate RivalWatch with realistic sample data.

Creates:
  - 5 Competitor brands (real Indian/global D2C mobile accessory competitors)
  - 20+ ProductListings with simulated price history
  - 40+ PriceSnapshots (historical data for trend charts)
  - 8 IntelligenceReports with varied alert types

Usage:
    python manage.py seed_data
    python manage.py seed_data --clear
"""

from decimal import Decimal
from django.core.management.base import BaseCommand
from django.utils import timezone
from datetime import timedelta

from intelligence.models import (
    Competitor, IntelligenceReport, PriceSnapshot, ProductListing,
)

COMPETITORS = [
    {
        'name':         'Casetify India',
        'website_url':  'https://www.casetify.com',
        'products_url': 'https://www.casetify.com/collections/iphone-cases',
        'category':     'PHONE_CASES',
        'notes':        'Premium segment. High ASP. Strong brand. Not Shopify — uses HTML fallback.',
    },
    {
        'name':         'Spigen India',
        'website_url':  'https://www.spigen.com',
        'products_url': 'https://www.spigen.com',
        'category':     'MIXED',
        'notes':        'Value-mid segment. Very high volume. Shopify store — JSON scraping works.',
    },
    {
        'name':         'Ringke',
        'website_url':  'https://www.ringkestore.com',
        'products_url': 'https://www.ringkestore.com',
        'category':     'MIXED',
        'notes':        'Korean brand. Good quality at mid price. Shopify store — JSON scraping works.',
    },
    {
        'name':         'ESR',
        'website_url':  'https://www.esrgear.com',
        'products_url': 'https://www.esrgear.com',
        'category':     'MIXED',
        'notes':        'Strong screen protector and iPad accessory lineup. Shopify store — JSON scraping works.',
    },
    {
        'name':         'Torras',
        'website_url':  'https://www.torraslife.com',
        'products_url': 'https://www.torraslife.com',
        'category':     'PHONE_CASES',
        'notes':        'Newer entrant. Competitive pricing. Growing fast on Instagram.',
    },
]

# Products per competitor: (name, category, prices_over_time, in_stock)
# prices_over_time is a list of prices from oldest to newest
PRODUCTS_DATA = {
    'Casetify India': [
        ('Ultra Impact Case iPhone 15 Pro Max', 'PHONE_CASE', [3999, 3999, 3799, 3799, 3499], True),
        ('Impact Case iPhone 15 Pro', 'PHONE_CASE', [2999, 2999, 2999, 2799, 2799], True),
        ('Clear Case iPhone 15', 'PHONE_CASE', [2499, 2499, 2299, 2299, 2299], True),
        ('Apple Watch Band Series 9 45mm', 'WATCH_BAND', [2999, 2999, 2999, 3299, 3299], True),
        ('Screen Protector iPhone 15 Pro', 'SCREEN_PROTECT', [1499, 1499, 1499, 1499, 999], True),
    ],
    'Spigen India': [
        ('Tough Armor iPhone 15 Pro Max', 'PHONE_CASE', [999, 999, 899, 849, 799], True),
        ('Ultra Hybrid iPhone 15 Pro', 'PHONE_CASE', [799, 799, 799, 749, 749], True),
        ('Slim Armor iPhone 15', 'PHONE_CASE', [699, 699, 649, 649, 599], True),
        ('Glas.tR Screen Protector iPhone 15 Pro', 'SCREEN_PROTECT', [599, 599, 549, 549, 499], True),
        ('Samsung S24 Ultra Case Tough Armor', 'PHONE_CASE', [999, 999, 999, 899, 899], True),
        ('AirPods Pro 2 Case', 'AIRPODS', [399, 399, 349, 349, 349], True),
    ],
    'Ringke': [
        ('Fusion iPhone 15 Pro Max', 'PHONE_CASE', [699, 699, 699, 649, 599], True),
        ('Onyx iPhone 15 Pro', 'PHONE_CASE', [549, 549, 499, 499, 499], True),
        ('Air Sports Apple Watch Band 45mm', 'WATCH_BAND', [799, 799, 799, 799, 699], True),
        ('TemperedGlass Screen Protector iPhone 15', 'SCREEN_PROTECT', [399, 399, 349, 349, 299], True),
    ],
    'ESR': [
        ('Armor Tough iPhone 15 Pro Max', 'PHONE_CASE', [799, 799, 749, 699, 699], True),
        ('Tempered Glass Screen Protector iPhone 15 Pro', 'SCREEN_PROTECT', [449, 449, 399, 399, 349], True),
        ('HaloLock MagSafe Case iPhone 15', 'PHONE_CASE', [1299, 1299, 1299, 1199, 1099], True),
        ('AirPods Pro 2 Case with Carabiner', 'AIRPODS', [449, 449, 399, 399, 399], True),
        ('Classic Leather Apple Watch Band', 'WATCH_BAND', [1199, 1199, 999, 999, 999], True),
    ],
    'Torras': [
        ('UPRO Ostand iPhone 15 Pro Max', 'PHONE_CASE', [1499, 1499, 1299, 1299, 1099], True),
        ('Guardian iPhone 15 Pro', 'PHONE_CASE', [999, 999, 899, 849, 799], True),
        ('Diamond Shield Screen Protector', 'SCREEN_PROTECT', [599, 599, 549, 499, 449], True),
    ],
}

SAMPLE_REPORTS = [
    {
        'competitor_name': 'Spigen India',
        'report_text': (
            'Spigen India continues its aggressive value-segment pricing strategy with a notable '
            'price drop across their Tough Armor line — the iPhone 15 Pro Max variant is now at '
            '₹799, down from ₹999, representing a 20% reduction. This positions them directly '
            'against Creslia in the ₹700-900 price band. Their screen protector line also saw '
            'across-the-board cuts averaging 15%.\n\n'
            'The AirPods Pro 2 case at ₹349 remains a loss-leader, likely driving bundled purchases. '
            'Creslia should consider a short-term promotional price on comparable SKUs to defend '
            'market share in the under-₹1000 segment. The Samsung S24 Ultra case at ₹899 shows '
            'Spigen investing in the Android segment — an area Creslia has not yet fully penetrated.\n\n'
            'Recommendation: Review Creslia phone case pricing in the ₹599-999 range. A limited '
            'time offer at -10% would maintain competitiveness without permanently eroding margin.'
        ),
        'key_insights': [
            'Tough Armor iPhone 15 Pro Max dropped 20% to ₹799 — now directly competing with Creslia',
            'Screen protector line -15% across the board — aggressive inventory clearance likely',
            'AirPods Pro 2 case at ₹349 is a clear loss-leader driving bundle sales',
        ],
        'alert_type': 'PRICE_DROP',
        'alert_detail': 'Spigen Tough Armor iPhone 15 Pro Max dropped 20% from ₹999 to ₹799',
        'products_tracked': 6, 'price_changes': 4, 'new_products': 0,
    },
    {
        'competitor_name': 'Casetify India',
        'report_text': (
            'Casetify India raised the price of their Apple Watch Band Series 9 from ₹2,999 to '
            '₹3,299 — a 10% increase — while simultaneously dropping their Ultra Impact Case '
            'for iPhone 15 Pro Max by 12.5% to ₹3,499. This signals a strategic pivot: increasing '
            'margin on accessories (bands) while driving case volume with promotional pricing.\n\n'
            'The Screen Protector iPhone 15 Pro dropped significantly from ₹1,499 to ₹999 (33%), '
            'likely to compete with Spigen\'s aggressive protector pricing. This creates a Creslia '
            'opportunity: at ₹999, Casetify screen protectors are now priced at Creslia\'s premium '
            'band, eroding the "Casetify is always expensive" perception.\n\n'
            'Creslia should maintain premium positioning on Apple Watch Bands (Casetify just '
            'validated higher pricing) and consider a quality-focused campaign against the '
            'Casetify screen protector discount.'
        ),
        'key_insights': [
            'Watch Band raised 10% to ₹3,299 — validates premium band pricing for Creslia',
            'Screen Protector dropped 33% to ₹999 — narrowing Casetify\'s premium gap significantly',
            'Ultra Impact Case -12.5% suggests volume play for Q4 season',
        ],
        'alert_type': 'PRICE_RISE',
        'alert_detail': 'Casetify Apple Watch Band Series 9 45mm increased 10% from ₹2,999 to ₹3,299',
        'products_tracked': 5, 'price_changes': 3, 'new_products': 0,
    },
    {
        'competitor_name': 'ESR',
        'report_text': (
            'ESR has launched a new product: the HaloLock MagSafe Case for iPhone 15, positioned '
            'at ₹1,299. This directly competes with Creslia\'s MagSafe-compatible phone case lineup. '
            'The product appears to be a new SKU not previously tracked, featuring magnetic alignment '
            'rings for MagSafe ecosystem compatibility.\n\n'
            'ESR\'s existing Classic Leather Apple Watch Band also saw a significant price reduction '
            'from ₹1,199 to ₹999, creating pressure on Creslia\'s leather band segment. However, '
            'ESR\'s leather quality is consistently rated lower than Creslia in Amazon reviews.\n\n'
            'Recommended action: Run a Google Ads search campaign targeting "HaloLock alternative" '
            'and "MagSafe case India" keywords to intercept ESR customers. Highlight Creslia\'s '
            'drop-proof rating advantage in ad copy.'
        ),
        'key_insights': [
            'NEW: HaloLock MagSafe Case launched at ₹1,299 — direct competitor to Creslia MagSafe line',
            'Leather Watch Band -17% to ₹999 — price competition but quality gap favours Creslia',
            'ESR now covers all 4 Creslia categories: cases, protectors, bands, AirPods',
        ],
        'alert_type': 'NEW_PRODUCT',
        'alert_detail': 'ESR launched HaloLock MagSafe Case for iPhone 15 at ₹1,299',
        'products_tracked': 5, 'price_changes': 2, 'new_products': 1,
    },
    {
        'competitor_name': 'Ringke',
        'report_text': (
            'Ringke shows consistent gradual price erosion across their portfolio — the Air Sports '
            'Watch Band dropped from ₹799 to ₹699 this period. While individual drops are modest, '
            'the cumulative effect over 5 periods shows an 8-12% structural price decline across '
            'their accessories line.\n\n'
            'No new products were detected. Ringke appears to be in a steady-state phase without '
            'significant launches or promotions. Their TemperedGlass screen protector now at ₹299 '
            'is the lowest-priced option in our tracked competitor set for iPhone 15 protection.\n\n'
            'No immediate action required. Continue monitoring for new iPhone 16 SKUs which Ringke '
            'typically launches 4-6 weeks after device release.'
        ),
        'key_insights': [
            'Watch Band gradual -12.5% decline to ₹699 — sustained value positioning',
            'Screen protector at ₹299 is now the market lowest among tracked competitors',
            'No new products — Ringke likely preparing iPhone 16 SKUs',
        ],
        'alert_type': 'NONE',
        'alert_detail': '',
        'products_tracked': 4, 'price_changes': 2, 'new_products': 0,
    },
    {
        'competitor_name': 'Torras',
        'report_text': (
            'Torras is showing aggressive pricing on their UPRO Ostand iPhone 15 Pro Max case, '
            'now at ₹1,099 — down from ₹1,499 launch price, a 27% reduction in 5 periods. '
            'This product features a built-in stand mechanism which differentiates it from '
            'standard cases and may justify initial premium pricing.\n\n'
            'Torras is a fast-growing brand primarily driven by Instagram and YouTube creator '
            'partnerships. Their Diamond Shield screen protector at ₹449 is gaining traction '
            'in the mid-segment. Their overall trajectory suggests they are building market share '
            'ahead of eventual price stabilisation.\n\n'
            'Watch: Torras is the most active social media competitor. Consider increasing '
            'Creslia\'s influencer marketing budget for phone case content to compete for '
            'the same audience.'
        ),
        'key_insights': [
            'UPRO Ostand -27% from launch — aggressive market share strategy confirmed',
            'Diamond Shield screen protector gaining mid-segment traction at ₹449',
            'Torras is Creslia\'s primary Instagram/YouTube competitor — outspending needed',
        ],
        'alert_type': 'PRICE_DROP',
        'alert_detail': 'Torras UPRO Ostand iPhone 15 Pro Max dropped 27% from launch price to ₹1,099',
        'products_tracked': 3, 'price_changes': 3, 'new_products': 0,
    },
]


class Command(BaseCommand):
    help = 'Seed RivalWatch with 5 competitors, 20+ products, price history, and 5 reports.'

    def add_arguments(self, parser):
        parser.add_argument('--clear', action='store_true', help='Delete all data before seeding.')

    def handle(self, *args, **options):
        if options['clear']:
            IntelligenceReport.objects.all().delete()
            PriceSnapshot.objects.all().delete()
            ProductListing.objects.all().delete()
            Competitor.objects.all().delete()
            self.stdout.write(self.style.WARNING('Cleared all existing data.'))

        now = timezone.now()

        # Create competitors
        competitor_map = {}
        for data in COMPETITORS:
            comp, _ = Competitor.objects.get_or_create(
                name=data['name'],
                defaults={
                    'website_url':    data['website_url'],
                    'products_url':   data['products_url'],
                    'category':       data['category'],
                    'notes':          data['notes'],
                    'last_scraped_at': now,
                },
            )
            competitor_map[comp.name] = comp
            self.stdout.write(f'  Competitor: {comp.name}')

        # Create products + price history
        total_products = 0
        total_snapshots = 0
        for comp_name, products in PRODUCTS_DATA.items():
            comp = competitor_map[comp_name]
            for name, category, prices, in_stock in products:
                listing, _ = ProductListing.objects.get_or_create(
                    competitor=comp,
                    name=name,
                    defaults={
                        'product_category': category,
                        'previous_price':   Decimal(str(prices[-2])),
                        'current_price':    Decimal(str(prices[-1])),
                        'is_in_stock':      in_stock,
                    },
                )
                # Create historical snapshots (one per week going back)
                for i, price in enumerate(prices):
                    weeks_ago = len(prices) - i - 1
                    scraped_at = now - timedelta(weeks=weeks_ago)
                    snap = PriceSnapshot(
                        product=listing,
                        price=Decimal(str(price)),
                        is_in_stock=in_stock,
                    )
                    snap.save()
                    # Manually set scraped_at since auto_now_add=True
                    PriceSnapshot.objects.filter(pk=snap.pk).update(scraped_at=scraped_at)
                    total_snapshots += 1
                total_products += 1

        # Create intelligence reports
        total_reports = 0
        for report_data in SAMPLE_REPORTS:
            comp = competitor_map[report_data.pop('competitor_name')]
            IntelligenceReport.objects.create(competitor=comp, **report_data)
            total_reports += 1

        self.stdout.write(self.style.SUCCESS(
            f'\nSeeded: {len(COMPETITORS)} competitors · '
            f'{total_products} products · '
            f'{total_snapshots} price snapshots · '
            f'{total_reports} intelligence reports'
        ))
        self.stdout.write('Open http://127.0.0.1:8000/ to view the dashboard.')
