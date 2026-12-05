import asyncio
import ipaddress
import json
import os
import re
import subprocess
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
from townscroll.bonjour import Browser
from townscroll.pairing import (PORT, RESUME, Host, Viewer, forget_devices, instance, paused, remove_device,
                                saved_devices, set_paused, trusted_controllers)

LABEL = "townscroll.desktop.v2"


async def connection_path(pc):
    # aiortc 没有公开选中的 ICE 地址对，这里读取底层 aioice 连接的提名结果。
    pairs = list(pc.sctp.transport.transport._connection._nominated.values())
    if not pairs:
        return "直连"
    local, remote = pairs[0].local_candidate, pairs[0].remote_candidate
    if "relay" in (local.type, remote.type):
        return "中继"
    if not re.fullmatch(r"[0-9.]+", remote.host):
        return "直连"
    route = await asyncio.create_subprocess_exec("/sbin/route", "-n", "get", remote.host,
                                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    output, _ = await route.communicate()
    interface = re.search(r"interface: (\S+)", output.decode())
    physical = interface is not None and interface.group(1).startswith(("en", "bridge"))
    return "局域网直连" if physical and ipaddress.ip_address(remote.host).is_private else "直连"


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
        self.active = self.started = self.leaving = self.peer_left = False
        self.error = None
        self.route = "直连"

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
        def message(raw):
            if not isinstance(raw, str) or len(raw) > 256:
                return
            try:
                data = json.loads(raw)
            except (ValueError, RecursionError):
                return
            if isinstance(data, dict) and data.get("bye") is True:
                self.peer_left = True
                self.stop.set()
            elif self.active and self.input:
                self.input.apply(data)

    def leave(self):
        # 主动结束时先通知对端，对端据此区分主动停止和意外断线。
        if self.channel and self.channel.readyState == "open":
            self.channel.send(json.dumps({"bye": True}))
            self.leaving = True
        self.stop.set()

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
                self.route = await connection_path(self.pc)
                self.active = self.started = True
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
            if self.leaving:
                await asyncio.sleep(0.3)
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
        ttk.Label(bar, text=f"远程桌面 · {session.route}", font="TkHeadingFont").pack(side="left")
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
        self.view = self.session = self.link = self.request = None
        self.host = self.browser = None
        self.listen_error = None
        self.starting = False
        self.invite = None
        self.nearby = []
        self.page = None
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
        self.background(self.boot())
        self.home()
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        self.root.after(50, self.poll)

    def post(self, event, value=None):
        self.events.put((None, event, value))

    def background(self, coro):
        async def owned():
            task = asyncio.current_task()
            self.jobs.add(task)
            try:
                await coro
            finally:
                self.jobs.discard(task)
        return asyncio.run_coroutine_threadsafe(owned(), self.loop)

    async def boot(self):
        self.browser = Browser(lambda: self.post("browse", self.browser.services()))
        if library().ts_permissions(0) == 3:
            await self.listen()

    async def listen(self):
        if self.host or self.starting:
            return
        self.starting = True
        host = Host(self.post)
        try:
            await host.start()
        except OSError as error:
            self.post("listen_error", f"无法在端口 {PORT} 接收连接：{error.strerror or error}")
            return
        finally:
            self.starting = False
        self.host = host
        self.post("listening")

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

    def table(self, columns, rows):
        ttk.Style(self.root).configure("Devices.Treeview", rowheight=32)
        view = ttk.Treeview(self.panel, style="Devices.Treeview", columns=[c[0] for c in columns],
                            show="headings", selectmode="browse", height=5)
        for key, title, width in columns:
            view.heading(key, text=title, anchor="w")
            view.column(key, width=width, minwidth=50, anchor="w")
        for key, values in rows:
            view.insert("", "end", iid=key, values=values)
        if rows:
            view.selection_set(rows[0][0])
        view.pack(fill="both", expand=True)
        return view

    def code_label(self, code):
        ttk.Label(self.panel, text=code, font=(self.family, 34, "bold")).pack(anchor="w", pady=(0, 12))

    @staticmethod
    def until(end):
        return time.strftime("%m 月 %d 日", time.localtime(end))

    def illustration(self, diagram, title, hint):
        box = ttk.Frame(self.panel)
        box.pack(fill="both", expand=True)
        center = ttk.Frame(box)
        center.place(relx=.5, rely=.5, anchor="center")
        ttk.Label(center, image=self.diagrams[diagram]).pack()
        ttk.Label(center, text=title, font=(self.family, 16, "bold")).pack(pady=(10, 3))
        ttk.Label(center, text=hint, wraplength=330, justify="center").pack()

    def home(self):
        self.page = self.home
        self.section("连接设备")
        self.clear("连接设备", "选择已配对的 Mac 发起连接，每次都需要对方允许。")
        records = {record[0]: record for record in saved_devices()}
        if not records:
            self.button("添加设备", self.add_device, primary=True)
            self.illustration("connect", "尚未配对设备", "在另一台 Mac 的「共享桌面」点「添加新设备」，再在这里添加它。")
            return
        reachable = {service["instance"] for service in self.nearby}
        view = self.table((("name", "设备名称", 160), ("state", "状态", 110), ("expires", "配对到期", 90)),
                          [(pin, (name, "局域网可达" if instance(pin) in reachable else "尚未发现", self.until(end)))
                           for pin, name, _, _, end in records.values()])

        def selected():
            return records[view.selection()[0]] if view.selection() else None

        def forget():
            from tkinter import messagebox
            record = selected()
            if record and messagebox.askyesno("移除设备", f"从本机移除 {record[1]}？以后连接需要重新配对。", parent=self.root):
                remove_device(record[0])
                self.home()

        view.bind("<Double-1>", lambda _: selected() and self.connect(saved=selected()))
        view.bind("<Return>", lambda _: selected() and self.connect(saved=selected()))
        self.button("连接设备", lambda: selected() and self.connect(saved=selected()), primary=True)
        self.button("添加设备", self.add_device)
        self.button("移除", forget)

    def add_device(self):
        self.page = self.add_device
        self.section("连接设备")
        self.clear("添加设备", "在另一台 Mac 的「共享桌面」点「添加新设备」，它会出现在下面。")
        waiting = [s for s in self.nearby if s["fields"].get("pair") == "1"]
        if waiting:
            view = self.table((("name", "设备名称", 200), ("address", "地址", 140)),
                              [(str(i), (s["fields"].get("name", "Mac"), s["address"])) for i, s in enumerate(waiting)])

            def pick():
                if view.selection():
                    self.connect(target=waiting[int(view.selection()[0])])

            view.bind("<Double-1>", lambda _: pick())
            self.button("添加并连接", pick, primary=True)
        else:
            self.illustration("connect", "附近没有等待配对的 Mac", "两台 Mac 不在同一网络时，可以使用对方发来的邀请码。")
        self.button("使用邀请码", self.invite_entry)
        self.button("返回", self.home)

    def invite_entry(self):
        self.page = None
        self.clear("使用邀请码", "粘贴共享方通过私聊发来的邀请码。")
        field = tk.Text(self.panel, height=3, wrap="char", font=("TkFixedFont", 12))
        field.pack(fill="x")
        field.focus_set()

        def submit():
            parts = "".join(field.get("1.0", "end").split()).split("/")
            if len(parts) != 3 or parts[0] != "TS4" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", parts[2]):
                self.clear("邀请码无效", "请向共享方重新获取邀请码，邀请码以 TS4 开头。")
                self.button("返回", self.add_device)
                return
            self.connect(target={"address": parts[1], "port": PORT, "pin": parts[2]})

        self.button("连接", submit, primary=True)
        self.button("返回", self.add_device)

    def share(self):
        self.page = self.share
        self.section("共享桌面")
        if self.host is None:
            perms = library().ts_permissions(1)
            if perms != 3:
                screen = not perms & 1
                name = "屏幕录制" if screen else "辅助功能"
                pane = "Privacy_ScreenCapture" if screen else "Privacy_Accessibility"
                self.clear("需要" + name + "权限", "在系统隐私设置中为 Townscroll 开启此权限。系统如提示重新打开应用，请按提示操作。")
                self.button("重新检查", self.share, primary=True)
                self.button("打开" + name + "设置", lambda: subprocess.Popen([
                    "/usr/bin/open", "x-apple.systempreferences:com.apple.preference.security?" + pane]))
                return
            if self.listen_error:
                self.clear("无法共享桌面", self.listen_error)
                self.button("重试", self.retry_listen, primary=True)
                return
            self.clear("共享桌面", "正在启动接收连接…")
            self.background(self.listen())
            return
        if paused():
            self.clear("远程接入已暂停", "已配对设备暂时无法连接本机。")
            self.button("恢复接入", self.resume_access, primary=True)
            return
        if self.invite and self.host.pairing_open():
            self.clear("添加新设备", "在另一台 Mac 上打开 Townscroll，进入「连接设备 → 添加设备」并选择本机。"
                       "不在同一网络时，把下面的邀请码私发给对方。配对窗口 10 分钟后自动关闭。")
            field = tk.Text(self.panel, height=3, wrap="char", font=("TkFixedFont", 12))
            field.insert("1.0", self.invite)
            field.configure(state="disabled")
            field.pack(fill="x")

            def copy():
                self.root.clipboard_clear()
                self.root.clipboard_append(self.invite)

            self.button("复制邀请码", copy, primary=True)
            self.button("关闭配对", lambda: self.loop.call_soon_threadsafe(self.host.close_window))
            return
        self.clear("共享桌面", "Townscroll 打开时，已配对设备可以请求控制本机，每次都需要你允许。")
        controllers = {row[0]: row for row in trusted_controllers()}
        if controllers:
            view = self.table((("name", "已授权设备", 220), ("expires", "配对到期", 100)),
                              [(key, (name, self.until(end))) for key, name, end in controllers.values()])

            def revoke():
                from tkinter import messagebox
                if not view.selection():
                    return
                key, name, _ = controllers[view.selection()[0]]
                if messagebox.askyesno("移除设备", f"移除 {name} 的授权？它将无法再连接本机。", parent=self.root):
                    remove_device(key)
                    if self.link and self.link.device_id == key:
                        self.end_session()
                    self.share()

            self.button("添加新设备", self.open_window, primary=True)
            self.button("移除授权", revoke)
        else:
            self.button("添加新设备", self.open_window, primary=True)
            self.illustration("share", "还没有授权设备", "添加新设备后，对方即可从设备列表请求连接。")

    def retry_listen(self):
        self.listen_error = None
        self.share()

    def open_window(self):
        async def opening():
            self.invite = self.host.open_window()
            self.post("window")
        self.background(opening())

    def resume_access(self):
        set_paused(False)
        self.share()

    def approval(self, request):
        self.page = None
        self.request = request
        self.section("共享桌面")
        link = request.link
        if request.code:
            self.clear(f"允许 {link.name} 配对并控制本机？",
                       f"来自 {link.ip}。请确认对方屏幕显示的配对码与下方一致。")
            self.code_label(request.code)
        else:
            self.clear(f"允许 {link.name} 控制本机？", f"来自 {link.ip}。对方将能查看主屏幕并使用键盘和鼠标。")
        self.button("允许", lambda: self.decide(True), primary=True)
        self.button("拒绝", lambda: self.decide(False))

    def decide(self, allowed):
        request, self.request = self.request, None
        if request:
            self.loop.call_soon_threadsafe(lambda: request.decision.done() or request.decision.set_result(allowed))
        if not allowed:
            self.share()

    def options(self):
        from tkinter import messagebox
        self.page = self.options
        self.section("配对管理")
        self.clear("配对管理", "清除本机保存的全部配对，或手动交换连接信息。")

        def forget():
            if messagebox.askyesno("清除配对", "清除本机全部配对？下次连接需要重新配对。", parent=self.root):
                forget_devices()
                self.home()

        for name, label, fn in (("手动共享", "生成邀请", lambda: self.manual(True)),
                                ("手动控制", "输入邀请", lambda: self.manual(False)),
                                ("本机配对记录", "清除记录…", forget)):
            ttk.Separator(self.panel).pack(fill="x")
            row = ttk.Frame(self.panel)
            row.pack(fill="x", pady=12)
            ttk.Label(row, text=name).pack(side="left")
            ttk.Button(row, text=label, command=fn).pack(side="right")

    def begin(self):
        self.page = None
        self.generation += 1
        generation = self.generation
        self.rail.pack_forget()

        def notify(event, data):
            self.events.put((generation, event, data))

        return notify

    def host_session(self, link):
        notify = self.begin()
        self.link = link
        session = self.session = DesktopSession(True, notify)

        async def run():
            try:
                await session.run(None, link)
            except TimeoutError:
                notify("error", "连接超时，未能建立画面传输。")
            except Exception as error:
                notify("error", str(error))
            else:
                notify("ended", "对方已断开连接。" if session.peer_left else
                       f"连接意外中断。{RESUME} 秒内对方可以自动恢复。")
            finally:
                dropped = session.started and not session.leaving and not session.peer_left and session.error is None
                self.host.finish(link, dropped)

        self.future = self.background(run())
        self.clear("正在连接", f"正在与 {link.name} 建立连接。")
        self.button("停止共享", self.end_session)

    def connect(self, saved=None, target=None):
        notify = self.begin()
        name = saved[1] if saved else target.get("fields", {}).get("name", "对方")

        async def run():
            record, pin, deadline = saved, saved[0] if saved else None, None
            while True:
                session = self.session = DesktopSession(False, notify)
                viewer = Viewer(notify, saved=record, target=None if record else target, browser=self.browser)
                failure = None
                try:
                    await session.run(None, viewer)
                except Exception as error:
                    failure = error
                if session.started:
                    pin = viewer.pin
                    deadline = time.monotonic() + RESUME
                dropped = not session.leaving and not session.peer_left and (session.started or failure is not None)
                record = next((r for r in saved_devices() if r[0] == pin), None)
                if dropped and record and deadline and time.monotonic() < deadline:
                    notify("reconnecting", record[1])
                    await asyncio.sleep(1)
                    continue
                if isinstance(failure, TimeoutError):
                    notify("error", "连接超时。请确认两台 Mac 能互相访问，且对方已打开 Townscroll。")
                elif failure:
                    notify("error", str(failure))
                else:
                    notify("ended", "对方已停止共享。" if session.peer_left else "")
                return

        self.future = self.background(run())
        self.clear("正在连接", f"正在查找 {name}。")
        self.button("取消", self.end_session)

    def manual(self, host):
        if host and library().ts_permissions(1) != 3:
            self.share()
            return
        notify = self.begin()
        inbox = self.inbox = asyncio.Queue()
        session = self.session = DesktopSession(host, notify)

        async def run():
            try:
                await session.run(inbox, None)
            except TimeoutError:
                notify("error", "连接超时，请检查两端网络能否直连。")
            except Exception as error:
                notify("error", str(error))
            else:
                notify("ended", "")

        self.future = self.background(run())
        if host:
            self.clear("手动共享", "正在生成邀请。")
            self.button("取消", self.end_session)
        else:
            self.input_screen("粘贴邀请", "请从共享方获取本次连接邀请。", "生成应答")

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
            self.clear("正在连接", "请保持两端窗口打开。")
            self.button("取消", self.end_session)

        self.button(action, submit, primary=True)
        self.button("取消", self.end_session)

    def end_session(self):
        session, future = self.session, self.future
        if session and session.host and self.link:
            set_paused(True)

        def stop():
            if session and session.active:
                session.leave()
            elif future:
                future.cancel()

        self.loop.call_soon_threadsafe(stop)
        self.view = self.session = self.link = None
        self.generation += 1
        (self.share if session and session.host else self.home)()

    def handle_global(self, event, value):
        if event == "browse":
            def summary(services):
                return sorted((s["instance"], s["address"], s["fields"].get("pair")) for s in services)
            changed = summary(value) != summary(self.nearby)
            self.nearby = value
            if changed and self.page in (self.home, self.add_device):
                self.page()
        elif event == "listening":
            self.listen_error = None
            if self.page == self.share:
                self.share()
        elif event == "listen_error":
            self.listen_error = value
            if self.page == self.share:
                self.share()
        elif event == "window":
            if not self.host.pairing_open():
                self.invite = None
            if self.page == self.share:
                self.share()
        elif event == "request":
            if self.session or self.request:
                self.loop.call_soon_threadsafe(lambda: value.decision.done() or value.decision.set_result(False))
            else:
                self.approval(value)
        elif event == "request_closed":
            if self.request and self.request.link is value:
                self.request = None
                self.share()
        elif event == "approved":
            self.host_session(value)

    def poll(self):
        while not self.events.empty():
            generation, event, value = self.events.get()
            if generation is None:
                self.handle_global(event, value)
                continue
            if generation != self.generation:
                continue
            if event == "pending":
                self.clear("等待对方允许", value)
                self.button("取消", self.end_session)
            elif event == "code":
                self.clear("核对配对码", "确认对方屏幕显示相同的配对码，并请对方点「允许」。")
                self.code_label(value)
                self.button("取消", self.end_session)
            elif event == "reconnecting":
                self.view = None
                self.clear("正在重新连接", f"与 {value} 的连接中断，正在自动恢复。")
                self.button("取消", self.end_session)
            elif event in ("offer", "answer"):
                offer = event == "offer"
                self.clear("发送邀请" if offer else "发送应答", "复制下面的连接信息，通过可信的私聊渠道发给对方。")
                field = tk.Text(self.panel, height=4, wrap="char", font=("TkFixedFont", 12))
                field.insert("1.0", value)
                field.configure(state="disabled")
                field.pack(fill="x")

                def copy(code=value):
                    self.root.clipboard_clear()
                    self.root.clipboard_append(code)

                self.button("复制", copy, primary=True)
                if offer:
                    self.button("输入对方的应答", lambda: self.input_screen(
                        "输入应答", "粘贴对方的应答。确认后，对方即可查看主屏幕并操作键鼠。", "允许连接"))
                self.button("取消", self.end_session)
            elif event == "active":
                if value.host:
                    name = self.link.name if self.link else "对方"
                    self.clear("正在被控制", f"{name} 正在查看并操作本机（{value.route}）。"
                               "停止后，已配对设备需要你恢复接入才能再次连接。")
                    self.button("停止共享", self.end_session, primary=True)
                else:
                    for child in self.panel.winfo_children():
                        child.destroy()
                    self.root.geometry("960x640")
                    self.view = RemoteView(self.panel, value, self.loop, self.end_session)
            else:
                host = self.session is not None and self.session.host
                self.view = self.session = self.link = None
                self.generation += 1
                self.section("共享桌面" if host else "连接设备")
                self.clear("连接已结束", value or "本次连接已关闭。")
                self.button("返回", self.share if host else self.home, primary=True)
        if self.view:
            self.view.draw()
        self.root.after(30, self.poll)

    def quit(self):
        async def close_all():
            tasks = tuple(task for task in self.jobs if task is not asyncio.current_task())
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.browser:
                self.browser.close()
            if self.host:
                await self.host.close()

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
