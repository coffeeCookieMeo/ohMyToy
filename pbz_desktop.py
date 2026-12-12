"""One-file Windows desktop preview. Only the Steam button launches the game."""
import ctypes
import json
import os
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from pbz_monitor import Monitor, mod_status, steam_game
from pbz_replay import DamageReplay, Sample
from pbz_link import Link, Journal
from pbz_pairing import Pairing

BASE = Path(__file__).resolve().parent
BG, PANEL, EDGE = "#11151e", "#1b2230", "#2c3546"
WHITE, MUTED, RED, GREEN = "#f3f5fc", "#a5b1c7", "#ff766e", "#64e0bf"
WIDTH, HEIGHT = 512, 570


class Preview:
    def __init__(self, root):
        self.root = root
        root.title("影之刃零  ·  郊狼连接")
        if (BASE / "PBZ.ico").is_file():
            root.iconbitmap(default=str(BASE / "PBZ.ico"))
        root.resizable(False, False)
        root.configure(bg=BG)
        self.scale = max(1, root.winfo_fpixels("1i") / 96)
        self.c = tk.Canvas(root, width=self.px(WIDTH), height=self.px(HEIGHT),
                           bg=BG, highlightthickness=0)
        self.c.pack()
        self.monitor = Monitor(Path(os.environ["TEMP"]))
        self.journal = Journal(Path(os.environ["LOCALAPPDATA"]) / "ohMyToy" / "PBZ")
        self.link = Link(self.journal)
        self.pairing = None
        self.link.start("mock")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.source = None
        self.demo = False
        self.last_frame = None
        self.reset()
        self.draw()
        self.refresh_mod()
        self.tick()

    def px(self, n):
        return round(n * self.scale)

    def box(self, x, y, w, h, radius, color, tag=""):
        r = min(w / 2, h / 2, radius)
        points = [x+r,y, x+w-r,y, x+w,y, x+w,y+r, x+w,y+h-r, x+w,y+h,
                  x+w-r,y+h, x+r,y+h, x,y+h, x,y+h-r, x,y+r, x,y]
        return self.c.create_polygon(*map(self.px, points), smooth=True, splinesteps=24,
                                     fill=color, tags=tag)

    def text(self, x, y, value, size=14, color=WHITE, bold=False, anchor="w", tag=""):
        font = ("Microsoft YaHei UI", -self.px(size), "bold" if bold else "normal")
        return self.c.create_text(self.px(x), self.px(y), text=value, font=font,
                                  anchor=anchor, fill=color, tags=tag)

    def button(self, x, width, caption, tag, action, primary=False, y=363):
        fill, hover = (GREEN, "#94f1d6") if primary else ("#283345", "#36465c")
        rect = self.box(x, y, width, 46, 10, fill, tag)
        self.text(x + width/2, y+23, caption, 15, BG if primary else WHITE, True, "center", tag)

        def over(color, cursor):
            self.c.itemconfigure(rect, fill=color)
            self.c.configure(cursor=cursor)
        self.c.tag_bind(tag, "<Enter>", lambda _: over(hover, "hand2"))
        self.c.tag_bind(tag, "<Leave>", lambda _: over(fill, ""))
        self.c.tag_bind(tag, "<ButtonRelease-1>", lambda _: action())

    def draw(self):
        self.box(24, 23, 42, 42, 12, GREEN)
        points = [30,45, 37,45, 41,35, 47,54, 52,43, 60,43]
        self.c.create_line(*map(self.px, points), fill=BG, width=self.px(3), joinstyle="round")
        self.text(79, 33, "影之刃零", 19, WHITE, True)
        self.text(80, 56, "后台日志   /   受击模拟", 12, MUTED)
        self.badge = self.text(488, 44, "", 13, GREEN, True, "e")
        self.box(24, 86, 464, 201, 18, PANEL)
        self.text(45, 114, "角色生命值", 14, MUTED)
        self.status = self.text(465, 114, "", 14, GREEN, True, "e")
        self.health = self.text(44, 158, "—", 34, WHITE, True)
        self.box(46, 194, 420, 9, 5, EDGE)
        self.bar = None
        self.text(46, 244, "最近掉血", 14, MUTED)
        self.drop = self.text(120, 243, "—", 23, RED, True)
        self.text(285, 244, "本次触发", 14, MUTED)
        self.hits = self.text(465, 243, "0 次", 19, WHITE, True, "e")
        self.hint = self.text(256, 325, "", 14, WHITE, False, "center")
        self.button(24, 224, "启动游戏", "game", self.launch, True)
        self.button(264, 224, "回放示例", "demo", self.play_demo)
        self.text(26, 441, "DG-LAB", 14, MUTED, True)
        self.connection = self.text(486, 441, "", 14, GREEN, True, "e")
        self.button(24, 224, "连接郊狼", "link", self.open_link, y=470)
        self.button(264, 224, "查看日志", "logs", self.open_log, y=470)
        self.text(256, 542, "F9  录制开关   ·   仅模拟端接收事件，实机只验证连接", 12, MUTED, False, "center")

    def open_link(self):
        if self.pairing and self.pairing.window.winfo_exists():
            self.pairing.window.lift()
        else:
            self.pairing = Pairing(self.root, self.link, self.scale)

    def open_log(self):
        try:
            os.startfile(str(self.journal.path))
        except OSError:
            os.startfile(str(self.journal.path.parent))

    def close(self):
        self.link.stop()
        self.journal.close()
        self.root.destroy()

    def refresh_mod(self):
        state = mod_status(steam_game())
        self.c.itemconfigure(self.badge, text="●  " + state, fill=GREEN if state == "Mod 已启用" else RED)
        self.root.after(10000, self.refresh_mod)

    def reset(self):
        self.sample = None
        self.count = self.damage = 0
        self.flash_until = 0

    def update(self, sample, event):
        self.sample = sample
        if event:
            self.link.hit(sample, event, "demo" if self.demo else "game")
            self.count += 1
            self.damage = event["damage"]
            self.flash_until = time.monotonic() + 0.65

    def render(self, status, hint, error=False):
        s = self.sample
        flash = time.monotonic() < self.flash_until
        frame = (status, hint, error, s.hp if s else None, s.max_hp if s else None,
                 self.damage, self.count, flash)
        if self.last_frame == frame:
            return
        self.last_frame = frame
        self.c.itemconfigure(self.status, text=status, fill=RED if error else GREEN)
        self.c.itemconfigure(self.hint, text=hint)
        self.c.itemconfigure(self.health, text=f"{s.hp}  /  {s.max_hp}" if s else "—",
                             fill=RED if flash else WHITE)
        self.c.itemconfigure(self.drop, text=f"−{self.damage}" if self.damage else "—")
        self.c.itemconfigure(self.hits, text=f"{self.count} 次")
        if self.bar:
            self.c.delete(self.bar)
            self.bar = None
        if s and s.hp:
            self.bar = self.box(46, 194, max(1, 420*s.hp/s.max_hp), 9, 5, RED)

    def play_demo(self):
        if self.active():
            return
        self.demo = True
        self.reset()
        replay = DamageReplay()
        with (BASE / "examples/pbz-hit.jsonl").open(encoding="utf-8") as trace:
            for line in trace:
                sample = Sample.parse(json.loads(line))
                self.update(sample, replay.accept(sample))

    def active(self):
        last = self.monitor.last_update
        return last is not None and time.monotonic() - last < 2

    def tick(self):
        self.c.itemconfigure(self.connection, text=self.link.poll())
        try:
            updates = self.monitor.poll()
            if updates and (self.demo or self.source != self.monitor.path):
                self.reset()
                self.source = self.monitor.path
                self.journal.write("trace.start")
                self.demo = False
            for sample, event in updates:
                self.update(sample, event)
            if self.demo:
                self.render("实战回放", "示例已回放。进入游戏按 F9 即可切换到实时预览。")
            elif self.active():
                self.render("实时采样" if self.sample.active else "游戏暂停",
                            "正在读取游戏数据，按 F9 停止录制。")
            elif self.sample:
                self.render("暂无更新", "已保留上次结果。新录制开始后会自动重置。")
            else:
                self.render("等待录制", "进入游戏后按 F9 开始，或先回放一次真实受击。")
        except (ValueError, OSError):
            self.render("读取失败", "请检查临时目录或在游戏中重新开始录制。", True)
        self.root.after(100, self.tick)

    def launch(self):
        try:
            os.startfile("steam://rungameid/4115450")
        except OSError:
            messagebox.showerror("无法启动游戏", "请检查 Steam 是否已安装，或从游戏库启动《影之刃零》。")


if __name__ == "__main__":
    ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    Preview(window)
    window.mainloop()
