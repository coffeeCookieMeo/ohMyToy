import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from build_mod import ROOT, bundle
from pbz_monitor import Monitor
from telemetry.health import TraceMonitor, trace_pattern


class AdapterTests(unittest.TestCase):
    def test_checked_in_mod_is_current(self):
        path, content = bundle("pbz")
        self.assertEqual(path, ROOT / "mods/PBZHealthTrace/Scripts/main.lua")
        self.assertEqual(path.read_text(encoding="utf-8"), content)

    def test_invalid_ids_cannot_change_glob_or_path(self):
        for name in ["", "../pbz", "PBZ", "*", "a-health-b", "x" * 33, 'x"']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                trace_pattern(name)

    def test_independent_monitors_do_not_mix_games(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            pbz = Monitor(folder)
            other = TraceMonitor(folder, "training")
            (folder / "pbz-health-a.jsonl").write_bytes((ROOT / "examples/pbz-hit.jsonl").read_bytes())
            rows = [dict(life="training-1", seq=i, hp=hp, max_hp=100, active=True)
                    for i, hp in enumerate((88, 82), 1)]
            (folder / "training-health-a.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            self.assertEqual([event["damage"] for _, event in pbz.poll() if event], [150])
            self.assertEqual([event["damage"] for _, event in other.poll() if event], [6])
            self.assertEqual(other.poll(), [])
