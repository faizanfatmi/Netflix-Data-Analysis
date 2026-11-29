from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from analytics_engine import (
    NetflixRecommender,
    compute_eda_summary,
    explode_multi_value,
    load_and_clean_netflix_data,
)
from catalog.models import DatasetAudit, NetflixTitle


class AnalyticsEngineTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.df, cls.audit = load_and_clean_netflix_data()
        cls.recommender = NetflixRecommender(cls.df)

    def test_cleaning_repairs_shifted_ratings_and_whitespace(self):
        self.assertEqual(len(self.df), 8807)
        self.assertEqual(self.audit["shifted_rating_duration_fixed"], 3)
        self.assertEqual(self.audit["raw_total_missing"], 4307)
        self.assertEqual(self.audit["near_duplicate_groups"], 4)

        # Ensure no duration leaked into rating after cleaning
        self.assertFalse(self.df["rating"].str.contains("min", na=False).any())

        # Verify repaired Louis C.K. specials
        repaired = self.df.set_index("show_id").loc[["s5542", "s5795", "s5814"]]
        self.assertEqual(repaired.loc["s5542", "duration"], "74 min")
        self.assertEqual(repaired.loc["s5542", "rating"], "Unknown")
        self.assertEqual(repaired.loc["s5795", "duration"], "84 min")
        self.assertEqual(repaired.loc["s5814", "duration"], "66 min")

        # Verify non-breaking space removed from 'Consequences'
        conseq = self.df[self.df["show_id"] == "s6530"]["title"].iloc[0]
        self.assertEqual(conseq, "Consequences")

    def test_exploded_genres_and_countries(self):
        genres = explode_multi_value(self.df["listed_in"], exclude_unknown=True)
        countries = explode_multi_value(self.df["country"], exclude_unknown=True)
        self.assertEqual(genres.nunique(), 42)
        self.assertEqual(countries.nunique(), 122)
        self.assertEqual(genres.value_counts().index[0], "International Movies")
        self.assertEqual(countries.value_counts().index[0], "United States")

    def test_eda_summary_slicing(self):
        tv_summary = compute_eda_summary(self.df, audit=self.audit, content_type="TV Show")
        self.assertEqual(tv_summary["kpis"]["total_titles"], 2676)
        self.assertEqual(tv_summary["kpis"]["movies_count"], 0)
        self.assertEqual(tv_summary["kpis"]["tv_shows_count"], 2676)

    def test_recommender_similarity_and_query(self):
        recs = self.recommender.recommend_similar("s3686", top_n=5, content_type="TV Show")
        self.assertEqual(len(recs), 5)
        self.assertTrue(all(r["type"] == "TV Show" for r in recs))
        self.assertTrue(all(r["show_id"] != "s3686" for r in recs))

        q_recs = self.recommender.recommend_by_query("time travel mystery sci-fi", top_n=5)
        self.assertGreater(len(q_recs), 0)
        self.assertGreater(q_recs[0]["score"], 0)


class CatalogWebAppTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_netflix_data")

    def setUp(self):
        self.client = Client()

    def test_database_loaded_idempotently(self):
        self.assertEqual(NetflixTitle.objects.count(), 8807)
        self.assertEqual(DatasetAudit.objects.count(), 1)
        call_command("load_netflix_data")
        self.assertEqual(NetflixTitle.objects.count(), 8807)

    def test_dashboard_and_insights_pages(self):
        resp = self.client.get(reverse("catalog:dashboard"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Netflix Global Catalog Intelligence")

        resp_ins = self.client.get(reverse("catalog:insights"))
        self.assertEqual(resp_ins.status_code, 200)
        self.assertContains(resp_ins, "Before vs. After Data Cleaning Audit")
        self.assertContains(resp_ins, "s5542")

    def test_explore_filtering_exact_genre_and_pagination(self):
        resp = self.client.get(reverse("catalog:explore"), {"genre": "Dramas"})
        self.assertEqual(resp.status_code, 200)
        # Exploded count for 'Dramas' is 2427 (not matching 'TV Dramas' only)
        self.assertEqual(resp.context["total_results"], 2427)

        resp_search = self.client.get(reverse("catalog:explore"), {"q": "Inception", "type": "Movie"})
        self.assertEqual(resp_search.status_code, 200)
        self.assertContains(resp_search, "Inception")

    def test_title_detail_and_404(self):
        resp = self.client.get(reverse("catalog:title_detail", args=["s341"]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Inception")
        self.assertContains(resp, "More Like")

        resp_404 = self.client.get(reverse("catalog:title_detail", args=["s999999"]))
        self.assertEqual(resp_404.status_code, 404)

    def test_recommender_pages(self):
        resp_title = self.client.get(reverse("catalog:recommender"), {"mode": "title", "seed_q": "Inception"})
        self.assertEqual(resp_title.status_code, 200)
        self.assertContains(resp_title, "Inception")

        resp_query = self.client.get(
            reverse("catalog:recommender"),
            {"mode": "query", "query": "time travel mystery sci-fi"},
        )
        self.assertEqual(resp_query.status_code, 200)
        self.assertContains(resp_query, "See You Yesterday")

    def test_json_and_csv_apis(self):
        api_eda = self.client.get(reverse("catalog:api_analytics"), {"type": "Movie", "year_from": "2018"})
        self.assertEqual(api_eda.status_code, 200)
        data = api_eda.json()
        self.assertEqual(data["kpis"]["tv_shows_count"], 0)
        self.assertGreater(data["kpis"]["movies_count"], 0)

        api_rec = self.client.get(reverse("catalog:api_recommend"), {"show_id": "s341", "limit": "4"})
        self.assertEqual(api_rec.status_code, 200)
        self.assertEqual(len(api_rec.json()["results"]), 4)

        api_bad = self.client.get(reverse("catalog:api_recommend"))
        self.assertEqual(api_bad.status_code, 400)

        api_missing = self.client.get(reverse("catalog:api_recommend"), {"show_id": "nope"})
        self.assertEqual(api_missing.status_code, 404)

        api_suggest = self.client.get(reverse("catalog:api_title_suggest"), {"q": "Stranger"})
        self.assertEqual(api_suggest.status_code, 200)
        self.assertTrue(any(item["show_id"] == "s3686" for item in api_suggest.json()["results"]))

        api_csv = self.client.get(reverse("catalog:api_export"), {"q": "Inception"})
        self.assertEqual(api_csv.status_code, 200)
        self.assertIn("text/csv", api_csv["Content-Type"])
        body = b"".join(api_csv.streaming_content).decode("utf-8")
        self.assertIn("s341,Movie,Inception", body)
