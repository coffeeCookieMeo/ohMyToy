"""Optional protocol suite. Only loopback peers and test doubles are used."""
import asyncio
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

try:
    from websockets.sync.client import connect
except ImportError as error:
    raise unittest.SkipTest("Optional protocol suite needs requirements-hardware.txt") from error
from ohmytoy.devices.coyote import CoyoteConnection
from ohmytoy.feedback import preview_handlers
from ohmytoy.ports import PreviewNotice
from adapters.pbz import PBZSession
from pbz_link import Link, Journal
from pbz_monitor import Monitor
from manaka_devices.dglab_bridge import DGLabBridge
from manaka_devices.dglab_v4 import DGLabV4Bridge
from manaka_devices.mock_v4 import MockV4App


class ProtocolDependencyTests(unittest.TestCase):
    def test_device_adapter_does_not_load_games_or_rules(self):
        code = "import sys, ohmytoy.devices.coyote; print(*sys.modules, sep=chr(10))"
        loaded = subprocess.check_output([sys.executable, "-B", "-c", code], text=True,
                                         cwd=Path(__file__).resolve().parents[1])
        forbidden = ("pbz_", "adapters", "telemetry", "ohmytoy.feedback", "ohmytoy.events", "tkinter")
        self.assertFalse(any(name.startswith(forbidden) for name in loaded.splitlines()))


def wait_for(check, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return
        time.sleep(.02)
    raise AssertionError("Timed out waiting for " + repr(check))


class LinkTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        journal = Journal(self.root)
        self.addCleanup(journal.close)
        self.link = Link(journal)
        self.addCleanup(self.link.stop)

    def test_disconnected_preview_is_not_replayed_on_reconnect(self):
        connection = CoyoteConnection(self.link.log)
        self.addCleanup(connection.stop)
        session = PBZSession(Monitor(self.root), preview_handlers(connection), self.link.log,
                             mode=lambda: connection.mode)
        demo = Path(__file__).resolve().parents[1] / "examples/pbz-hit.jsonl"
        session.play_demo(demo)
        self.assertEqual(session.count, 1)
        self.assertFalse(connection.pending)
        connection.start("mock")
        wait_for(lambda: connection.poll() and connection.bridge.connected)
        session.play_demo(demo)
        wait_for(lambda: connection.poll() and not connection.pending)
        self.assertEqual(connection.bridge.receipts, 1)
        self.assertFalse(connection.bridge.peer.pulses())
        self.assertFalse(connection.bridge.peer.strengths())

    def test_no_preview_for_any_hardware_transport_or_mislabeled_driver(self):
        connection = CoyoteConnection(self.link.log)
        for mode in ("ble", "v3", "v4", "mock"):
            with self.subTest(mode=mode):
                connection.mode = mode
                connection.bridge = SimpleNamespace(connected=True)
                self.assertFalse(connection.offer_preview(PreviewNotice(1, "game", ())))
                self.assertFalse(connection.pending)

    def test_ble_scan_waits_for_ready_and_does_not_survive_stop(self):
        with patch("ohmytoy.devices.coyote.CoyoteBleBridge") as driver:
            bridge = driver.return_value
            bridge.connected = bridge.server_ready = False
            bridge.scan.return_value = True
            self.link.start("ble")
            self.link.poll()
            bridge.scan.assert_not_called()
            bridge.server_ready = True
            self.link.poll()
            self.link.poll()
            bridge.scan.assert_called_once_with()
            self.link.stop()
            self.assertEqual(self.link.poll(), "未连接")
            bridge.stop.assert_called_once_with()

    def test_loopback_from_trace_to_receipt(self):
        self.link.start("mock")
        b = self.link.bridge
        wait_for(lambda: self.link.poll() and b.connected)
        self.assertEqual(b.listen_host, "127.0.0.1")
        monitor = Monitor(self.root)
        trace = self.root / "pbz-health-play.jsonl"
        trace.write_bytes((Path(__file__).resolve().parents[1] / "examples/pbz-hit.jsonl").read_bytes())
        for sample, event in monitor.poll():
            if event:
                self.link.hit(sample, event, "trace")
        wait_for(lambda: self.link.poll() and not self.link.pending)
        self.assertEqual(b.receipts, 1)
        self.assertFalse(b.peer.errors)
        self.assertFalse(b.peer.pulses())
        packets = [r["data"] for r in b.peer.records if r["m"] == "pbz.simulated_hit"]
        self.assertEqual(packets, [dict(seq=110, damage=150, hp=2889, source="trace")])
        self.link.stop()
        self.assertFalse(b._thread.is_alive())
        log = self.link.log.path.read_text(encoding="utf-8")
        self.assertNotIn(b.controller_id, log)
        self.assertEqual(log.count("mock.ack"), 1)

    def test_v4_hardware_path_does_not_receive_replay(self):
        b = DGLabV4Bridge(self.link.events, port=0, host="127.0.0.1")
        self.link.mode, self.link.bridge = "v4", b
        b.start()
        wait_for(lambda: b.qr_url)
        self.assertIn("tid%3D", b.qr_url)
        peer = MockV4App()
        asyncio.run_coroutine_threadsafe(peer.connect(f"ws://127.0.0.1:{b.port}/?tid={b.controller_id}"), b._loop).result(4)
        wait_for(self.link.devices)
        self.assertEqual(len(self.link.devices()), 1)
        self.assertFalse(b.connected)
        self.assertIsNone(self.link.pairing_url())
        self.assertFalse(self.link.select(0, [("stale", ("old", "device"))]))
        self.assertTrue(self.link.select(0, self.link.devices()))
        wait_for(lambda: b.connected)
        self.link.hit(SimpleNamespace(seq=1, hp=85), {"damage": 15}, "demo")
        self.assertFalse(self.link.pending)
        self.assertFalse(any(p["m"] == "pbz.simulated_hit" for p in peer.records))
        self.assertFalse(peer.pulses())
        asyncio.run_coroutine_threadsafe(peer.close(), b._loop).result(4)
        wait_for(lambda: not b.connected and not b.app_connected)

    def test_v3_binding_readback_disconnect(self):
        b = DGLabBridge(self.link.events, port=0)
        b.lan_ip = "127.0.0.1"
        self.link.mode, self.link.bridge = "v3", b
        b.start()
        wait_for(lambda: b.qr_url)
        with connect(f"ws://127.0.0.1:{b.port}/", proxy=None) as ws:
            uid = json.loads(ws.recv(timeout=2))["clientId"]
            ids = dict(targetId=uid, clientId=b.controller_id)
            ws.send(json.dumps(dict(type="bind", message="DGLAB", **ids)))
            self.assertEqual(json.loads(ws.recv(timeout=2))["message"], "200")
            ws.send(json.dumps(dict(type="msg", message="strength-0+0+10+10", **ids)))
            wait_for(lambda: "A 0" in self.link.poll())
        wait_for(lambda: not b.connected)

    def test_no_public_interface(self):
        with self.assertRaises(ValueError):
            self.link.start("v4", "0.0.0.0")
        self.assertIsNone(self.link.bridge)
