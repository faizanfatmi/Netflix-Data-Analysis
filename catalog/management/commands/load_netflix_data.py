from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction
import pandas as pd

from analytics_engine import load_and_clean_netflix_data
from catalog.models import DatasetAudit, NetflixTitle


def _to_date(value) -> date | None:
    if pd.isna(value):
        return None
    return value.date()


def _to_int_or_none(value) -> int | None:
    if pd.isna(value):
        return None
    return int(value)


class Command(BaseCommand):
    help = "Clean netflix_titles.csv and load records into the Django database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            type=str,
            default=str(getattr(settings, "NETFLIX_DATASET_PATH", "netflix_titles.csv")),
            help="Path to the netflix_titles.csv file.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        csv_path = Path(options["csv"])
        df, audit = load_and_clean_netflix_data(csv_path)

        records = [
            NetflixTitle(
                show_id=row["show_id"],
                content_type=row["type"],
                title=row["title"],
                director=row["director"],
                cast=row["cast"],
                country=row["country"],
                date_added=_to_date(row["date_added_dt"]),
                date_added_display=row["date_added"],
                year_added=_to_int_or_none(row["year_added"]),
                month_added=_to_int_or_none(row["month_added"]),
                release_year=int(row["release_year"]),
                release_lag_years=_to_int_or_none(row["release_lag_years"]),
                rating=row["rating"],
                audience_tier=row["audience_tier"],
                duration=row["duration"],
                duration_value=int(row["duration_value"]),
                duration_unit=row["duration_unit"],
                listed_in=row["listed_in"],
                description=row["description"],
            )
            for _, row in df.iterrows()
        ]

        NetflixTitle.objects.all().delete()
        NetflixTitle.objects.bulk_create(records, batch_size=1000)

        DatasetAudit.objects.all().delete()
        DatasetAudit.objects.create(
            source_filename=csv_path.name,
            row_count=audit["row_count"],
            raw_total_missing=audit["raw_total_missing"],
            shifted_fixed=audit["shifted_rating_duration_fixed"],
            whitespace_trimmed=audit["whitespace_trimmed_count"],
            audit_json=audit,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Loaded {len(records):,} cleaned Netflix titles "
                f"(fixed {audit['shifted_rating_duration_fixed']} rating/duration shifts, "
                f"trimmed {audit['whitespace_trimmed_count']} text fields)."
            )
        )
