import asyncio
import contextlib
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from townscroll import pairing


class PairingTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        root = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.stack.enter_context(patch.object(pairing, "DIRECTORY", Path(root)))
        self.stack.enter_context(patch.dict(os.environ, TOWNSCROLL_SIGNAL_HOST="127.0.0.1"))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.stack.enter_context(patch.object(pairing, "PORT", sock.getsockname()[1]))

    async def exchange(self, *, saved=None, approve=True, wrong_pin=False, invalid=False):
        mailbox, approval, events = asyncio.Queue(), asyncio.Queue(), asyncio.Queue()
        def host_event(event, value):
            events.put_nowait((event, value))
        h = pairing.Pairing(host_event, approval)
        v = pairing.Pairing(lambda *_: None, mailbox, saved)
        task = asyncio.create_task(h.host("desktop2.offer"))
        try:
            async with asyncio.timeout(4):
                event, invite = await events.get()
                self.assertEqual(event, "invite")
                if wrong_pin:
                    fields = invite.split("/")
                    fields[2] = "X" * 43
                    invite = "/".join(fields)
                mailbox.put_nowait(invite)
                offer = asyncio.create_task(v.offer())
                if invalid or wrong_pin:
                    with self.assertRaises(ValueError):
                        await offer
                    self.assertTrue(events.empty())
                    return
                event, _ = await events.get()
                self.assertEqual(event, "approve")
                self.assertFalse(offer.done())
                approval.put_nowait(approve)
                if not approve:
                    with self.assertRaises(ValueError): await offer
                    with self.assertRaises(ValueError): await task
                    return
                self.assertEqual(await offer, "desktop2.offer")
                await v.answer("desktop2.answer")
                self.assertEqual(await task, "desktop2.answer")
        finally:
            v.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def test_first_pair_reconnect_reject_and_revoke(self):
        await self.exchange(approve=False)
        self.assertFalse(pairing.saved_devices())
        await self.exchange()
        record, = pairing.saved_devices()
        await self.exchange(saved=record)
        self.assertEqual(pairing.saved_devices()[0][-1], record[-1])
        pairing.forget_devices()
        await self.exchange(saved=record, invalid=True)

    async def test_pin_mismatch_and_expiry(self):
        await self.exchange(wrong_pin=True)
        await self.exchange()
        record, = pairing.saved_devices()
        with pairing.database() as db:
            db.execute("UPDATE devices SET expires=0 WHERE address=''")
        await self.exchange(saved=record, invalid=True)
