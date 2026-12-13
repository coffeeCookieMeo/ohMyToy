import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pbz_replay import DamageReplay, Sample, replay_lines, watch


class CaptureTests(unittest.TestCase):
    capture = Path(__file__).parent / "examples" / "pbz-hit.jsonl"
    hit = {"type": "visual-hit", "seq": 110, "damage": 150, "hp": 2889}

    def test_game_capture(self):
        with self.capture.open(encoding="utf-8") as trace, redirect_stdout(io.StringIO()) as output:
            replay_lines(trace, DamageReplay())
        self.assertEqual(json.loads(output.getvalue()), self.hit)

    def test_whitespace_is_allowed_but_trailing_values_are_rejected(self):
        line = self.capture.read_text(encoding="utf-8").splitlines()[0]
        for row in (line, "  " + line + " \r\n", line + "\n"):
            replay = DamageReplay()
            replay_lines(io.StringIO(row), replay)
            self.assertEqual(replay.previous, Sample.parse(json.loads(line)))
        with self.assertRaisesRegex(ValueError, "line 2: Extra data"):
            replay_lines(io.StringIO("\n" + line + "{}\n"), DamageReplay())

    def test_watch_skips_old_files_waits_for_newline_and_resets_on_new_trace(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = self.capture.read_bytes()
            (root / "pbz-health-old.jsonl").write_bytes(data)
            first = root / "pbz-health-first.jsonl"
            second = root / "pbz-health-second.jsonl"
            output = io.StringIO()
            polls = 0

            def write_next(_):
                nonlocal polls
                polls += 1
                if polls == 1:
                    first.write_bytes(data.rstrip()[:-2])
                elif polls == 7:
                    self.assertEqual(output.getvalue(), "")
                    with first.open("ab") as stream:
                        stream.write(data.rstrip()[-2:] + b"\n")
                elif polls == 9:
                    self.assertEqual(json.loads(output.getvalue()), self.hit)
                    second.write_bytes(data)
                elif polls == 12:
                    raise KeyboardInterrupt

            with patch("pbz_replay.time.sleep", side_effect=write_next), redirect_stdout(output), \
                    redirect_stderr(io.StringIO()), self.assertRaises(KeyboardInterrupt):
                watch(root)
            self.assertEqual([json.loads(s) for s in output.getvalue().splitlines()], [self.hit] * 2)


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
