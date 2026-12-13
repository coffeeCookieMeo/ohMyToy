"""Optional connection diagnostics. No game session or event subscription."""
import os
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk

ROUTES = {"mock": "本机模拟端", "v4": "App Socket V4", "v3": "App Socket V3", "ble": "蓝牙直连"}
BG, FG, GREEN = "#11151e", "#e5ecf6", "#64e0bf"


def qr_image(root, url, scale):
    import qrcode

    qr = qrcode.QRCode(border=4)
    qr.add_data(url)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    size = len(matrix)
    image = tk.PhotoImage(master=root, width=size, height=size)
    image.put(" ".join("{" + " ".join("black" if p else "white" for p in row) + "}" for row in matrix))
    return image.zoom(max(2, int(242 * scale / size)))


class Pairing:
    def __init__(self, root, link, scale, *, standalone=False):
        self.link, self.scale = link, scale
        self.window = win = root if standalone else tk.Toplevel(root)
        win.title("郊狼连接")
        win.resizable(False, False)
        win.configure(bg=BG, padx=20, pady=16)
        if not standalone:
            win.transient(root)
        self.options = []
        self.current_qr = ""
        self.addresses = []
        self.label("郊狼连接", 16).pack(anchor="w")
        self.label("独立连接诊断，不接收游戏事件。").pack(anchor="w", pady=(5, 12))
        self.route = self.combo(list(ROUTES.values()))
        self.route.current(list(ROUTES).index(link.mode) if link.mode in ROUTES else 0)
        self.route.bind("<<ComboboxSelected>>", self.changed)
        self.address = self.combo([r["label"] for r in self.addresses])
        self.actions = tk.Frame(win, bg=BG)
        self.actions.pack(fill="x", pady=8)
        self.start = self.button(self.actions, "开始连接", self.connect)
        self.button(self.actions, "断开", self.disconnect)
        self.state = self.label("", 11, GREEN)
        self.state.pack(pady=5)
        self.code = self.label("")
        self.code.pack()
        self.info = self.label("")
        self.info.pack(pady=6)
        self.picker = tk.Frame(win, bg=BG)
        self.choices = ttk.Combobox(self.picker, state="readonly", width=30)
        self.choices.pack(side="left", fill="x", expand=True)
        self.button(self.picker, "选择设备", self.select)
        self.changed()
        self.refresh()

    def label(self, text, size=10, color=FG):
        return tk.Label(self.window, text=text, bg=BG, fg=color, font=("Microsoft YaHei UI", size),
                        wraplength=int(395*self.scale), justify="left")

    def combo(self, values):
        widget = ttk.Combobox(self.window, state="readonly", values=values, width=47,
                              font=("Microsoft YaHei UI", 10))
        widget.pack(fill="x", pady=3)
        if values:
            widget.current(0)
        return widget

    def button(self, frame, text, command):
        btn = tk.Button(frame, text=text, command=command, bd=0, padx=12, pady=6,
                        font=("Microsoft YaHei UI", 10), bg="#29374a", fg=FG, cursor="hand2")
        btn.pack(side="left", fill="x", expand=True, padx=3)
        return btn

    def mode(self):
        return list(ROUTES)[self.route.current()]

    def changed(self, *_):
        if self.mode() in ("v3", "v4"):
            self.addresses = self.link.interfaces()
            self.address.configure(values=[row["label"] for row in self.addresses])
            if self.addresses:
                self.address.current(0)
            else:
                self.address.set("")
            self.address.pack(before=self.actions, fill="x", pady=3)
        else:
            self.address.pack_forget()
        self.start.configure(text="扫描蓝牙" if self.mode() == "ble" else "开始连接")

    def connect(self):
        mode = self.mode()
        ip = ""
        if mode in ("v3", "v4"):
            if not 0 <= self.address.current() < len(self.addresses):
                messagebox.showinfo("网络", "未找到局域网网卡。请连接与手机相同的网络后重新打开此窗口。", parent=self.window)
                return
            ip = self.addresses[self.address.current()]["address"]
        try:
            self.link.start(mode, ip)
        except (OSError, ValueError) as exc:
            messagebox.showerror("连接失败", str(exc), parent=self.window)

    def disconnect(self):
        self.link.stop()

    def select(self):
        self.link.select(self.choices.current(), self.options)

    def refresh(self):
        link = self.link
        self.state.configure(text=ROUTES.get(link.mode, "离线") + "  ·  " + link.state())
        url, hint = "", "选择连接方式，点击上方按钮启动。"
        if link.mode in ("v3", "v4"):
            url = link.pairing_url()
            if url is not None:
                hint = "仅在可信局域网使用。请用 DG-LAB App 的 Socket 功能扫描，勿分享二维码。"
            else:
                hint = "V3 仅确认 App 配对。" if link.mode == "v3" else "只列出郊狼设备。选中后会执行原项目的归零确认。"
        elif link.mode == "ble":
            hint = "选择设备后建立蓝牙连接并归零。重新扫描前会断开当前连接。"
        elif link.mode == "mock":
            hint = "此处仅验证本机协议握手。游戏回放在独立的事件预览窗口运行。"
        if self.current_qr != url:
            self.current_qr = url
            self.image = qr_image(self.window, url, self.scale) if url else None
            self.code.configure(image=self.image or "")
        self.info.configure(text=hint)
        options = link.devices()
        if self.options != options:
            self.options = options
            if options:
                self.choices.configure(values=[row[0] for row in options])
                self.choices.current(0)
                self.picker.pack(fill="x", pady=5)
            else:
                self.picker.pack_forget()
        self.window.after(250, self.refresh)


def main():
    from ohmytoy.devices.coyote import CoyoteConnection
    from ohmytoy.journal import Journal

    root = tk.Tk()
    journal = Journal(Path(os.environ["LOCALAPPDATA"]) / "ohMyToy" / "pairing")
    link = CoyoteConnection(journal)

    def poll():
        link.poll()
        root.after(100, poll)

    try:
        Pairing(root, link, max(1, root.winfo_fpixels("1i") / 96), standalone=True)
        poll()
        root.mainloop()
    finally:
        link.stop()
        journal.close()


if __name__ == "__main__":
    main()
