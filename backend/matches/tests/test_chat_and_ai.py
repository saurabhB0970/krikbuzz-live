from django.contrib.auth.models import User
from django.test import TestCase
from rest_framework.test import APIClient

from matches.ai_service import generate_ball_commentary
from matches.engine import ensure_demo_match, record_delivery
from matches.models import AuthToken, UserProfile
from matches.rate_limit import reset_in_memory_rate_limits


class ChatAndAITests(TestCase):
    def setUp(self):
        reset_in_memory_rate_limits()
        self.client = APIClient()
        self.match = ensure_demo_match()
        self.fan = User.objects.create_user(username="chatfan@test.live", email="chatfan@test.live", password="Password1!")
        UserProfile.objects.create(user=self.fan, name="Chat Fan", role=UserProfile.ROLE_FAN)
        self.token = AuthToken.issue_for(self.fan)

    def test_chat_requires_auth(self):
        res = self.client.post("/api/matches/demo/chat", {"text": "Go India!"}, format="json")
        self.assertEqual(res.status_code, 401)

    def test_chat_rate_limit_5_per_10s_returns_429(self):
        for i in range(5):
            res = self.client.post(
                "/api/matches/demo/chat",
                {"text": f"Great shot #{i + 1}!"},
                format="json",
                HTTP_AUTHORIZATION=f"Bearer {self.token}",
            )
            self.assertEqual(res.status_code, 201, f"Message {i + 1} should succeed")

        # 6th message within 10s must return 429
        res_6 = self.client.post(
            "/api/matches/demo/chat",
            {"text": "Spam message 6"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(res_6.status_code, 429)

    def test_chat_moderation_returns_422(self):
        res = self.client.post(
            "/api/matches/demo/chat",
            {"text": "You are such a stupid idiot!"},
            format="json",
            HTTP_AUTHORIZATION=f"Bearer {self.token}",
        )
        self.assertEqual(res.status_code, 422)
        self.assertTrue(res.json().get("moderated"))

    def test_ask_grounded_stats_and_refusal(self):
        record_delivery("demo", bat_runs=6)
        record_delivery("demo", bat_runs=4)
        record_delivery("demo", bat_runs=0)

        res_score = self.client.post(
            "/api/matches/demo/ask",
            {"question": "Who is the top scorer and what is the score?"},
            format="json",
        )
        self.assertEqual(res_score.status_code, 200)
        self.assertTrue(res_score.json()["grounded"])
        self.assertIn("10", res_score.json()["answer"])

        res_dots = self.client.post(
            "/api/matches/demo/ask",
            {"question": "How many dot balls?"},
            format="json",
        )
        self.assertEqual(res_dots.status_code, 200)
        self.assertTrue(res_dots.json()["grounded"])
        self.assertIn("1 dot", res_dots.json()["answer"])

        # Unanswerable question must refuse with grounded=false
        res_weather = self.client.post(
            "/api/matches/demo/ask",
            {"question": "What is the weather forecast tomorrow and what is Rohit's salary?"},
            format="json",
        )
        self.assertEqual(res_weather.status_code, 200)
        self.assertFalse(res_weather.json()["grounded"])

    def test_ball_commentary_strictly_grounded(self):
        res = record_delivery("demo", bat_runs=6)
        text, source = generate_ball_commentary(res["ball"])
        self.assertIn("SIX", text)
        self.assertIn(res["ball"]["striker"], text)
        self.assertIn(res["ball"]["bowler"], text)
        self.assertEqual(source, "fallback")
