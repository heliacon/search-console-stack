"""The statistics module against cases with known answers."""
import datetime as dt
import pathlib
import random
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from toolkit import stats as S  # noqa: E402


def days(start, n):
    s = dt.date.fromisoformat(start)
    return [(s + dt.timedelta(days=i)).isoformat() for i in range(n)]


class Stats(unittest.TestCase):
    def test_no_difference_is_not_significant(self):
        rng = random.Random(1); a = [rng.gauss(100, 10) for _ in range(28)]; b = [rng.gauss(100, 10) for _ in range(28)]
        self.assertGreater(S.permutation_test(a, b)["p"], 0.05)

    def test_a_clear_drop_is_significant_and_the_interval_holds_it(self):
        rng = random.Random(2); a = [rng.gauss(70, 5) for _ in range(28)]; b = [rng.gauss(100, 5) for _ in range(28)]
        self.assertLess(S.permutation_test(a, b)["p"], 0.001)
        lo, hi = S.bootstrap_diff(a, b)["diff_ci"]
        self.assertTrue(lo < -30 + 6 and hi > -30 - 6 and hi < 0)

    def test_weekday_matching_removes_a_weekday_mix_artefact(self):
        # weekends 50, weekdays 150. Period a has one extra weekend day's worth of mix (starts on a Saturday) -> a raw
        # test sees a difference; within weekdays every value is identical, so the matched test sees none.
        da, db = days("2026-11-07", 9), days("2026-10-26", 9)    # a: Sat.., b: Mon..
        f = lambda d: 50.0 if dt.date.fromisoformat(d).weekday() >= 5 else 150.0
        a, b = [f(d) for d in da], [f(d) for d in db]
        self.assertNotEqual(S._mean(a), S._mean(b))
        self.assertEqual(S.permutation_test(a, b, da, db)["p"], 1.0)

    def test_ctr_interval_by_day(self):
        # 28 days at 10% CTR vs 28 at 5%, 1000 impressions a day, small noise: the interval excludes 0
        rng = random.Random(3)
        ia = [1000] * 28; ca = [100 + rng.randint(-5, 5) for _ in ia]; ib = [1000] * 28; cb = [50 + rng.randint(-5, 5) for _ in ib]
        r = S.bootstrap_ratio(ca, ia, cb, ib)
        self.assertTrue(r["ci"][0] > 0.04 and r["ci"][1] < 0.06 and r["p"] < 0.01)

    def test_two_proportion_matches_a_hand_calculation(self):
        r = S.two_proportion(60, 1000, 40, 1000)        # p=0.05, se=sqrt(.05*.95*.002)=0.009747; z=2.052
        self.assertAlmostEqual(r["z"], 2.0518, places=3); self.assertAlmostEqual(r["p"], 0.0402, places=3)

    def test_change_point_finds_the_step_day(self):
        d = days("2026-10-01", 60); v = [15.0 if i < 40 else 9.0 for i in range(60)]
        cp = S.change_point(v, d)
        self.assertEqual(cp["day"], d[40]); self.assertLess(cp["p"], 0.01)

    def test_one_spike_does_not_move_the_change_point(self):
        # BUG-1210: 300 on day 0 among 15s, step 15 -> 9 on day 21. A mean-based split chose day 7 ("57.9 -> 11.4").
        d = days("2026-10-20", 42); v = [300.0] + [15.0] * 20 + [9.0] * 21
        cp = S.change_point(v, d)
        self.assertEqual(cp["day"], "2026-11-10"); self.assertLess(cp["p"], 0.01)
        self.assertEqual((cp["before"], cp["after"]), (15.0, 9.0))     # medians: the spike does not set the level

    def test_no_step_no_change_point(self):
        rng = random.Random(4); d = days("2026-10-01", 60); v = [rng.gauss(100, 10) for _ in range(60)]
        self.assertGreater(S.change_point(v, d)["p"], 0.05)

    def test_one_spike_does_not_hide_a_drop_in_the_rank_test(self):
        # 8 baseline weeks at 10/day with one 310 spike; 7 recent days at 4: every recent day is the lowest of its weekday
        bd = days("2026-09-15", 56); b = [10.0] * 56; b[35] = 310.0
        rd = days("2026-11-10", 7); r = [4.0] * 7
        self.assertGreater(S.permutation_test(r, b, rd, bd, n=2000)["p"], 0.05)   # the mean test is fooled by the spike
        self.assertLess(S.stratified_rank_test(r, b, rd, bd, n=4000)["p"], 0.01)  # the rank test is not

    def test_holm_matches_a_known_example(self):
        self.assertEqual([round(x, 4) for x in S.holm([0.01, 0.04, 0.03])], [0.03, 0.06, 0.06])

    def test_same_input_same_answer(self):
        a, b = [1.0, 2, 3, 4, 5, 6, 7], [2.0, 3, 4, 5, 6, 7, 8]
        self.assertEqual(S.permutation_test(a, b)["p"], S.permutation_test(a, b)["p"])


if __name__ == "__main__":
    unittest.main()


class WeekdayMix(unittest.TestCase):
    """BUG-1214: 10 days from a Monday against the 10 days before (from a Friday) hold different weekday mixes.
    Weekdays 100 clicks, weekends 40. The raw means differ by +15.8% with no change at all."""
    def setUp(self):
        self.now, self.prev = days("2026-11-09", 10), days("2026-10-30", 10)
        self.val = lambda d, f=1.0: (100 if __import__("datetime").date.fromisoformat(d).weekday() < 5 else 40) * f

    def test_no_change_reads_as_no_change(self):
        a = [self.val(d) for d in self.now]; b = [self.val(d) for d in self.prev]
        ci = S.bootstrap_diff(a, b, self.now, self.prev, n=2000); t = S.permutation_test(a, b, self.now, self.prev, n=2000)
        self.assertAlmostEqual(ci["pct"], 0.0, places=6); self.assertAlmostEqual(t["diff"], 0.0, places=6)
        self.assertGreater(t["p"], 0.5)

    def test_a_real_20_percent_drop_is_found(self):
        a = [self.val(d, 0.8) for d in self.now]; b = [self.val(d) for d in self.prev]
        ci = S.bootstrap_diff(a, b, self.now, self.prev, n=2000); t = S.permutation_test(a, b, self.now, self.prev, n=4000)
        self.assertAlmostEqual(ci["pct"], -20.0, places=6); self.assertLess(t["p"], 0.05)


class RatioWithEmptyDays(unittest.TestCase):
    def test_a_resample_with_no_impressions_is_left_out_not_scored_zero(self):
        # BUG-1219: days with 0 impressions; a resample of only such days used to count as CTR 0
        d = days("2026-11-02", 7); ca, ia = [0, 0, 0, 0, 0, 0, 10], [0, 0, 0, 0, 0, 0, 100]
        cb, ib = [10] * 7, [100] * 7
        r = S.bootstrap_ratio(ca, ia, cb, ib, n=500)
        self.assertGreater(r["dropped"], 0); self.assertAlmostEqual(r["ci"][0], 0.0, places=9)   # every kept resample: CTR 0.1 vs 0.1
        with self.assertRaises(ValueError): S.bootstrap_ratio([0] * 7, [0] * 7, cb, ib, n=50)
