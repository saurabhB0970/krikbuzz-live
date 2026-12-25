from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from matches.engine import ensure_demo_match, record_delivery, score_prediction
from matches.models import AuthToken, Prediction, UserProfile


class PredictionAndLeaderboardTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.match = ensure_demo_match()

        self.fan1 = User.objects.create_user(username="f1@test.live", email="f1@test.live", password="Password1!")
        UserProfile.objects.create(user=self.fan1, name="Exact Fan", role=UserProfile.ROLE_FAN)
        self.t1 = AuthToken.issue_for(self.fan1)

        self.fan2 = User.objects.create_user(username="f2@test.live", email="f2@test.live", password="Password1!")
        UserProfile.objects.create(user=self.fan2, name="Near Fan", role=UserProfile.ROLE_FAN)
        self.t2 = AuthToken.issue_for(self.fan2)

        self.fan3 = User.objects.create_user(username="f3@test.live", email="f3@test.live", password="Password1!")
        UserProfile.objects.create(user=self.fan3, name="Miss Fan", role=UserProfile.ROLE_FAN)
        self.t3 = AuthToken.issue_for(self.fan3)

    def test_score_matrix_10_3_0(self):
        self.assertEqual(score_prediction("0-5", "0-5"), (10, "exact"))
        self.assertEqual(score_prediction("6-10", "6-10"), (10, "exact"))
        self.assertEqual(score_prediction("11+", "11+"), (10, "exact"))
        self.assertEqual(score_prediction("0-5", "6-10"), (3, "near"))
        self.assertEqual(score_prediction("6-10", "0-5"), (3, "near"))
        self.assertEqual(score_prediction("6-10", "11+"), (3, "near"))
        self.assertEqual(score_prediction("11+", "6-10"), (3, "near"))
        self.assertEqual(score_prediction("0-5", "11+"), (0, "miss"))
        self.assertEqual(score_prediction("11+", "0-5"), (0, "miss"))

    def test_prediction_auth_duplicate_and_lock_rules(self):
        # Unauth -> 401
        res = self.client.post("/api/matches/demo/predictions", {"innings": 1, "over": 1, "bucket": "0-5"}, format="json")
        self.assertEqual(res.status_code, 401)

        # Valid prediction before over 1 starts -> 201
        res1 = self.client.post(
            "/api/matches/demo/predictions",
            {"innings": 1, "over": 1, "bucket": "11+"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.t1}",
        )
        self.assertEqual(res1.status_code, 201)

        # Duplicate for same user/match/innings/over -> 409
        res_dup = self.client.post(
            "/api/matches/demo/predictions",
            {"innings": 1, "over": 1, "bucket": "6-10"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.t1}",
        )
        self.assertEqual(res_dup.status_code, 409)

        # Other fans predict before over 1 starts
        self.client.post(
            "/api/matches/demo/predictions",
            {"innings": 1, "over": 1, "bucket": "6-10"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.t2}",
        )

        # First ball of over 1 starts -> over 1 is now LOCKED
        record_delivery("demo", bat_runs=4)
        res_locked = self.client.post(
            "/api/matches/demo/predictions",
            {"innings": 1, "over": 1, "bucket": "0-5"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.t3}",
        )
        self.assertEqual(res_locked.status_code, 409)

        # Fan 3 can still predict over 2 (not started)
        res_over2 = self.client.post(
            "/api/matches/demo/predictions",
            {"innings": 1, "over": 2, "bucket": "0-5"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.t3}",
        )
        self.assertEqual(res_over2.status_code, 201)

    def test_settlement_and_leaderboard_ranking(self):
        # All 3 predict over 1 before any ball
        self.client.post("/api/matches/demo/predictions", {"innings": 1, "over": 1, "bucket": "11+"}, format="json", HTTP_AUTHORIZATION=f"Bearer {self.t1}")
        self.client.post("/api/matches/demo/predictions", {"innings": 1, "over": 1, "bucket": "6-10"}, format="json", HTTP_AUTHORIZATION=f"Bearer {self.t2}")
        self.client.post("/api/matches/demo/predictions", {"innings": 1, "over": 1, "bucket": "0-5"}, format="json", HTTP_AUTHORIZATION=f"Bearer {self.t3}")

        # Complete over 1 with 12 runs (bucket "11+")
        for _ in range(6):
            record_delivery("demo", bat_runs=2)

        lb_res = self.client.get("/api/matches/demo/leaderboard")
        self.assertEqual(lb_res.status_code, 200)
        lb = lb_res.json()["leaderboard"]
        self.assertEqual(len(lb), 3)
        self.assertEqual(lb[0]["name"], "Exact Fan")
        self.assertEqual(lb[0]["points"], 10)
        self.assertEqual(lb[0]["exact_hits"], 1)
        self.assertEqual(lb[1]["name"], "Near Fan")
        self.assertEqual(lb[1]["points"], 3)
        self.assertEqual(lb[1]["near_hits"], 1)
        self.assertEqual(lb[2]["name"], "Miss Fan")
        self.assertEqual(lb[2]["points"], 0)
