from django.db import models


class NetflixTitle(models.Model):
    """Cleaned Netflix Movie or TV Show record loaded from netflix_titles.csv."""

    MOVIE = "Movie"
    TV_SHOW = "TV Show"
    CONTENT_TYPE_CHOICES = [
        (MOVIE, "Movie"),
        (TV_SHOW, "TV Show"),
    ]

    show_id = models.CharField(max_length=20, unique=True, db_index=True)
    content_type = models.CharField(
        max_length=20, choices=CONTENT_TYPE_CHOICES, db_index=True
    )
    title = models.CharField(max_length=300, db_index=True)
    director = models.TextField(default="Unknown")
    cast = models.TextField(default="Unknown")
    country = models.CharField(max_length=300, default="Unknown", db_index=True)
    date_added = models.DateField(null=True, blank=True, db_index=True)
    date_added_display = models.CharField(max_length=60, default="Unknown")
    year_added = models.IntegerField(null=True, blank=True, db_index=True)
    month_added = models.IntegerField(null=True, blank=True)
    release_year = models.IntegerField(db_index=True)
    release_lag_years = models.IntegerField(null=True, blank=True)
    rating = models.CharField(max_length=30, default="Unknown", db_index=True)
    audience_tier = models.CharField(
        max_length=30, default="Unrated / Unknown", db_index=True
    )
    duration = models.CharField(max_length=40)
    duration_value = models.IntegerField(default=0)
    duration_unit = models.CharField(max_length=20, default="min")
    listed_in = models.CharField(max_length=300)
    description = models.TextField()

    class Meta:
        ordering = ["-release_year", "title"]
        indexes = [
            models.Index(fields=["content_type", "release_year"]),
            models.Index(fields=["content_type", "rating"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.release_year})"

    @staticmethod
    def _split_clean(raw: str, exclude_unknown: bool = True) -> list[str]:
        items = [part.strip() for part in str(raw).split(",") if part.strip()]
        if exclude_unknown:
            items = [item for item in items if item.lower() != "unknown"]
        return items

    @property
    def genre_list(self) -> list[str]:
        return self._split_clean(self.listed_in, exclude_unknown=True)

    @property
    def country_list(self) -> list[str]:
        return self._split_clean(self.country, exclude_unknown=True)

    @property
    def director_list(self) -> list[str]:
        return self._split_clean(self.director, exclude_unknown=True)

    @property
    def cast_list(self) -> list[str]:
        return self._split_clean(self.cast, exclude_unknown=True)


class DatasetAudit(models.Model):
    """Stores data cleaning diagnostics from the most recent dataset import."""

    source_filename = models.CharField(max_length=255, default="netflix_titles.csv")
    row_count = models.IntegerField(default=0)
    raw_total_missing = models.IntegerField(default=0)
    shifted_fixed = models.IntegerField(default=0)
    whitespace_trimmed = models.IntegerField(default=0)
    audit_json = models.JSONField(default=dict)
    loaded_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Dataset Audit"
        verbose_name_plural = "Dataset Audits"

    def __str__(self) -> str:
        return f"{self.source_filename} ({self.row_count:,} rows)"
