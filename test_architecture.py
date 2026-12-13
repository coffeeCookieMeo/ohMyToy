"""Check runtime dependencies in clean interpreters, independent of test order."""
from pathlib import Path
import subprocess
import sys
import unittest


class DependencyTests(unittest.TestCase):
    def check_import(self, module, forbidden, *, isolated=False):
        command = [sys.executable, "-B"]
        if isolated:
            command.append("-S")  # No third-party packages or site startup hooks.
        command.extend(["-c", f"import sys, {module}; print(*sys.modules, sep=chr(10))"])
        loaded = subprocess.check_output(command, cwd=Path(__file__).parent, text=True).splitlines()
        for name in loaded:
            self.assertFalse(name.startswith(forbidden), f"{module} loaded {name}")

    def test_telemetry_is_standalone(self):
        self.check_import("telemetry.health", ("ohmytoy", "pbz_", "manaka_devices", "tkinter"),
                          isolated=True)

    def test_framework_does_not_load_a_concrete_device_or_game(self):
        forbidden = ("ohmytoy.devices", "pbz_", "adapters", "manaka_devices", "tkinter", "telemetry")
        self.check_import("ohmytoy.events", forbidden + ("ohmytoy.feedback", "ohmytoy.ports"), isolated=True)
        self.check_import("ohmytoy.feedback", forbidden, isolated=True)

    def test_game_adapter_does_not_load_drivers(self):
        self.check_import("adapters.pbz", ("ohmytoy.devices", "manaka_devices", "tkinter"), isolated=True)

    def test_simulator_uses_only_the_preview_contract(self):
        self.check_import("ohmytoy.simulation",
                          ("pbz_", "adapters", "telemetry", "ohmytoy.feedback", "ohmytoy.events",
                           "tkinter", "ohmytoy.devices.", "manaka_devices", "socket"), isolated=True)

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop")
    def test_default_desktop_does_not_load_pairing_or_any_hardware_packages(self):
        self.check_import("pbz_desktop", ("manaka_devices", "ohmytoy.devices", "pbz_link",
                                         "pbz_pairing", "websockets", "bleak", "qrcode", "winrt"),
                          isolated=True)

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop")
    def test_pairing_view_does_not_load_drivers(self):
        self.check_import("pbz_pairing", ("manaka_devices", "ohmytoy.devices", "pbz_link",
                                         "adapters", "ohmytoy.events", "telemetry"), isolated=True)
