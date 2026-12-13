"""Coyote pairing over DG-LAB V3, V4 or BLE, and a loopback-only preview."""
import asyncio
from concurrent.futures import CancelledError
from ipaddress import IPv4Address, IPv4Network
import queue
import time

from ohmytoy.ports import PreviewNotice

from manaka_devices.coyote_ble import CoyoteBleBridge
from manaka_devices.device_types import COYOTE_TYPES
from manaka_devices.dglab_bridge import DGLabBridge
from manaka_devices.dglab_v4 import DGLabV4Bridge
from manaka_devices.mock_v4 import MockV4App, PREVIEW_METHOD
from manaka_devices.network import ipv4_interfaces


def interfaces():
    private = [IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    return [row for row in ipv4_interfaces()
            if any(IPv4Address(row["address"]) in subnet for subnet in private)]


class Simulation(DGLabV4Bridge):
    """Use the fork's real handshake and RPC correlation with its local mock only."""
    def __init__(self, events):
        super().__init__(events, port=0, host="127.0.0.1")
        self.peer = MockV4App(coyote_type="COYOTE_030")
        self.peer.devices = self.peer.devices[:1]
        self.receipts = 0

    async def attach(self):
        await self.peer.connect(f"ws://127.0.0.1:{self.port}/?tid={self.controller_id}")
        for _ in range(150):
            if self._devices.get(self.peer.client_id, {}).get("coyote"):
                self.select_device(self.peer.client_id, "coyote")
                return
            await asyncio.sleep(.02)
        raise TimeoutError("No mock device snapshot")

    async def confirm(self, data):
        if not self.connected or self.selected_client_id != self.peer.client_id:
            raise ConnectionError("No mock connection")
        result = await self._rpc(PREVIEW_METHOD, data, client_id=self.peer.client_id, wait=True)
        if result != {"received": data["seq"]}:
            raise ValueError("Unmatched mock response")
        self.receipts += 1


class CoyoteConnection:
    interfaces = staticmethod(interfaces)

    def __init__(self, journal):
        self.log = journal
        self.events = queue.Queue()
        self.bridge = None
        self.mode = "offline"
        self.error = ""
        self.last_state = ""
        self.feedback = ""
        self.pending = []
        self.started = 0
        self._scan_pending = False

    def start(self, mode, ip=""):
        self.stop()
        self.events = queue.Queue()
        if mode == "mock":
            bridge = Simulation(self.events)
        elif mode == "ble":
            bridge = CoyoteBleBridge(self.events)
        elif ip not in [row["address"] for row in self.interfaces()]:
            raise ValueError("请选择本机局域网地址")
        elif mode == "v4":
            bridge = DGLabV4Bridge(self.events, port=0, host=ip, lan_ip=ip)
        elif mode == "v3":
            bridge = DGLabBridge(self.events, port=0, lan_ip=ip)
            if bridge.lan_ip != ip:
                raise ValueError("网卡已变更，请重新选择")
        else:
            raise ValueError("不支持的连接类型")
        self.mode, self.bridge = mode, bridge
        self._scan_pending = mode == "ble"
        self.started = time.monotonic()
        self.log.write("link.start", mode=mode)
        bridge.start()

    def stop(self):
        b = self.bridge
        if b:
            # A close immediately after start may precede the event loop's initialization.
            deadline = time.monotonic() + .5
            while not b._stop_event and b._thread.is_alive() and time.monotonic() < deadline:
                time.sleep(.005)
            if isinstance(b, Simulation) and b._loop and b._loop.is_running() and b.peer.socket:
                asyncio.run_coroutine_threadsafe(b.peer.close(), b._loop)
            b.stop()
            self.log.write("link.stop", mode=self.mode)
        self.pending.clear()
        self._scan_pending = False
        self.mode, self.bridge = "offline", None
        self.error = self.feedback = self.last_state = ""

    def offer_preview(self, notice: PreviewNotice) -> bool:
        b = self.bridge
        if self.mode != "mock" or not isinstance(b, Simulation) or not b.connected:
            return False
        if self.error or len(self.pending) >= 16 or not b._loop or not b._loop.is_running():
            return False
        data = dict(notice.details, seq=notice.seq, source=notice.source)
        future = asyncio.run_coroutine_threadsafe(b.confirm(data), b._loop)
        self.pending.append((notice.seq, future))
        return True

    def pairing_url(self):
        b = self.bridge
        if self.mode in ("v3", "v4") and not b.connected and not getattr(b, "app_connected", False):
            return b.qr_url
        return None

    def select(self, index, displayed):
        options = self.devices()
        if options != displayed or not 0 <= index < len(options):
            return False
        if not self.bridge.select_device(*options[index][1]):
            return False
        self.error = ""
        return True

    def poll(self):
        b = self.bridge
        if not b:
            return "未连接"
        if self._scan_pending and b.server_ready:
            self._scan_pending = not b.scan()
        for _ in range(128):
            try:
                _, payload = self.events.get_nowait()
            except queue.Empty:
                break
            event = payload.get("event")
            if event == "ready" and self.mode == "mock":
                self.pending.append((None, asyncio.run_coroutine_threadsafe(b.attach(), b._loop)))
            elif event in {"server_error", "error", "output_timeout"}:
                self.error = "连接异常，请断开后重试"
                self.log.write("link.error", mode=self.mode, reason=event)
            elif event == "feedback":
                msg = str(payload.get("message", ""))
                parts = msg.removeprefix("strength-").split("+")
                if msg.startswith("strength-") and len(parts) == 4 and all(
                        p.isascii() and p.isdigit() and len(p) <= 3 for p in parts):
                    self.feedback = f"A {parts[0]}  B {parts[1]}"
            elif event == "disconnected":
                self.feedback = ""
        for item in self.pending[:]:
            seq, future = item
            if future.done():
                self.pending.remove(item)
                try:
                    future.result()
                    if seq is not None:
                        self.log.write("mock.ack", seq=seq)
                except (OSError, ValueError, RuntimeError, CancelledError):
                    self.error = "模拟应答失败，请重新连接"
                    self.log.write("mock.error", seq=seq)
        state = self.state()
        if self.last_state != state:
            self.log.write("link.state", mode=self.mode, state=state)
            self.last_state = state
        return state

    def state(self):
        b = self.bridge
        if self.error:
            return self.error
        if not b:
            return "未连接"
        if not b._thread.is_alive():
            return "服务已停止，请重新连接"
        if self.mode == "mock":
            return f"模拟已连接 · 已应答 {b.receipts} 次" if b.connected else "正在连接模拟端"
        if self.mode == "ble":
            if b.connected:
                return "蓝牙已连接" + (f" · 电量 {b.battery}%" if b.battery is not None else "")
            return {"scanning": "正在扫描蓝牙", "failed": "蓝牙扫描失败，请检查适配器",
                    "complete": "请选择设备" if b.devices else "未发现郊狼"}.get(b.scan_state, "等待蓝牙扫描")
        if b.connected:
            if self.mode == "v3":
                return ("V3 App 已配对  " + self.feedback).rstrip()
            return "V4 郊狼已就绪"
        if self.mode == "v4" and b.app_connected:
            return "V4 设备确认中" if b.selected_slot_id else "V4 App 已配对，请选择设备"
        return "等待 App 扫码" if b.qr_url else "正在启动服务"

    def devices(self):
        b = self.bridge
        if self.mode == "v4":
            return [(f"{i}. {d['type']} · " + ("可选" if d["ready"] else "未就绪"),
                     (d["clientId"], d["slotId"])) for i, d in enumerate(b.devices_snapshot(), 1)
                    if isinstance(d.get("type"), str) and d["type"] in COYOTE_TYPES]
        if self.mode == "ble":
            return [(d["label"], (d["address"],)) for d in b.devices]
        return []
