"""Django admin registration for all RivalWatch models."""

from django.contrib import admin

from intelligence.models import (
    Competitor, IntelligenceReport, PriceSnapshot, ProductListing,
)


@admin.register(Competitor)
class CompetitorAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'is_active', 'last_scraped_at')
    list_filter = ('category', 'is_active')
    search_fields = ('name',)


@admin.register(ProductListing)
class ProductListingAdmin(admin.ModelAdmin):
    list_display = ('name', 'competitor', 'current_price', 'previous_price', 'is_in_stock')
    list_filter = ('competitor', 'is_in_stock')
    search_fields = ('name',)


@admin.register(PriceSnapshot)
class PriceSnapshotAdmin(admin.ModelAdmin):
    list_display = ('product', 'price', 'is_in_stock', 'scraped_at')
    list_filter = ('is_in_stock',)


@admin.register(IntelligenceReport)
class IntelligenceReportAdmin(admin.ModelAdmin):
    list_display = ('competitor', 'alert_type', 'products_tracked', 'price_changes', 'generated_at')
    list_filter = ('alert_type', 'competitor')
