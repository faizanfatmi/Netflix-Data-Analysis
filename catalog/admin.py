from django.contrib import admin

from .models import DatasetAudit, NetflixTitle


@admin.register(NetflixTitle)
class NetflixTitleAdmin(admin.ModelAdmin):
    list_display = (
        "show_id",
        "title",
        "content_type",
        "release_year",
        "rating",
        "audience_tier",
        "duration",
        "year_added",
    )
    list_filter = ("content_type", "audience_tier", "rating", "year_added")
    search_fields = ("show_id", "title", "director", "cast", "listed_in", "country")
    ordering = ("-release_year", "title")
    list_per_page = 50


@admin.register(DatasetAudit)
class DatasetAuditAdmin(admin.ModelAdmin):
    list_display = (
        "source_filename",
        "row_count",
        "raw_total_missing",
        "shifted_fixed",
        "whitespace_trimmed",
        "loaded_at",
    )
    readonly_fields = ("loaded_at", "audit_json")
