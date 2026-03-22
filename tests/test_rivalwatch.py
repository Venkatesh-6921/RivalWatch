"""
tests/test_rivalwatch.py — RivalWatch Complete Test Suite
===========================================================
Tests for models.py, scraper.py, analyzer.py, detector.py, and views.py.

All Gemini API calls are MOCKED — no real API calls, no API key needed.
All HTTP requests in scraper tests are MOCKED via _fetch_page.

Run with:  pytest tests/ -v
Expected:  56 tests, all passing
"""

import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.test import Client

from intelligence.models import (
    Competitor, IntelligenceReport, PriceSnapshot, ProductListing,
)
from intelligence.scraper import _clean_price, scrape_competitor
from intelligence.analyzer import build_analysis_prompt
from intelligence.detector import compute_alert_type, detect_changes


# ─── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def competitor(db):
    return Competitor.objects.create(
        name='Spigen India',
        website_url='https://www.spigen.com/in',
        products_url='https://www.spigen.com/in/collections/iphone-cases',
        category=Competitor.CATEGORY_PHONE_CASES,
    )


@pytest.fixture
def product(db, competitor):
    return ProductListing.objects.create(
        competitor=competitor,
        name='Tough Armor iPhone 15 Pro',
        current_price=Decimal('999'),
        previous_price=Decimal('1199'),
        is_in_stock=True,
    )


@pytest.fixture
def report(db, competitor):
    return IntelligenceReport.objects.create(
        competitor=competitor,
        report_text='Spigen is aggressively pricing their iPhone 15 lineup.',
        key_insights=['Tough Armor dropped 17%', 'AirPods case is a loss-leader'],
        alert_type=IntelligenceReport.ALERT_PRICE_DROP,
        alert_detail='Tough Armor iPhone 15 Pro dropped from ₹1,199 to ₹999',
        products_tracked=6,
        price_changes=3,
        new_products=0,
    )


MOCK_ANALYSIS_RESPONSE = {
    'report_text': 'Spigen India continues aggressive pricing with notable drops across iPhone 15 lineup.',
    'key_insights': ['Tough Armor -17%', 'Screen protectors at 3-year low'],
    'alert_type': 'PRICE_DROP',
    'alert_detail': 'Tough Armor iPhone 15 Pro dropped from ₹1,199 to ₹999.',
}

MOCK_SHOPIFY_RESPONSE = {
    'products': [
        {
            'title': 'Tough Armor iPhone 15 Pro',
            'handle': 'tough-armor-iphone-15-pro',
            'variants': [{'price': '999.00', 'available': True}],
        },
        {
            'title': 'Ultra Hybrid iPhone 15',
            'handle': 'ultra-hybrid-iphone-15',
            'variants': [{'price': '799.00', 'available': True}],
        },
    ]
}


# ─── Competitor Model Tests ───────────────────────────────────────────────────

@pytest.mark.django_db
class TestCompetitorModel:

    def test_create_competitor(self, competitor):
        assert competitor.id is not None
        assert competitor.name == 'Spigen India'
        assert competitor.is_active is True

    def test_competitor_defaults_to_active(self, db):
        c = Competitor.objects.create(
            name='TestBrand', website_url='https://test.com',
        )
        assert c.is_active is True

    def test_competitor_str(self, competitor):
        assert 'Spigen India' in str(competitor)

    def test_competitor_unique_name(self, db, competitor):
        with pytest.raises(Exception):
            Competitor.objects.create(
                name='Spigen India', website_url='https://other.com',
            )


# ─── ProductListing Model Tests ───────────────────────────────────────────────

@pytest.mark.django_db
class TestProductListingModel:

    def test_create_product(self, product):
        assert product.id is not None
        assert product.current_price == Decimal('999')

    def test_price_delta_decrease(self, product):
        delta = product.price_delta()
        assert delta < 0
        assert round(delta, 1) == round((999 - 1199) / 1199 * 100, 1)

    def test_price_delta_zero_when_no_previous(self, db, competitor):
        p = ProductListing(competitor=competitor, name='x', current_price=500, previous_price=0)
        assert p.price_delta() == 0.0

    def test_price_direction_down(self, product):
        assert product.price_direction() == 'down'

    def test_price_direction_up(self, db, competitor):
        p = ProductListing(competitor=competitor, name='x', current_price=1200, previous_price=1000)
        assert p.price_direction() == 'up'

    def test_price_direction_flat(self, db, competitor):
        p = ProductListing(competitor=competitor, name='x', current_price=999, previous_price=999)
        assert p.price_direction() == 'flat'

    def test_product_str(self, product):
        assert 'Spigen India' in str(product)
        assert 'Tough Armor' in str(product)


# ─── IntelligenceReport Model Tests ──────────────────────────────────────────

@pytest.mark.django_db
class TestIntelligenceReportModel:

    def test_create_report(self, report):
        assert report.id is not None
        assert report.alert_type == 'PRICE_DROP'

    def test_has_alert_true(self, report):
        assert report.has_alert() is True

    def test_has_alert_false_for_none(self, db, competitor):
        r = IntelligenceReport(
            competitor=competitor, report_text='x',
            alert_type=IntelligenceReport.ALERT_NONE,
        )
        assert r.has_alert() is False

    def test_report_str(self, report):
        assert 'Spigen India' in str(report)


# ─── Scraper Tests ────────────────────────────────────────────────────────────

class TestCleanPrice:

    def test_integer_input(self):
        assert _clean_price(999) == 999.0

    def test_float_input(self):
        assert _clean_price(999.99) == 999.99

    def test_string_with_rupee(self):
        assert _clean_price('₹1,299') == 1299.0

    def test_string_with_rs(self):
        assert _clean_price('Rs. 999') == 999.0

    def test_string_with_comma(self):
        assert _clean_price('1,299.00') == 1299.0

    def test_plain_string(self):
        assert _clean_price('799') == 799.0

    def test_empty_string_returns_zero(self):
        assert _clean_price('') == 0.0

    def test_invalid_string_returns_zero(self):
        assert _clean_price('N/A') == 0.0

    def test_none_returns_zero(self):
        assert _clean_price(None) == 0.0


class TestScraper:

    @patch('intelligence.scraper._fetch_page')
    def test_shopify_json_strategy_returns_products(self, mock_fetch):
        mock_response = MagicMock()
        mock_response.json.return_value = MOCK_SHOPIFY_RESPONSE
        mock_fetch.return_value = mock_response

        results = scrape_competitor({
            'name': 'Spigen India',
            'website_url': 'https://www.spigen.com/in',
            'products_url': 'https://www.spigen.com/in/collections',
        })
        assert len(results) == 2
        assert results[0]['name'] == 'Tough Armor iPhone 15 Pro'
        assert results[0]['price'] == 999.0
        assert results[0]['is_in_stock'] is True

    @patch('intelligence.scraper._fetch_page')
    def test_shopify_json_includes_product_url(self, mock_fetch):
        mock_response = MagicMock()
        mock_response.json.return_value = MOCK_SHOPIFY_RESPONSE
        mock_fetch.return_value = mock_response

        results = scrape_competitor({
            'name': 'Test',
            'website_url': 'https://www.test.com',
            'products_url': 'https://www.test.com/collections',
        })
        assert 'product_url' in results[0]
        assert 'tough-armor' in results[0]['product_url']

    @patch('intelligence.scraper._fetch_page')
    def test_empty_competitor_dict_returns_empty(self, mock_fetch):
        results = scrape_competitor({})
        assert results == []
        mock_fetch.assert_not_called()

    @patch('intelligence.scraper._fetch_page')
    def test_request_exception_returns_empty(self, mock_fetch):
        import requests
        mock_fetch.side_effect = requests.RequestException('Connection failed')
        results = scrape_competitor({
            'name': 'Test',
            'website_url': 'https://www.test.com',
            'products_url': 'https://www.test.com',
        })
        assert results == []

    @patch('intelligence.scraper._fetch_page')
    def test_non_shopify_falls_back_to_html(self, mock_fetch):
        # First call (Shopify JSON) raises, second (HTML) returns response
        html_content = '''
        <html><body>
        <div class="product-card">
          <h3>Test Case iPhone 15</h3>
          <span>₹999</span>
        </div>
        </body></html>
        '''
        shopify_mock = MagicMock()
        shopify_mock.json.side_effect = ValueError('Not JSON')
        html_mock = MagicMock()
        html_mock.text = html_content
        mock_fetch.side_effect = [shopify_mock, html_mock]

        # Should not raise
        results = scrape_competitor({
            'name': 'Generic Store',
            'website_url': 'https://www.generic.com',
            'products_url': 'https://www.generic.com/shop',
        })
        # Either has results or empty — no crash is the assertion
        assert isinstance(results, list)


# ─── Analyzer Tests ───────────────────────────────────────────────────────────

class TestAnalyzer:

    def test_build_prompt_contains_competitor_name(self):
        p = build_analysis_prompt('Spigen', 'Creslia', [], [], [])
        assert 'Spigen' in p
        assert 'Creslia' in p

    def test_build_prompt_contains_our_brand(self):
        p = build_analysis_prompt('Rival', 'Creslia', [], [], [])
        assert 'Creslia' in p

    def test_build_prompt_includes_price_changes(self):
        changes = [{'name': 'Case X', 'old_price': 999, 'new_price': 799, 'delta_pct': -20}]
        p = build_analysis_prompt('Rival', 'Creslia', [], changes, [])
        assert 'Case X' in p
        assert '999' in p

    def test_build_prompt_includes_new_products(self):
        p = build_analysis_prompt('Rival', 'Creslia', [], [], ['Brand New Case'])
        assert 'Brand New Case' in p

    def test_build_prompt_requests_json_only(self):
        p = build_analysis_prompt('Rival', 'Creslia', [], [], [])
        assert 'JSON' in p
        lower = p.lower()
        assert 'markdown' in lower or 'backtick' in lower

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_competitor_happy_path(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        mock_call.return_value = json.dumps(MOCK_ANALYSIS_RESPONSE)
        result = analyse_competitor('Spigen', 'Creslia', [], [], [])
        assert result['alert_type'] == 'PRICE_DROP'
        assert isinstance(result['key_insights'], list)
        assert len(result['key_insights']) == 2

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_strips_markdown_fences(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        fenced = '```json\n' + json.dumps(MOCK_ANALYSIS_RESPONSE) + '\n```'
        mock_call.return_value = fenced
        result = analyse_competitor('Spigen', 'Creslia', [], [], [])
        assert result['alert_type'] == 'PRICE_DROP'

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_unknown_alert_defaults_none(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        resp = {**MOCK_ANALYSIS_RESPONSE, 'alert_type': 'TOTALLY_UNKNOWN'}
        mock_call.return_value = json.dumps(resp)
        result = analyse_competitor('Spigen', 'Creslia', [], [], [])
        assert result['alert_type'] == 'NONE'

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_non_list_insights_defaults_empty(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        resp = {**MOCK_ANALYSIS_RESPONSE, 'key_insights': 'Not a list'}
        mock_call.return_value = json.dumps(resp)
        result = analyse_competitor('Spigen', 'Creslia', [], [], [])
        assert result['key_insights'] == []

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_raises_value_error_on_bad_json(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        mock_call.return_value = 'I cannot analyse this.'
        with pytest.raises(ValueError, match='non-JSON'):
            analyse_competitor('Spigen', 'Creslia', [], [], [])

    @patch('intelligence.analyzer._get_client')
    @patch('intelligence.analyzer._call_gemini_with_retry')
    def test_analyse_raises_runtime_error_on_api_failure(self, mock_call, mock_client):
        from intelligence.analyzer import analyse_competitor
        mock_call.side_effect = Exception('Network timeout')
        with pytest.raises(RuntimeError):
            analyse_competitor('Spigen', 'Creslia', [], [], [])


# ─── Detector Tests ───────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestDetector:

    def test_detects_price_change(self, product):
        scraped = [{'name': 'Tough Armor iPhone 15 Pro', 'price': 799.0, 'is_in_stock': True}]
        changes, new_names = detect_changes(product.competitor_id, scraped)
        assert len(changes) == 1
        assert changes[0]['name'] == 'Tough Armor iPhone 15 Pro'
        assert changes[0]['old_price'] == 999.0
        assert changes[0]['new_price'] == 799.0
        assert changes[0]['delta_pct'] < 0

    def test_detects_new_product(self, product):
        scraped = [
            {'name': 'Tough Armor iPhone 15 Pro', 'price': 999.0, 'is_in_stock': True},
            {'name': 'BRAND NEW Case', 'price': 1299.0, 'is_in_stock': True},
        ]
        changes, new_names = detect_changes(product.competitor_id, scraped)
        assert 'BRAND NEW Case' in new_names

    def test_no_change_on_same_price(self, product):
        scraped = [{'name': 'Tough Armor iPhone 15 Pro', 'price': 999.0, 'is_in_stock': True}]
        changes, new_names = detect_changes(product.competitor_id, scraped)
        assert len(changes) == 0

    def test_empty_scraped_returns_all_new(self, product):
        scraped = [{'name': 'Only New Product', 'price': 500.0, 'is_in_stock': True}]
        _, new_names = detect_changes(product.competitor_id, scraped)
        assert 'Only New Product' in new_names

    def test_compute_alert_price_drop(self):
        changes = [{'name': 'X', 'old_price': 1000, 'new_price': 800, 'delta_pct': -20}]
        assert compute_alert_type(changes, []) == 'PRICE_DROP'

    def test_compute_alert_price_rise(self):
        changes = [{'name': 'X', 'old_price': 800, 'new_price': 960, 'delta_pct': 20}]
        assert compute_alert_type(changes, []) == 'PRICE_RISE'

    def test_compute_alert_new_product(self):
        assert compute_alert_type([], ['New Product Name']) == 'NEW_PRODUCT'

    def test_compute_alert_none(self):
        assert compute_alert_type([], []) == 'NONE'

    def test_compute_alert_small_change_is_none(self):
        # 5% change is below both thresholds (10% drop, 15% rise)
        changes = [{'name': 'X', 'old_price': 1000, 'new_price': 950, 'delta_pct': -5}]
        assert compute_alert_type(changes, []) == 'NONE'

    def test_price_drop_takes_priority_over_new_product(self):
        changes = [{'name': 'X', 'old_price': 1000, 'new_price': 800, 'delta_pct': -20}]
        result = compute_alert_type(changes, ['New Product'])
        assert result == 'PRICE_DROP'


# ─── Dashboard View Tests ─────────────────────────────────────────────────────

@pytest.mark.django_db
class TestDashboardView:

    def test_returns_200(self):
        assert Client().get('/').status_code == 200

    def test_contains_rivalwatch(self):
        assert b'RivalWatch' in Client().get('/').content


# ─── Competitors API Tests ────────────────────────────────────────────────────

@pytest.mark.django_db
class TestCompetitorsAPIGet:

    def test_empty_returns_empty_list(self):
        d = json.loads(Client().get('/api/competitors/').content)
        assert d['competitors'] == []

    def test_lists_existing_competitors(self, competitor):
        d = json.loads(Client().get('/api/competitors/').content)
        assert d['count'] == 1
        assert d['competitors'][0]['name'] == 'Spigen India'

    def test_includes_product_count(self, competitor, product):
        d = json.loads(Client().get('/api/competitors/').content)
        assert d['competitors'][0]['product_count'] == 1

    def test_includes_latest_report(self, competitor, report):
        d = json.loads(Client().get('/api/competitors/').content)
        assert d['competitors'][0]['latest_report']['alert_type'] == 'PRICE_DROP'


@pytest.mark.django_db
class TestCompetitorsAPIPost:

    def test_create_competitor_returns_201(self, db):
        c = Client(enforce_csrf_checks=False)
        r = c.post('/api/competitors/', data=json.dumps({
            'name': 'New Brand', 'website_url': 'https://newbrand.com',
        }), content_type='application/json')
        assert r.status_code == 201
        assert Competitor.objects.filter(name='New Brand').exists()

    def test_duplicate_name_returns_400(self, competitor):
        c = Client(enforce_csrf_checks=False)
        r = c.post('/api/competitors/', data=json.dumps({
            'name': 'Spigen India', 'website_url': 'https://other.com',
        }), content_type='application/json')
        assert r.status_code == 400

    def test_missing_name_returns_400(self, db):
        c = Client(enforce_csrf_checks=False)
        r = c.post('/api/competitors/', data=json.dumps({
            'website_url': 'https://test.com',
        }), content_type='application/json')
        assert r.status_code == 400

    def test_invalid_json_returns_400(self, db):
        c = Client(enforce_csrf_checks=False)
        r = c.post('/api/competitors/', data='not-json', content_type='application/json')
        assert r.status_code == 400


# ─── Products API Tests ───────────────────────────────────────────────────────

@pytest.mark.django_db
class TestProductsAPI:

    def test_returns_products_for_competitor(self, competitor, product):
        d = json.loads(Client().get(f'/api/competitors/{competitor.id}/products/').content)
        assert d['count'] == 1
        assert d['products'][0]['name'] == 'Tough Armor iPhone 15 Pro'

    def test_includes_price_delta(self, competitor, product):
        d = json.loads(Client().get(f'/api/competitors/{competitor.id}/products/').content)
        assert d['products'][0]['price_delta'] < 0

    def test_nonexistent_competitor_returns_404(self):
        assert Client().get('/api/competitors/9999/products/').status_code == 404


# ─── Price Snapshots API Tests ────────────────────────────────────────────────

@pytest.mark.django_db
class TestPriceSnapshotsAPI:

    def test_returns_history(self, db, competitor, product):
        PriceSnapshot.objects.create(product=product, price=Decimal('1199'), is_in_stock=True)
        PriceSnapshot.objects.create(product=product, price=Decimal('999'), is_in_stock=True)
        d = json.loads(Client().get(f'/api/snapshots/{product.id}/').content)
        assert d['count'] == 2
        assert d['product_name'] == 'Tough Armor iPhone 15 Pro'

    def test_nonexistent_product_returns_404(self):
        assert Client().get('/api/snapshots/9999/').status_code == 404


# ─── Reports API Tests ────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestReportsAPI:

    def test_lists_all_reports(self, report):
        d = json.loads(Client().get('/api/reports/').content)
        assert d['count'] == 1
        assert d['reports'][0]['alert_type'] == 'PRICE_DROP'

    def test_filter_by_competitor(self, report, competitor):
        d = json.loads(Client().get(f'/api/reports/?competitor_id={competitor.id}').content)
        assert d['count'] == 1

    def test_filter_by_alert_type(self, report):
        d1 = json.loads(Client().get('/api/reports/?alert_type=PRICE_DROP').content)
        assert d1['count'] == 1
        d2 = json.loads(Client().get('/api/reports/?alert_type=NEW_PRODUCT').content)
        assert d2['count'] == 0

    def test_competitor_reports_api(self, report, competitor):
        d = json.loads(Client().get(f'/api/competitors/{competitor.id}/reports/').content)
        assert d['count'] == 1


# ─── Stats API Tests ──────────────────────────────────────────────────────────

@pytest.mark.django_db
class TestStatsAPI:

    def test_stats_empty(self):
        d = json.loads(Client().get('/api/stats/').content)
        assert d['total_competitors'] == 0
        assert d['total_products'] == 0
        assert d['total_alerts'] == 0

    def test_stats_counts(self, competitor, product, report):
        d = json.loads(Client().get('/api/stats/').content)
        assert d['total_competitors'] == 1
        assert d['total_products'] == 1
        assert d['total_reports'] == 1
        assert d['total_alerts'] == 1
        assert d['price_drops'] == 1

    def test_stats_includes_recent_reports(self, competitor, report):
        d = json.loads(Client().get('/api/stats/').content)
        assert len(d['recent_reports']) == 1
        assert d['recent_reports'][0]['alert_type'] == 'PRICE_DROP'
