import asyncio
import ctypes as c
import sys
import time
from fractions import Fraction
from pathlib import Path

from aiortc import VideoStreamTrack
from av import VideoFrame


def library():
    base = Path(sys._MEIPASS) if hasattr(sys, "_MEIPASS") else Path(__file__).resolve().parents[2] / "build/native"
    lib = c.CDLL(str(base / "libTownscroll.dylib"))
    i, ptr, d = c.c_int, c.c_void_p, c.c_double
    for name, result, args in [
        ("permissions", i, [i]), ("size", i, [i]), ("start", ptr, [i, i]),
        ("frame", i, [ptr, ptr, i, i, i]), ("stop", None, [ptr]),
        ("key", None, [i, i, i]), ("pointer", None, [i, i, d, d, i, i]),
        ("scroll", None, [i, i])
    ]:
        fun = getattr(lib, "ts_" + name)
        fun.restype, fun.argtypes = result, args
    return lib


class ScreenTrack(VideoStreamTrack):
    def __init__(self, lib, failure):
        super().__init__()
        self.lib, self.failure = lib, failure
        w, h = lib.ts_size(0), lib.ts_size(1)
        scale = min(1, 1920 / max(w, h))
        self.w, self.h = [max(2, int(n * scale) // 2 * 2) for n in (w, h)]
        self.handle = None
        self.origin = self.deadline = 0.0

    async def recv(self):
        if self.readyState != "live":
            raise RuntimeError("屏幕采集已停止")
        if not self.handle:
            self.handle = self.lib.ts_start(self.w, self.h)
            self.origin = time.monotonic()
        await asyncio.sleep(max(0, self.deadline - time.monotonic()))
        frame = VideoFrame(self.w, self.h, "bgra")
        plane = frame.planes[0]
        while self.handle:
            status = self.lib.ts_frame(self.handle, plane.buffer_ptr, self.w, self.h, plane.line_size)
            if status == 1:
                now = time.monotonic()
                frame.pts = round((now - self.origin) * 90000)
                frame.time_base = Fraction(1, 90000)
                self.deadline = now + 1 / 30
                return frame
            if status < 0 or time.monotonic() - self.origin > 10:
                self.failure("无法读取主屏幕。请检查 Townscroll 的屏幕录制权限，重新打开应用后再试。")
                break
            await asyncio.sleep(0.05)
        raise RuntimeError("屏幕采集已结束")

    def stop(self):
        super().stop()
        if self.handle:
            self.lib.ts_stop(self.handle)
            self.handle = None


class Input:
    def __init__(self, lib):
        self.lib = lib
        self.keys = set()
        self.buttons = set()
        self.pos = (0.5, 0.5)

    def release(self):
        for code in self.keys:
            self.lib.ts_key(code, 0, 0)
        for button in self.buttons:
            self.lib.ts_pointer(2, button, *self.pos, 0, 1)
        self.keys.clear()
        self.buttons.clear()

    def apply(self, msg):
        if not isinstance(msg, list) or not msg:
            return
        op, *args = msg
        if op == "release" and not args:
            self.release()
        elif op == "key" and len(args) == 3 and all(type(n) is int for n in args):
            code, down, mods = args
            if 0 <= code <= 126 and down in (0, 1) and 0 <= mods < 16:
                (self.keys.add if down else self.keys.discard)(code)
                self.lib.ts_key(code, down, mods)
        elif op == "pointer" and len(args) == 6:
            action, button, x, y, mods, count = args
            if (all(type(n) is int for n in (action, button, mods, count))
                    and action in range(4) and button in range(3) and mods in range(16)
                    and count in range(4) and all(type(n) in (int, float) and 0 <= n <= 1 for n in (x, y))):
                self.pos = x, y
                if action == 1:
                    self.buttons.add(button)
                elif action == 2:
                    self.buttons.discard(button)
                self.lib.ts_pointer(*args)
        elif op == "scroll" and len(args) == 2 and all(type(n) is int for n in args):
            if abs(args[0]) <= 12 and 0 <= args[1] < 16:
                self.lib.ts_scroll(*args)
