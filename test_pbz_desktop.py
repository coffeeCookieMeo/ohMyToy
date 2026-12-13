"""Run the Windows preview with a temporary journal and sockets disabled."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(sys.platform == "win32", "Windows desktop")
class DesktopTests(unittest.TestCase):
    def test_demo_and_pause_without_transport(self):
        import tkinter as tk
        from pbz_desktop import Preview

        root = tk.Tk()
        root.withdraw()
        with tempfile.TemporaryDirectory() as folder, \
                patch.dict(os.environ, TEMP=folder, LOCALAPPDATA=folder), \
                patch("pbz_desktop.steam_game", return_value=None), \
                patch("socket.socket", side_effect=AssertionError("unexpected network access")):
            preview = Preview(root)

            def wait_for_text(item, expected):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    root.update()
                    if expected in preview.c.itemcget(item, "text"):
                        return
                    time.sleep(.01)
                self.fail(preview.c.itemcget(item, "text"))

            try:
                wait_for_text(preview.connection, "运行中")
                preview.play_demo()
                wait_for_text(preview.connection, "已接收 1 次")
                self.assertEqual(preview.c.itemcget(preview.drop, "text"), "−150")
                self.assertEqual(preview.c.itemcget(preview.hits, "text"), "1 次")
                preview.toggle_preview()
                wait_for_text(preview.connection, "已暂停")
                wait_for_text(preview.toggle_label, "恢复模拟")
                preview.play_demo()
                preview.toggle_preview()
                wait_for_text(preview.connection, "运行中")
                self.assertEqual(preview.preview.receipts, 1)
                preview.play_demo()
                wait_for_text(preview.connection, "已接收 2 次")
                log = Path(folder) / "ohMyToy/PBZ/events.log"
                self.assertEqual(log.read_text(encoding="utf-8").count("mock.ack"), 2)
            finally:
                preview.close()
