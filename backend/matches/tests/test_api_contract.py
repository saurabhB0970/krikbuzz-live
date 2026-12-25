from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from matches.engine import ensure_demo_match, record_delivery
from matches.models import AuthToken, UserProfile


class ApiContractTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.match = ensure_demo_match()

        self.admin_user = User.objects.create_user(
            username="admin@test.live", email="admin@test.live", password="Password123!"
        )
        UserProfile.objects.create(user=self.admin_user, name="Admin", role=UserProfile.ROLE_ADMIN)
        self.admin_token = AuthToken.issue_for(self.admin_user)

        self.fan_user = User.objects.create_user(
            username="fan@test.live", email="fan@test.live", password="Password123!"
        )
        UserProfile.objects.create(user=self.fan_user, name="Fan", role=UserProfile.ROLE_FAN)
        self.fan_token = AuthToken.issue_for(self.fan_user)

    def test_health_endpoint(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json(), {"status": "ok"})

    def test_signup_forces_fan_role_and_returns_token(self):
        res = self.client.post(
            "/api/auth/signup",
            {
                "email": "newfan@test.live",
                "password": "StrongPassword1!",
                "name": "New Fan",
                "role": "admin",  # Attempt privilege escalation; server must ignore
            },
            format="json",
        )
        self.assertEqual(res.status_code, 201)
        data = res.json()
        self.assertIn("token", data)
        self.assertEqual(data["user"]["email"], "newfan@test.live")
        self.assertEqual(data["user"]["name"], "New Fan")
        self.assertEqual(data["user"]["role"], "fan")

    def test_login_and_me_bearer_auth(self):
        res = self.client.post(
            "/api/auth/login",
            {"email": "fan@test.live", "password": "Password123!"},
            format="json",
        )
        self.assertEqual(res.status_code, 200)
        token = res.json()["token"]
        me_res = self.client.get("/api/auth/me", HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(me_res.status_code, 200)
        self.assertEqual(me_res.json()["user"]["role"], "fan")

    def test_login_wrong_password_rejected(self):
        res = self.client.post(
            "/api/auth/login",
            {"email": "fan@test.live", "password": "wrongpassword"},
            format="json",
        )
        self.assertEqual(res.status_code, 401)

    def test_matches_lists_demo_match(self):
        res = self.client.get("/api/matches")
        self.assertEqual(res.status_code, 200)
        ids = [m["id"] for m in res.json()]
        self.assertIn("demo", ids)

    def test_simulate_requires_admin_role(self):
        # Unauthenticated -> 401
        res_unauth = self.client.post("/api/matches/demo/simulate", {"action": "step"}, format="json")
        self.assertEqual(res_unauth.status_code, 401)

        # Fan -> 403
        res_fan = self.client.post(
            "/api/matches/demo/simulate",
            {"action": "step"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.fan_token}",
        )
        self.assertEqual(res_fan.status_code, 403)

        # Admin -> 200
        res_admin = self.client.post(
            "/api/matches/demo/simulate",
            {"action": "step", "outcome": "4"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.admin_token}",
        )
        self.assertEqual(res_admin.status_code, 200)
        self.assertEqual(res_admin.json()["ball"]["bat_runs"], 4)

    def test_balls_since_replay_ascending_order(self):
        for r in [0, 1, 2, 4, 6]:
            record_delivery("demo", bat_runs=r)
        res = self.client.get("/api/matches/demo/balls?since=2")
        self.assertEqual(res.status_code, 200)
        balls = res.json()["balls"]
        seqs = [b["seq"] for b in balls]
        self.assertEqual(seqs, [3, 4, 5])
