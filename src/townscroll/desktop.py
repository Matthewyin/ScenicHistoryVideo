import asyncio
import json
import os
import socket
import sys
from pathlib import Path
import threading
import time
import tkinter as tk
from tkinter import font, ttk

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection
from aiortc.codecs import h264, vpx
from aiortc.mediastreams import MediaStreamError

from townscroll import decode, encode
from townscroll.mac import Input, ScreenTrack, library
from townscroll.pairing import Pairing, forget_devices, saved_devices

LABEL = "townscroll.desktop.v2"


class DesktopSession:
    def __init__(self, host, notify):
        self.host, self.notify = host, notify
        if host:
            # 当前 aiortc 的视频编码器从模块常量读取初始值和带宽反馈上限。
            for codec in (vpx, h264):
                codec.DEFAULT_BITRATE = 4_000_000
                codec.MAX_BITRATE = 10_000_000
        stun = os.getenv("TOWNSCROLL_STUN", "stun:stun.l.google.com:19302")
        servers = [RTCIceServer(stun)] if stun else []
        turn = os.getenv("TOWNSCROLL_TURN_URL")
        if turn:
            servers.append(RTCIceServer(turn, username=os.getenv("TOWNSCROLL_TURN_USER"),
                                        credential=os.getenv("TOWNSCROLL_TURN_PASSWORD")))
        self.pc = RTCPeerConnection(RTCConfiguration(servers))
        self.stop = asyncio.Event()
        self.connected = asyncio.Event()
        self.channel = self.screen = self.input = self.reader = self.latest = None
        self.active = False
        self.error = None

        @self.pc.on("connectionstatechange")
        def changed():
            if self.pc.connectionState in ("closed", "failed"):
                self.stop.set()
                self.connected.set()

        @self.pc.on("datachannel")
        def incoming(dc):
            if host or dc.label != LABEL or self.channel is not None:
                dc.close()
                return
            self.bind(dc)

        @self.pc.on("track")
        def video(track):
            if not host and track.kind == "video" and self.reader is None:
                self.reader = asyncio.create_task(self.receive(track))

    def fail(self, message):
        self.error = message
        self.stop.set()

    async def receive(self, track):
        try:
            while True:
                self.latest = await track.recv()
        except MediaStreamError:
            self.stop.set()
        except Exception as error:
            self.fail(f"画面接收失败：{error}")

    def bind(self, dc):
        self.channel = dc
        dc.on("open", self.connected.set)
        dc.on("close", self.stop.set)
        if dc.readyState == "open":
            self.connected.set()

        @dc.on("message")
        def input_event(raw):
            if self.active and self.input and isinstance(raw, str) and len(raw) <= 256:
                try:
                    self.input.apply(json.loads(raw))
                except (ValueError, RecursionError):
                    pass

    def send(self, data):
        if not self.host and self.active and self.channel.readyState == "open":
            if data[:2] == ["pointer", 0] and self.channel.bufferedAmount > 8192:
                return
            self.channel.send(json.dumps(data))

    async def signal(self, kind):
        desc = await (self.pc.createOffer() if kind == "offer" else self.pc.createAnswer())
        await self.pc.setLocalDescription(desc)
        return "desktop2." + encode(self.pc.localDescription)

    async def accept(self, token, kind):
        if not token.startswith("desktop2."):
            raise ValueError("请两端均使用内嵌远程桌面版本，重新生成配对码")
        await self.pc.setRemoteDescription(decode(token[9:], kind, desktop=True))

    async def run(self, submitted, pairing=None):
        try:
            if self.host:
                lib = library()
                if lib.ts_permissions(0) != 3:
                    raise ValueError("共享前请为 Townscroll 开启屏幕录制和辅助功能权限。")
                self.screen = ScreenTrack(lib, self.fail)
                self.input = Input(lib)
                self.pc.addTransceiver(self.screen, direction="sendonly")
                self.bind(self.pc.createDataChannel(LABEL))
                offer = await self.signal("offer")
                if pairing:
                    answer = await pairing.host(offer)
                else:
                    self.notify("offer", offer)
                    answer = await submitted.get()
                await self.accept(answer, "answer")
            else:
                self.pc.addTransceiver("video", direction="recvonly")
                offer = await pairing.offer() if pairing else await submitted.get()
                await self.accept(offer, "offer")
                answer = await self.signal("answer")
                if pairing:
                    await pairing.answer(answer)
                else:
                    self.notify("answer", answer)
            await asyncio.wait_for(self.connected.wait(), 75 if self.host else 300)
            if not self.stop.is_set():
                self.active = True
                self.notify("active", self)
                await self.stop.wait()
            if self.error:
                raise ValueError(self.error)
        finally:
            self.active = False
            if pairing:
                pairing.close()
            if self.input:
                self.input.release()
            if self.reader:
                self.reader.cancel()
                await asyncio.gather(self.reader, return_exceptions=True)
            if self.screen:
                self.screen.stop()
            await self.pc.close()
class RemoteView:
    def __init__(self, parent, session, loop, disconnect):
        self.session, self.loop = session, loop
        self.frame = self.image = self.bounds = None
        self.drag = None
        self.last_click = (None, 0, 0, 0)
        self.click_count = 1
        bar = ttk.Frame(parent)
        bar.pack(fill="x", pady=(0, 12))
        ttk.Label(bar, text="远程桌面 · 已连接", font="TkHeadingFont").pack(side="left")
        ttk.Button(bar, text="断开连接", command=disconnect).pack(side="right")
        self.canvas = tk.Canvas(parent, background="#141619", highlightthickness=0, takefocus=True)
        self.canvas.pack(fill="both", expand=True)
        self.picture = self.canvas.create_image(0, 0, anchor="nw")
        self.wait = self.canvas.create_text(20, 20, text="等待对方桌面画面…", fill="white", anchor="nw")
        self.canvas.bind("<Motion>", self.motion)
        for n, button in [(1, 0), (2, 1), (3, 2)]:
            self.canvas.bind(f"<ButtonPress-{n}>", lambda e, b=button: self.click(e, b, True))
            self.canvas.bind(f"<ButtonRelease-{n}>", lambda e, b=button: self.click(e, b, False))
        self.canvas.bind("<MouseWheel>", self.scroll)
        self.canvas.bind("<KeyPress>", lambda e: self.key(e, 1))
        self.canvas.bind("<KeyRelease>", lambda e: self.key(e, 0))
        self.canvas.bind("<FocusOut>", lambda e: self.release())
        self.canvas.focus_set()

    def send(self, *items):
        self.loop.call_soon_threadsafe(self.session.send, list(items))

    def release(self):
        self.drag = None
        self.send("release")

    def draw(self):
        frame = self.session.latest
        if frame is None:
            return
        cw, ch = self.canvas.winfo_width(), self.canvas.winfo_height()
        scale = min(cw / frame.width, ch / frame.height)
        w, h = max(1, int(frame.width * scale)), max(1, int(frame.height * scale))
        x, y = (cw - w) // 2, (ch - h) // 2
        bounds = (x, y, w, h)
        if frame is self.frame and bounds == self.bounds:
            return
        rgb = frame.reformat(width=w, height=h, format="rgb24", interpolation="LANCZOS")
        plane = rgb.planes[0]
        data = memoryview(plane)
        pixels = b"".join(data[i * plane.line_size:i * plane.line_size + w * 3] for i in range(h))
        self.image = tk.PhotoImage(master=self.canvas, data=f"P6\n{w} {h}\n255\n".encode() + pixels, format="ppm")
        self.canvas.coords(self.picture, x, y)
        self.canvas.itemconfigure(self.picture, image=self.image)
        self.canvas.itemconfigure(self.wait, state="hidden")
        self.frame, self.bounds = frame, bounds

    @staticmethod
    def mods(e):
        return ((1 if e.state & 1 else 0) | (2 if e.state & 4 else 0) |
                (4 if e.state & 16 else 0) | (8 if e.state & 8 else 0))

    def position(self, e):
        if not self.bounds:
            return None
        left, top, w, h = self.bounds
        x, y = (e.x - left) / max(1, w - 1), (e.y - top) / max(1, h - 1)
        if self.drag is None and not (0 <= x <= 1 and 0 <= y <= 1):
            return None
        return min(1, max(0, x)), min(1, max(0, y))

    def click(self, e, button, down):
        pos = self.position(e)
        if pos is None:
            return
        if down:
            self.canvas.focus_set()
            prev, when, x, y = self.last_click
            now = time.monotonic()
            again = prev == button and now - when < 0.45 and abs(x - e.x) + abs(y - e.y) < 8
            self.click_count = min(3, self.click_count + 1) if again else 1
            self.last_click = button, now, e.x, e.y
            self.drag = button
        else:
            self.drag = None
        self.send("pointer", 1 if down else 2, button, *pos, self.mods(e), self.click_count)
        return "break"

    def motion(self, e):
        pos = self.position(e)
        if pos is not None:
            self.send("pointer", 3 if self.drag is not None else 0, self.drag or 0, *pos, self.mods(e), 0)

    def scroll(self, e):
        if self.position(e) is not None and e.delta:
            self.send("scroll", max(-12, min(12, int(e.delta))), self.mods(e))
        return "break"

    def key(self, e, down):
        if self.bounds:
            code = (e.keycode & 0xffffffff) >> 24
            if code <= 126:
                self.send("key", code, down, self.mods(e))
        return "break"


class Window:
    def __init__(self, root):
        import queue
        self.root = root
        root.title("Townscroll")
        root.geometry("804x480")
        root.minsize(720, 450)
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()
        self.events = queue.SimpleQueue()
        self.future = None
        self.generation = 0
        self.view = None
        self.jobs = set()
        base = Path(sys._MEIPASS) if hasattr(sys, "_MEIPASS") else Path(__file__).resolve().parents[2] / "desktop/assets"
        self.mark = tk.PhotoImage(file=base / "mark.png").subsample(2)
        self.diagrams = {name: tk.PhotoImage(file=base / (name + ".png")) for name in ("share", "connect")}
        self.family = font.nametofont("TkDefaultFont").actual("family")
        self.rail = tk.Frame(root, width=196, bg="#172d49")
        self.rail.pack(side="left", fill="y")
        self.rail.pack_propagate(False)
        brand = tk.Frame(self.rail, bg="#172d49")
        brand.pack(fill="x", padx=15, pady=(24, 30))
        tk.Label(brand, image=self.mark, bg="#172d49").pack(side="left")
        tk.Label(brand, text="Townscroll", fg="white", bg="#172d49",
                 font=(self.family, -19, "bold")).pack(side="left", padx=4)
        self.nav = {}
        for name, callback in (("连接设备", self.home), ("共享桌面", self.share), ("配对管理", self.options)):
            item = tk.Label(self.rail, text=name, anchor="w", padx=14, pady=8, cursor="hand2",
                            font=(self.family, 14), takefocus=True)
            item.pack(fill="x", padx=12, pady=2)
            item.bind("<Button-1>", lambda _, fn=callback: fn())
            item.bind("<Return>", lambda _, fn=callback: fn())
            item.bind("<space>", lambda _, fn=callback: fn())
            self.nav[name] = item
        local = socket.gethostname().removesuffix(".local")
        tk.Label(self.rail, text=local, anchor="w", wraplength=160, justify="left", bg="#172d49",
                 fg="white", font=(self.family, 13, "bold")).pack(side="bottom", fill="x", padx=24, pady=(0, 24))
        tk.Label(self.rail, text="本机", anchor="w", bg="#172d49", fg="#b6c9e0",
                 font=(self.family, 13)).pack(side="bottom", fill="x", padx=24)
        self.panel = ttk.Frame(root, padding=24)
        self.panel.pack(side="left", fill="both", expand=True)
        self.actions = None
        self.home()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(50, self.poll)

    def section(self, selected):
        if not self.rail.winfo_manager():
            self.rail.pack(side="left", fill="y", before=self.panel)
        for name, item in self.nav.items():
            active = name == selected
            item.configure(bg="#305276" if active else "#172d49", fg="white" if active else "#c0cfe0",
                           font=(self.family, 14, "bold" if active else "normal"))

    def clear(self, title, hint):
        self.actions = None
        for child in self.panel.winfo_children():
            child.destroy()
        ttk.Label(self.panel, text=title, font=(self.family, 25, "bold")).pack(anchor="w")
        label = ttk.Label(self.panel, text=hint, wraplength=430, justify="left")
        label.pack(fill="x", pady=(6, 18))
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(240, e.width)))

    def button(self, text, command, *, primary=False):
        if self.actions is None:
            self.actions = ttk.Frame(self.panel)
            self.actions.pack(side="bottom", anchor="e", pady=(12, 0))
        ttk.Button(self.actions, text=text, command=command,
                   default="active" if primary else "normal").pack(side="right", padx=(8, 0))

    def home(self):
        self.section("连接设备")
        self.clear("连接设备", "选择已配对的 Mac，或使用邀请码连接新设备。")
        records = saved_devices()
        if records:
            ttk.Style(self.root).configure("Devices.Treeview", rowheight=32)
            table = ttk.Treeview(self.panel, style="Devices.Treeview", columns=("name", "address", "expires"), show="headings",
                                 selectmode="browse", height=5)
            for col, title, width in (("name", "设备名称", 150), ("address", "连接地址", 130), ("expires", "配对到期", 85)):
                table.heading(col, text=title, anchor="w")
                table.column(col, width=width, minwidth=50, anchor="w")
            for i, (_, name, addr, _, end) in enumerate(records):
                table.insert("", "end", iid=str(i), values=(name, addr, time.strftime("%m 月 %d 日", time.localtime(end))))
            table.selection_set("0")
            def connect():
                if table.selection():
                    self.start(False, saved=records[int(table.selection()[0])])
            table.bind("<Double-1>", lambda _: connect())
            table.bind("<Return>", lambda _: connect())
            self.button("连接设备", connect, primary=True)
            self.button("使用邀请码", lambda: self.start(False))
            table.pack(fill="both", expand=True)
        else:
            self.button("使用邀请码连接", lambda: self.start(False), primary=True)
            self.illustration("connect", "尚未配对设备", "首次连接时，请向共享方获取邀请码。")

    def illustration(self, diagram, title, hint):
        box = ttk.Frame(self.panel)
        box.pack(fill="both", expand=True)
        center = ttk.Frame(box)
        center.place(relx=.5, rely=.5, anchor="center")
        ttk.Label(center, image=self.diagrams[diagram]).pack()
        ttk.Label(center, text=title, font=(self.family, 16, "bold")).pack(pady=(10, 3))
        ttk.Label(center, text=hint, wraplength=330, justify="center").pack()

    def share(self):
        self.section("共享桌面")
        self.clear("共享桌面", "允许另一台 Mac 查看你的主屏幕并使用键鼠。")
        self.button("开始共享", lambda: self.start(True), primary=True)
        self.illustration("share", "等待你发起共享", "生成邀请后，你可以查看并批准连接请求。")

    def options(self):
        from tkinter import messagebox
        self.section("配对管理")
        self.clear("配对管理", "管理已保存的配对，或手动交换连接信息。")
        def forget():
            if messagebox.askyesno("清除配对", "清除本机全部配对？下次连接需要新的邀请码。", parent=self.root):
                forget_devices()
                self.home()
        for name, label, fn in (("手动共享", "生成邀请", lambda: self.start(True, manual=True)),
                                ("手动控制", "输入邀请", lambda: self.start(False, manual=True)),
                                ("本机配对记录", "清除记录…", forget)):
            ttk.Separator(self.panel).pack(fill="x")
            row = ttk.Frame(self.panel)
            row.pack(fill="x", pady=12)
            ttk.Label(row, text=name).pack(side="left")
            ttk.Button(row, text=label, command=fn).pack(side="right")

    def start(self, host, manual=False, saved=None):
        self.rail.pack_forget()
        if host:
            lib = library()
            perms = lib.ts_permissions(1)
            if perms != 3:
                import subprocess
                screen = not perms & 1
                name = "屏幕录制" if screen else "辅助功能"
                pane = "Privacy_ScreenCapture" if screen else "Privacy_Accessibility"
                self.clear("需要" + name + "权限", "在系统隐私设置中为 Townscroll 开启此权限。系统如提示重新打开应用，请按提示操作。")
                self.button("打开" + name + "设置", lambda: subprocess.Popen([
                    "/usr/bin/open", "x-apple.systempreferences:com.apple.preference.security?" + pane]))
                self.button("重新检查", lambda: self.start(True, manual=manual))
                self.button("返回", self.home)
                return
        self.host = host
        self.generation += 1
        generation = self.generation
        inbox = self.inbox = asyncio.Queue()
        def notify(event, data):
            self.events.put((generation, event, data))

        async def run():
            try:
                pairing = None if manual else Pairing(notify, inbox, saved)
                await DesktopSession(host, notify).run(inbox, pairing)
            except TimeoutError:
                notify("error", "连接超时。请重新配对，并检查两端网络能否进行 UDP 直连。")
            except Exception as error:
                notify("error", str(error))
            else:
                notify("ended", "")
        async def owned():
            task = asyncio.current_task()
            self.jobs.add(task)
            try:
                await run()
            finally:
                self.jobs.discard(task)
        self.future = asyncio.run_coroutine_threadsafe(owned(), self.loop)
        if host:
            self.clear("共享我的桌面", "正在生成邀请。请仅将邀请发给你信任的人。")
            self.button("取消", self.cancel)
        else:
            if saved:
                self.clear("正在连接", f"正在联系 {saved[1]}。请确认对方已点「共享我的桌面」。")
                self.button("取消", self.cancel)
            else:
                self.input_screen("粘贴邀请", "请从共享方获取本次桌面邀请码。", "生成应答" if manual else "请求连接")

    def input_screen(self, title, hint, action):
        self.clear(title, hint)
        field = tk.Text(self.panel, height=4, wrap="char", font=("TkFixedFont", 12))
        field.pack(fill="x")
        field.focus_set()
        def submit():
            token = "".join(field.get("1.0", "end").split())
            if not token:
                return
            self.loop.call_soon_threadsafe(self.inbox.put_nowait, token)
            self.clear("正在配对", "请保持两端窗口打开。")
            self.button("取消", self.cancel)
        self.button(action, submit, primary=True)
        self.button("取消", self.cancel)

    def decide(self, allowed):
        self.loop.call_soon_threadsafe(self.inbox.put_nowait, allowed)
        self.clear("正在连接" if allowed else "已拒绝", "正在处理本次请求。")
        self.button("取消", self.cancel)

    def poll(self):
        while not self.events.empty():
            generation, event, value = self.events.get()
            if generation != self.generation:
                continue
            if event == "approve":
                self.clear("允许本次控制？", value)
                self.button("允许本次连接", lambda: self.decide(True), primary=True)
                self.button("拒绝", lambda: self.decide(False))
            elif event == "pending":
                self.clear("正在连接", value)
                self.button("取消", self.cancel)
            elif event in ("offer", "answer", "invite"):
                offer = event == "offer"
                self.clear("等待连接" if event == "invite" else ("发送邀请" if offer else "发送应答"),
                           "已配对设备可直接连接；首次连接请私发下方邀请码（10 分钟有效）。" if event == "invite" else
                           "复制配对码，通过可信的私聊渠道发给对方。")
                field = tk.Text(self.panel, height=4, wrap="char", font=("TkFixedFont", 12))
                field.insert("1.0", value)
                field.configure(state="disabled")
                field.pack(fill="x")
                def copy(code=value):
                    self.root.clipboard_clear()
                    self.root.clipboard_append(code)
                self.button("复制配对码", copy, primary=True)
                if offer:
                    self.button("输入对方的应答", lambda: self.input_screen(
                        "确认共享", "粘贴对方的应答。确认后，对方即可查看主屏幕并操作键鼠。", "允许本次连接"))
                self.button("取消", self.cancel)
            elif event == "active":
                if self.host:
                    self.clear("正在共享主屏幕", "对方现在可以看到你的主屏幕，并使用键盘和鼠标操作。")
                    self.button("停止共享", self.cancel)
                else:
                    for child in self.panel.winfo_children():
                        child.destroy()
                    self.root.geometry("960x640")
                    self.view = RemoteView(self.panel, value, self.loop, self.cancel)
            else:
                self.view = None
                self.clear("连接已结束", value or "本次桌面连接已关闭。")
                self.generation += 1
                self.button("返回", self.home)
        if self.view:
            self.view.draw()
        self.root.after(30, self.poll)

    def cancel(self):
        self.view = None
        self.generation += 1
        if self.future:
            self.future.cancel()
        self.home()

    def quit(self):
        self.cancel()
        async def close_all():
            tasks = tuple(self.jobs)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        closing = asyncio.run_coroutine_threadsafe(close_all(), self.loop)
        def finish():
            if not closing.done():
                self.root.after(25, finish)
                return
            self.loop.call_soon_threadsafe(self.loop.stop)
            self.root.destroy()
        finish()


def main():
    root = tk.Tk()
    Window(root)
    root.mainloop()
