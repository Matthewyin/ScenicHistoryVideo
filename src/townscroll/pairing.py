import asyncio
import base64
import contextlib
import datetime
import hashlib
import json
import os
import re
import secrets
import socket
import sqlite3
import ssl
import tempfile
import time
from pathlib import Path

PORT = 45873
MONTH = 30 * 86400
LIMIT = 96000
DIRECTORY = Path.home() / "Library/Application Support/Townscroll"


def digest(data):
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")


def record_dir():
    DIRECTORY.mkdir(mode=0o700, parents=True, exist_ok=True)
    return DIRECTORY


@contextlib.contextmanager
def database():
    path = record_dir() / "devices.sqlite"
    os.close(os.open(path, os.O_CREAT | os.O_WRONLY, 0o600))
    with contextlib.closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, name TEXT, address TEXT, secret TEXT, expires INTEGER)")
        db.execute("DELETE FROM devices WHERE expires <= ?", (time.time(),))
        yield db


def saved_devices():
    with database() as db:
        return db.execute("SELECT id,name,address,secret,expires FROM devices WHERE address != '' ORDER BY name").fetchall()


def forget_devices():
    with database() as db:
        db.execute("DELETE FROM devices")


def server_identity():
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    path = record_dir() / "identity.pem"
    if not path.exists():
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Townscroll")])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
                .not_valid_after(now + datetime.timedelta(days=3650)).sign(key, hashes.SHA256()))
        with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
            tmp.write(cert.public_bytes(serialization.Encoding.PEM))
            tmp.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                        serialization.NoEncryption()))
            tmp.flush()
            with contextlib.suppress(FileExistsError):
                os.link(tmp.name, path)
    pem = path.read_bytes().split(b"-----END CERTIFICATE-----")[0] + b"-----END CERTIFICATE-----\n"
    pin = digest(ssl.PEM_cert_to_DER_cert(pem.decode()))
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(path)
    return ctx, pin


def address():
    override = os.getenv("TOWNSCROLL_SIGNAL_HOST")
    if override:
        return override
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("192.0.2.1", 9))
        return probe.getsockname()[0]


async def send(writer, **fields):
    writer.write(json.dumps(fields, separators=(",", ":")).encode() + b"\n")
    await writer.drain()


async def read(reader, timeout):
    data = await asyncio.wait_for(reader.readline(), timeout)
    if not data:
        raise ValueError("对方已关闭配对连接")
    msg = json.loads(data)
    if not isinstance(msg, dict):
        raise ValueError("配对消息无效")
    if "error" in msg:
        raise ValueError("对方拒绝了连接，或配对凭据已失效")
    return msg


def display_name(raw):
    return "".join(c for c in str(raw)[:60] if c.isprintable()).strip() or "Mac"


class Pairing:
    def __init__(self, notify, inbox, saved=None):
        self.notify, self.inbox, self.saved = notify, inbox, saved
        self.writer = None

    async def host(self, offer):
        ctx, pin = server_identity()
        secret = secrets.token_urlsafe(18)
        until = time.monotonic() + 600
        waiting = asyncio.Queue(maxsize=1)

        def connected(reader, writer):
            if waiting.full():
                writer.close()
            else:
                waiting.put_nowait((reader, writer))

        server = await asyncio.start_server(connected, "0.0.0.0", PORT, ssl=ctx, limit=LIMIT,
                                            ssl_handshake_timeout=5)
        try:
            self.notify("invite", f"TS3/{address()}/{pin}/{secret}")
            while True:
                reader, self.writer = await waiting.get()
                try:
                    hello = await read(reader, 6)
                    token = hello.get("token")
                    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{24,64}", token):
                        raise ValueError("无效凭据")
                    key = digest(token.encode())
                    with database() as db:
                        known = db.execute("SELECT name,expires FROM devices WHERE id=? AND address=''", (key,)).fetchone()
                    fresh = time.monotonic() < until and secrets.compare_digest(token, secret)
                    if known or fresh:
                        break
                except (ValueError, OSError, TimeoutError):
                    pass
                with contextlib.suppress(OSError):
                    await send(self.writer, error="invalid")
                self.writer.close()
            server.close()
            name = known[0] if known else display_name(hello.get("name", "Mac"))
            ip = self.writer.get_extra_info("peername")[0]
            self.notify("approve", f"{name}（{ip}）请求查看你的主屏幕并操作键鼠。")
            if await asyncio.wait_for(self.inbox.get(), 120) is not True:
                await send(self.writer, error="denied")
                raise ValueError("已拒绝本次连接")
            await send(self.writer, offer=offer)
            answer = (await read(reader, 45)).get("answer")
            if not isinstance(answer, str) or not answer.startswith("desktop2."):
                raise ValueError("应答格式错误")
            ticket = token if known else secrets.token_urlsafe(32)
            expires = known[1] if known else int(time.time()) + MONTH
            await send(self.writer, ticket=ticket, expires=expires, name=socket.gethostname())
            if (await read(reader, 10)).get("received") is not True:
                raise ValueError("对方未确认收到设备凭据")
            if not known:
                with database() as db:
                    db.execute("INSERT INTO devices VALUES (?,?,?,?,?)",
                               (digest(ticket.encode()), name, "", "", expires))
            try:
                await send(self.writer, paired=True)
            except BaseException:
                if not known:
                    with database() as db:
                        db.execute("DELETE FROM devices WHERE id=?", (digest(ticket.encode()),))
                raise
            return answer
        finally:
            server.close()
            self.close()
            while not waiting.empty():
                waiting.get_nowait()[1].close()
            await server.wait_closed()

    async def offer(self):
        if self.saved:
            self.pin, _, self.host_address, token, expires = self.saved
            if expires <= time.time():
                raise ValueError("设备配对已到期，请输入新邀请码")
        else:
            parts = (await self.inbox.get()).split("/")
            if len(parts) != 4 or parts[0] != "TS3":
                raise ValueError("请输入共享方生成的 TS3 邀请码")
            _, self.host_address, self.pin, token = parts
        if not re.fullmatch(r"[a-zA-Z0-9.-]{1,253}", self.host_address) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", self.pin):
            raise ValueError("邀请码中的地址或指纹无效")
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.reader, self.writer = await asyncio.wait_for(asyncio.open_connection(
            self.host_address, PORT, ssl=ctx, server_hostname=self.host_address, limit=LIMIT), 12)
        try:
            peer = self.writer.get_extra_info("ssl_object").getpeercert(binary_form=True)
            if not secrets.compare_digest(digest(peer), self.pin):
                raise ValueError("对方设备的证书指纹已改变，请核实设备并重新配对")
            await send(self.writer, token=token, name=socket.gethostname())
            self.notify("pending", "等待对方允许本次桌面控制。")
            return (await read(self.reader, 130))["offer"]
        except BaseException:
            self.close()
            raise

    async def answer(self, answer):
        try:
            await send(self.writer, answer=answer)
            record = await read(self.reader, 15)
            ticket, expires = record.get("ticket"), record.get("expires")
            if not isinstance(ticket, str) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket) or type(expires) is not int:
                raise ValueError("设备配对回执无效")
            await send(self.writer, received=True)
            if (await read(self.reader, 10)).get("paired") is not True:
                raise ValueError("对方未完成配对")
            with database() as db:
                db.execute("INSERT OR REPLACE INTO devices VALUES (?,?,?,?,?)",
                           (self.pin, display_name(record.get("name", "")), self.host_address,
                            ticket, min(expires, int(time.time()) + MONTH)))
        finally:
            self.close()

    def close(self):
        if self.writer:
            self.writer.close()
