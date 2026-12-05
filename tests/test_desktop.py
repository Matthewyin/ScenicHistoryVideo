import asyncio
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from aiortc import VideoStreamTrack
from av import VideoFrame

from townscroll import pairing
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
    async def asyncSetUp(self):
        self.lib = Mock()
        self.lib.ts_permissions.return_value = 3
        for item in (patch.dict(os.environ, TOWNSCROLL_STUN=""),
                     patch("townscroll.desktop.library", return_value=self.lib),
                     patch("townscroll.desktop.ScreenTrack", side_effect=lambda *_: Pattern())):
            item.start()
            self.addCleanup(item.stop)

    async def wait_until(self, condition, tasks):
        async with asyncio.timeout(15):
            while not condition():
                for task in tasks:
                    if task.done():
                        task.result()
                await asyncio.sleep(.015)

    async def check_video_and_input(self, host, viewer, tasks):
        await self.wait_until(lambda: viewer.latest is not None and viewer.active and host.active, tasks)
        frame = viewer.latest
        self.assertEqual((frame.width, frame.height), (160, 96))
        self.assertAlmostEqual(bytes(frame.planes[0])[100], 180, delta=5)
        self.assertIn(viewer.route, ("局域网直连", "直连"))
        viewer.send(["pointer", 1, 0, .25, .75, 0, 1])
        viewer.send(["key", 0, 1, 0])
        await self.wait_until(lambda: self.lib.ts_key.called, tasks)
        self.lib.ts_key.assert_called_once_with(0, 1, 0)
        self.lib.ts_pointer.assert_called_once_with(1, 0, .25, .75, 0, 1)

    async def test_manual_exchange(self):
        a, b = asyncio.Queue(), asyncio.Queue()

        def notify(kind, value):
            if kind == "offer":
                b.put_nowait(value)
            elif kind == "answer":
                a.put_nowait(value)

        host, viewer = DesktopSession(True, notify), DesktopSession(False, notify)
        tasks = [asyncio.create_task(host.run(a)), asyncio.create_task(viewer.run(b))]
        try:
            await self.check_video_and_input(host, viewer, tasks)
            host.stop.set()
            await asyncio.gather(*tasks)
            self.lib.ts_key.assert_called_with(0, 0, 0)
            self.lib.ts_pointer.assert_called_with(2, 0, .25, .75, 0, 1)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def test_paired_session_and_controller_leaving(self):
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as sock, \
                patch.object(pairing, "DIRECTORY", Path(tmp)), patch.dict(os.environ, TOWNSCROLL_SIGNAL_HOST="127.0.0.1"):
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            sock.close()
            with patch.object(pairing, "PORT", port):
                approved = asyncio.Queue()

                def host_event(event, value):
                    if event == "request":
                        value.decision.set_result(True)
                    elif event == "approved":
                        approved.put_nowait(value)

                listener = pairing.Host(host_event)
                await listener.start()
                listener.open_window()
                target = {"address": "127.0.0.1", "port": port, "instance": pairing.instance(listener.pin)}
                host, viewer = DesktopSession(True, lambda *_: None), DesktopSession(False, lambda *_: None)
                tasks = [asyncio.create_task(viewer.run(None, pairing.Viewer(lambda *_: None, target=target)))]
                try:
                    link = await asyncio.wait_for(approved.get(), 10)
                    tasks.append(asyncio.create_task(host.run(None, link)))
                    await self.check_video_and_input(host, viewer, tasks)
                    viewer.leave()
                    await asyncio.wait_for(asyncio.gather(*tasks), 10)
                    self.assertTrue(host.peer_left)
                    self.assertFalse(viewer.peer_left)
                    self.assertEqual(len(pairing.saved_devices()), 1)
                    self.assertEqual(len(pairing.trusted_controllers()), 1)
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    await listener.close()

    def test_reject_invalid_input(self):
        lib = Mock()
        gate = Input(lib)
        for msg in (["key", 500, 1, 0], ["pointer", 1, 0, 1.5, .5, 0, 1], ["scroll", 20, 0], {"bye": False}):
            gate.apply(msg)
        self.assertEqual(lib.mock_calls, [])
