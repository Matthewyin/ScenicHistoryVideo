import asyncio
import os
import unittest
import tempfile
from pathlib import Path
from townscroll import pairing
from unittest.mock import Mock, patch

from aiortc import VideoStreamTrack
from av import VideoFrame

from townscroll.desktop import DesktopSession
from townscroll.mac import Input


class Pattern(VideoStreamTrack):
    async def recv(self):
        pts, tb = await self.next_timestamp()
        f = VideoFrame(160, 96, "yuv420p")
        for index, plane in enumerate(f.planes):
            plane.update(bytes([180 if index == 0 else 128]) * plane.buffer_size)
        f.pts, f.time_base = pts, tb
        return f


class DesktopTest(unittest.IsolatedAsyncioTestCase):
    async def test_video_and_input(self):
        await self.check_session(False)

    async def test_automatic_pairing_video_and_input(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pairing, "DIRECTORY", Path(tmp)), patch.dict(os.environ, TOWNSCROLL_SIGNAL_HOST="127.0.0.1"):
            await self.check_session(True)

    async def check_session(self, automatic):
        a, b = asyncio.Queue(), asyncio.Queue()
        lib = Mock()
        lib.ts_permissions.return_value = 3
        def notify(kind, value):
            if kind in ("offer", "invite"):
                b.put_nowait(value)
            elif kind == "approve":
                a.put_nowait(True)
            elif kind == "answer":
                a.put_nowait(value)
        with patch.dict(os.environ, TOWNSCROLL_STUN=""), patch(
            "townscroll.desktop.library", return_value=lib
        ), patch("townscroll.desktop.ScreenTrack", return_value=Pattern()):
            host, viewer = DesktopSession(True, notify), DesktopSession(False, notify)
            tasks = [asyncio.create_task(peer.run(inbox, pairing.Pairing(notify, inbox) if automatic else None))
                     for peer, inbox in ((host, a), (viewer, b))]
            try:
                async with asyncio.timeout(15):
                    while viewer.latest is None or not viewer.active:
                        for task in tasks:
                            if task.done(): task.result()
                        await asyncio.sleep(.015)
                    frame = viewer.latest
                    self.assertEqual((frame.width, frame.height), (160, 96))
                    self.assertAlmostEqual(bytes(frame.planes[0])[100], 180, delta=5)
                    viewer.send(["pointer", 1, 0, .25, .75, 0, 1])
                    viewer.send(["key", 0, 1, 0])
                    while not lib.ts_key.called: await asyncio.sleep(.01)
                    lib.ts_key.assert_called_once_with(0, 1, 0)
                    lib.ts_pointer.assert_called_once_with(1, 0, .25, .75, 0, 1)
                    host.stop.set()
                    await asyncio.gather(*tasks)
                    lib.ts_key.assert_called_with(0, 0, 0)
                    lib.ts_pointer.assert_called_with(2, 0, .25, .75, 0, 1)
            finally:
                for task in tasks: task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)

    def test_reject_invalid_input(self):
        lib = Mock()
        gate = Input(lib)
        for msg in (["key", 500, 1, 0], ["pointer", 1, 0, 1.5, .5, 0, 1], ["scroll", 20, 0]):
            gate.apply(msg)
        self.assertEqual(lib.mock_calls, [])
