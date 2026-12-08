import unittest

from pbz_replay import DamageReplay, Sample


class DamageReplayTests(unittest.TestCase):
    def setUp(self):
        self.replay = DamageReplay()

    def sample(self, seq, hp, *, life="first", max_hp=100, active=True):
        return self.replay.accept(Sample(life, seq, hp, max_hp, active))

    def test_first_sample_heal_and_unchanged_health_are_not_hits(self):
        self.assertIsNone(self.sample(1, 80))
        self.assertIsNone(self.sample(2, 90))
        self.assertIsNone(self.sample(3, 90))
        self.assertEqual(self.sample(4, 69), {"type": "visual-hit", "seq": 4, "damage": 21, "hp": 69})

    def test_pause_and_resume_reestablish_baseline(self):
        self.sample(1, 90)
        self.assertIsNone(self.sample(2, 50, active=False))
        self.assertIsNone(self.sample(3, 40))
        self.assertEqual(self.sample(4, 39)["damage"], 1)

    def test_gap_and_out_of_order_samples_do_not_create_hits(self):
        self.sample(1, 100)
        self.assertIsNone(self.sample(4, 80))
        self.assertIsNone(self.sample(3, 5))
        self.assertIsNone(self.sample(4, 2))
        self.assertEqual(self.sample(5, 70)["damage"], 10)

    def test_new_life_and_max_health_change_reestablish_baseline(self):
        self.sample(1, 100)
        self.assertIsNone(self.sample(2, 20, life="second"))
        self.assertIsNone(self.sample(3, 10, life="second", max_hp=120))
        self.assertEqual(self.sample(4, 0, life="second", max_hp=120)["damage"], 10)

    def test_malformed_input_is_rejected(self):
        valid = dict(life="first", seq=1, hp=90, max_hp=100, active=True)
        self.assertEqual(Sample.parse(valid).hp, 90)
        for invalid in ([], {}, {**valid, "hp": True}, {**valid, "hp": -1},
                        {**valid, "hp": 101}, {**valid, "active": "false"}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Sample.parse(invalid)
