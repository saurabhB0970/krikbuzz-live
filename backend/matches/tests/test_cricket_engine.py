from django.db import IntegrityError
from django.test import TestCase

from matches.ai_service import generate_innings_summary
from matches.engine import build_scorecard, ensure_demo_match, record_delivery
from matches.models import Ball


class CricketEngineTests(TestCase):
    def setUp(self):
        self.match = ensure_demo_match()

    def test_legal_balls_vs_wides_and_noballs_over_math(self):
        # 2 legal balls -> 0.2
        record_delivery("demo", bat_runs=1)
        record_delivery("demo", bat_runs=0)
        # Wide -> adds 1 extra, does NOT increment legal ball count (still 0.2)
        res_wd = record_delivery("demo", extra_type=Ball.EXTRA_WIDE, extra_runs=1)
        self.assertFalse(res_wd["ball"]["is_legal"])
        self.assertEqual(res_wd["ball"]["over_display"], "0.2")
        # No-ball with 4 off the bat -> 5 total runs, still 0.2
        res_nb = record_delivery("demo", bat_runs=4, extra_type=Ball.EXTRA_NOBALL, extra_runs=1)
        self.assertFalse(res_nb["ball"]["is_legal"])
        self.assertEqual(res_nb["ball"]["over_display"], "0.2")
        self.assertEqual(res_nb["ball"]["total_runs"], 5)

        # 4 more legal balls complete the over -> 1.0
        for r in [2, 0, 4, 1]:
            last = record_delivery("demo", bat_runs=r)
        self.assertEqual(last["ball"]["over_display"], "1.0")
        self.assertTrue(last["over_completed"])

        sc = build_scorecard(self.match.__class__.objects.get(id="demo"))
        self.assertEqual(sc["overs_display"], "1.0")
        self.assertEqual(sc["legal_balls"], 6)
        self.assertEqual(sc["extras"], 2)
        self.assertEqual(sc["wides"], 1)
        self.assertEqual(sc["noballs"], 1)
        # Total runs = 1 + 0 + 1(wd) + 5(nb+4) + 2 + 0 + 4 + 1 = 14
        self.assertEqual(sc["score"], 14)

    def test_monotonic_unique_seq_constraint(self):
        r1 = record_delivery("demo", bat_runs=4)
        b1 = Ball.objects.get(id=r1["ball_id"])
        with self.assertRaises(IntegrityError):
            Ball.objects.create(
                match=self.match,
                seq=b1.seq,  # duplicate seq for same match
                innings=1,
                over_number=1,
                legal_ball_in_over=2,
                over_display="0.2",
                striker=b1.striker,
                non_striker=b1.non_striker,
                bowler=b1.bowler,
            )

    def test_wicket_increments_and_switches_batter(self):
        opener_id = self.match.striker_id
        res = record_delivery("demo", is_wicket=True, wicket_type="bowled")
        self.match.refresh_from_db()
        self.assertEqual(res["scorecard"]["wickets"], 1)
        self.assertNotEqual(self.match.striker_id, opener_id)
        self.assertEqual(res["scorecard"]["bowlers"][0]["wickets"], 1)

    def test_innings_transition_and_summary_highlights(self):
        # 5 overs = 30 legal balls completes innings 1
        last = None
        for i in range(30):
            last = record_delivery("demo", bat_runs=1 if i % 2 == 0 else 2)
        self.assertTrue(last["innings_ended"])
        self.assertIsNotNone(last["innings_summary_facts"])
        self.match.refresh_from_db()
        self.assertEqual(self.match.current_innings, 2)
        self.assertEqual(self.match.target, 46)  # 15*1 + 15*2 + 1

        summary_text, highlights, source = generate_innings_summary(last["innings_summary_facts"])
        self.assertIn("45/0", summary_text)
        self.assertEqual(len(highlights), 3)
        self.assertEqual(source, "fallback")
