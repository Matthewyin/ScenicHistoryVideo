import asyncio
import contextlib
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from townscroll import pairing


class PairingTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        root = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(patch.object(pairing, "DIRECTORY", Path(root)))
        self.stack.enter_context(patch.dict(os.environ, TOWNSCROLL_SIGNAL_HOST="127.0.0.1"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.stack.enter_context(patch.object(pairing, "PORT", sock.getsockname()[1]))
        self.events = asyncio.Queue()
        self.seen = []

        def notify(event, value):
            self.seen.append(event)
            self.events.put_nowait((event, value))

        self.host = pairing.Host(notify)
        await self.host.start()
        self.addAsyncCleanup(self.host.close)

    async def next_event(self, *names):
        while True:
            event, value = await asyncio.wait_for(self.events.get(), 5)
            if event in names:
                return event, value

    def target(self):
        return {"address": "127.0.0.1", "port": pairing.PORT, "instance": pairing.instance(self.host.pin)}

    async def run_viewer(self, viewer, allow=True, prompt=True):
        codes = []
        viewer.notify = lambda event, value: event == "code" and codes.append(value)
        offer = asyncio.create_task(viewer.offer())
        request = None
        if prompt:
            event, request = await self.next_event("request")
            self.assertFalse(offer.done())
            request.decision.set_result(allow)
        if not allow:
            with self.assertRaises(ValueError):
                await offer
            return None, codes, request
        _, link = await self.next_event("approved")
        hosted = asyncio.create_task(link.host("desktop2.offer"))
        self.assertEqual(await offer, "desktop2.offer")
        await viewer.answer("desktop2.answer")
        self.assertEqual(await hosted, "desktop2.answer")
        link.close()
        return link, codes, request

    async def pair(self):
        self.host.open_window()
        link, codes, request = await self.run_viewer(pairing.Viewer(None, target=self.target()))
        self.assertEqual(codes, [request.code])
        self.assertRegex(request.code, r"^[0-9]{3} [0-9]{3}$")
        self.assertFalse(self.host.pairing_open())
        self.host.finish(link, False)
        return link

    async def test_new_device_needs_open_window_and_matching_code(self):
        with self.assertRaisesRegex(ValueError, "未开启配对"):
            await pairing.Viewer(lambda *_: None, target=self.target()).offer()
        self.host.open_window()
        _, codes, _ = await self.run_viewer(pairing.Viewer(None, target=self.target()), allow=False)
        self.assertEqual(len(codes), 1)
        self.assertEqual(pairing.saved_devices(), [])
        self.assertTrue(self.host.pairing_open())
        await self.pair()
        record, = pairing.saved_devices()
        self.assertEqual(record[0], self.host.pin)
        controller, = pairing.trusted_controllers()
        self.assertEqual(controller[0], pairing.digest(record[3].encode()))

    async def test_saved_device_reconnect_requires_approval_and_keeps_expiry(self):
        await self.pair()
        record, = pairing.saved_devices()
        self.host.busy = False
        await self.run_viewer(pairing.Viewer(None, saved=record), allow=False)
        link, codes, request = await self.run_viewer(pairing.Viewer(None, saved=record))
        self.assertIsNone(request.code)
        self.assertEqual(codes, [])
        self.assertEqual(pairing.saved_devices()[0][4], record[4])

    async def test_busy_paused_revoked_and_expired(self):
        await self.pair()
        record, = pairing.saved_devices()
        first = asyncio.create_task(pairing.Viewer(lambda *_: None, saved=record).offer())
        await self.next_event("request")
        with self.assertRaisesRegex(ValueError, "其他设备"):
            await pairing.Viewer(lambda *_: None, saved=record).offer()
        first.cancel()
        await asyncio.gather(first, return_exceptions=True)
        await self.next_event("request_closed")
        self.assertFalse(self.host.busy)
        pairing.set_paused(True)
        with self.assertRaisesRegex(ValueError, "暂停"):
            await pairing.Viewer(lambda *_: None, saved=record).offer()
        pairing.set_paused(False)
        pairing.remove_device(pairing.trusted_controllers()[0][0])
        with self.assertRaisesRegex(ValueError, "失效"):
            await pairing.Viewer(lambda *_: None, saved=record).offer()
        expired = record[:4] + (0,)
        with self.assertRaisesRegex(ValueError, "到期"):
            await pairing.Viewer(lambda *_: None, saved=expired).offer()

    async def test_dropped_session_resumes_without_prompt(self):
        link = await self.pair()
        record, = pairing.saved_devices()
        self.host.busy = True
        self.host.finish(link, True)
        prompts = self.seen.count("request")
        await self.run_viewer(pairing.Viewer(None, saved=record), prompt=False)
        self.assertEqual(self.seen.count("request"), prompts)

    async def test_changed_certificate_is_rejected(self):
        await self.pair()
        record, = pairing.saved_devices()
        forged = ("X" * 43,) + record[1:]
        with self.assertRaisesRegex(ValueError, "未找到对方"):
            await pairing.Viewer(lambda *_: None, saved=forged).offer()
        with self.assertRaisesRegex(ValueError, "未找到对方"):
            await pairing.Viewer(lambda *_: None, target={**self.target(), "instance": "ts-other"}).offer()
