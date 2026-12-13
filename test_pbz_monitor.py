from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pbz_monitor import Monitor, mod_status


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "pbz-health-a.jsonl"
        self.rows = (Path(__file__).parent / "examples/pbz-hit.jsonl").read_bytes().splitlines(True)

    def test_new_session_after_start_and_partial_last_row(self):
        self.path.write_bytes(b"".join(self.rows))
        monitor = Monitor(self.root)
        self.assertEqual(monitor.poll(), [])
        path = self.root / "pbz-health-b.jsonl"
        path.write_bytes(b"".join(self.rows)[:-6])
        monitor.next_scan = 0
        self.assertEqual(len(monitor.poll()), 3)
        with path.open("ab") as stream:
            stream.write(self.rows[-1][-6:])
        self.assertEqual(monitor.poll()[0][1]["damage"], 150)
        self.assertEqual(monitor.poll(), [])
        (self.root / "pbz-health-c.jsonl").write_bytes(self.rows[-1])
        monitor.next_scan = 0
        self.assertIsNone(monitor.poll()[0][1])

    def test_running_session_skips_history(self):
        self.path.write_bytes(b"".join(self.rows))
        monitor = Monitor(self.root)
        with self.path.open("ab") as stream:
            stream.write(self.rows[-1])
        self.assertEqual([event for _, event in monitor.poll()], [None])

    def test_scan_ignores_directories_and_restarts_after_truncation(self):
        (self.root / "pbz-health-folder.jsonl").mkdir()
        monitor = Monitor(self.root)
        self.assertEqual(monitor.sizes, {})
        self.path.write_bytes(b"".join(self.rows))
        self.assertEqual(len(monitor.poll()), 4)
        self.path.write_bytes(self.rows[-1])
        monitor.next_scan = 0
        self.assertEqual([event for _, event in monitor.poll()], [None])

    def test_mod_check_requires_enabled_line(self):
        loader = self.root / "ue4ss"
        mods = loader / "Mods"
        scripts = mods / "PBZHealthTrace/Scripts"
        scripts.mkdir(parents=True)
        (scripts / "main.lua").touch()
        (loader / "UE4SS.dll").touch()
        config = mods / "mods.txt"
        config.write_text("; PBZHealthTrace : 1\nPBZHealthTrace : 0\n")
        self.assertEqual(mod_status(self.root), "采样 Mod 未启用")
        config.write_text("PBZHealthTrace : 1\n")
        self.assertEqual(mod_status(self.root), "Mod 已启用")
