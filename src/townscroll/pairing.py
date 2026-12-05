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

from townscroll.bonjour import Advertisement

PORT = 45873
MONTH = 30 * 86400
WINDOW = 600
RESUME = 30
TOKEN = r"[A-Za-z0-9_-]{43}"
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
        db.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        db.execute("DELETE FROM devices WHERE expires <= ?", (time.time(),))
        yield db


def saved_devices():
    with database() as db:
        return db.execute("SELECT id,name,address,secret,expires FROM devices WHERE address != '' ORDER BY name").fetchall()


def trusted_controllers():
    with database() as db:
        return db.execute("SELECT id,name,expires FROM devices WHERE address = '' ORDER BY name").fetchall()


def remove_device(device_id):
    with database() as db:
        db.execute("DELETE FROM devices WHERE id=?", (device_id,))


def paused():
    with database() as db:
        return db.execute("SELECT 1 FROM settings WHERE key='paused'").fetchone() is not None


def set_paused(value):
    with database() as db:
        if value:
            db.execute("INSERT OR REPLACE INTO settings VALUES ('paused', '1')")
        else:
            db.execute("DELETE FROM settings WHERE key='paused'")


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


ERRORS = {
    "busy": "对方正在被其他设备控制，请稍后再试。",
    "paused": "对方已暂停远程接入。",
    "denied": "对方拒绝了本次连接。",
    "invalid": "配对已失效或已被对方移除，请重新配对。",
    "closed": "对方未开启配对。请让对方在「共享桌面」点「添加新设备」。",
}


class Refused(Exception):
    pass


async def send(writer, **fields):
    writer.write(json.dumps(fields, separators=(",", ":")).encode() + b"\n")
    await writer.drain()


async def read(reader, timeout):
    data = await asyncio.wait_for(reader.readline(), timeout)
    if not data:
        raise ValueError("对方已关闭连接")
    msg = json.loads(data)
    if not isinstance(msg, dict):
        raise ValueError("连接消息无效")
    if "error" in msg:
        raise ValueError(ERRORS.get(msg["error"], "对方拒绝了连接。"))
    return msg


def display_name(raw):
    return "".join(c for c in str(raw)[:60] if c.isprintable()).strip() or "Mac"


def local_name():
    return display_name(socket.gethostname().removesuffix(".local"))


def instance(pin):
    return "ts-" + pin[:16]


def commitment(nonce):
    return hashlib.sha256(nonce.encode()).hexdigest()


def short_code(pin, controller_nonce, host_nonce):
    # 控制端先提交随机数的哈希，共享端再给出随机数，中间人无法挑选输入让两端短码一致。
    value = hashlib.sha256(f"{pin}|{controller_nonce}|{host_nonce}".encode()).digest()
    number = int.from_bytes(value[:4], "big") % 1_000_000
    return f"{number // 1000:03d} {number % 1000:03d}"


class Request:
    def __init__(self, link, code, decision):
        self.link, self.code, self.decision = link, code, decision


class HostLink:
    """共享端已批准的一条信令连接，负责交换 WebRTC 协商并保存新配对。"""

    def __init__(self, reader, writer, ip, name, device_id=None, ticket=None, expires=None):
        self.reader, self.writer, self.ip, self.name = reader, writer, ip, name
        self.device_id, self.ticket, self.expires = device_id, ticket, expires

    async def host(self, offer):
        await send(self.writer, offer=offer)
        answer = (await read(self.reader, 45)).get("answer")
        if not isinstance(answer, str) or not answer.startswith("desktop2."):
            raise ValueError("应答格式错误")
        fresh = self.device_id is None
        ticket = self.ticket or secrets.token_urlsafe(32)
        expires = self.expires or int(time.time()) + MONTH
        await send(self.writer, ticket=ticket, expires=expires, name=local_name())
        if (await read(self.reader, 10)).get("received") is not True:
            raise ValueError("对方未确认收到设备凭据")
        if fresh:
            with database() as db:
                db.execute("INSERT INTO devices VALUES (?,?,?,?,?)", (digest(ticket.encode()), self.name, "", "", expires))
        try:
            await send(self.writer, paired=True)
        except BaseException:
            if fresh:
                remove_device(digest(ticket.encode()))
            raise
        self.device_id = digest(ticket.encode())
        return answer

    def close(self):
        self.writer.close()


class Host:
    """共享端常驻监听，接收已配对设备的请求；仅在配对窗口内接受新设备。"""

    def __init__(self, notify):
        self.notify = notify
        self.ctx, self.pin = server_identity()
        self.window_until = 0
        self.busy = False
        self.resume = None
        self.server = self.advertisement = self.window_timer = None

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "0.0.0.0", PORT, ssl=self.ctx, limit=LIMIT,
                                                 ssl_handshake_timeout=5)
        try:
            self.advertisement = Advertisement(instance(self.pin), PORT, self.fields())
            await self.advertisement.registered
        except BaseException:
            self.server.close()
            raise

    def fields(self):
        if self.pairing_open():
            return {"v": "1", "pair": "1", "name": local_name()}
        return {"v": "1"}

    def pairing_open(self):
        return time.monotonic() < self.window_until

    def open_window(self):
        self.window_until = time.monotonic() + WINDOW
        self.advertisement.update(self.fields())
        if self.window_timer:
            self.window_timer.cancel()
        self.window_timer = asyncio.get_running_loop().call_later(WINDOW, self.close_window)
        return f"TS4/{address()}/{self.pin}"

    def close_window(self):
        self.window_until = 0
        if self.window_timer:
            self.window_timer.cancel()
            self.window_timer = None
        self.advertisement.update(self.fields())
        self.notify("window", None)

    def finish(self, link, dropped):
        self.busy = False
        self.resume = (link.device_id, time.monotonic() + RESUME) if dropped and link.device_id else None

    async def close(self):
        if self.window_timer:
            self.window_timer.cancel()
        if self.advertisement:
            self.advertisement.close()
        self.server.close()
        await self.server.wait_closed()

    async def handle(self, reader, writer):
        try:
            peer = writer.get_extra_info("peername")
            hello = await read(reader, 6)
            await self.admit(reader, writer, peer[0], hello)
        except Refused as reason:
            with contextlib.suppress(OSError):
                await send(writer, error=str(reason))
            writer.close()
        except (ValueError, OSError, TimeoutError):
            writer.close()

    async def admit(self, reader, writer, ip, hello):
        if paused():
            raise Refused("paused")
        if self.busy:
            raise Refused("busy")
        self.busy = True
        try:
            token, code = hello.get("token"), None
            if token is not None:
                if not isinstance(token, str) or not re.fullmatch(TOKEN, token):
                    raise Refused("invalid")
                device_id = digest(token.encode())
                with database() as db:
                    known = db.execute("SELECT name,expires FROM devices WHERE id=? AND address=''",
                                       (device_id,)).fetchone()
                if not known:
                    raise Refused("invalid")
                link = HostLink(reader, writer, ip, known[0], device_id, token, known[1])
            else:
                if not self.pairing_open():
                    raise Refused("closed")
                commit = hello.get("pair")
                if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{64}", commit):
                    raise Refused("invalid")
                host_nonce = secrets.token_hex(16)
                await send(writer, nonce=host_nonce)
                reveal = (await read(reader, 10)).get("reveal")
                if not isinstance(reveal, str) or len(reveal) > 64 or commitment(reveal) != commit:
                    raise Refused("invalid")
                code = short_code(self.pin, reveal, host_nonce)
                link = HostLink(reader, writer, ip, display_name(hello.get("name", "Mac")))
            resumed = (token is not None and self.resume is not None and self.resume[0] == link.device_id
                       and time.monotonic() < self.resume[1])
            self.resume = None
            if not resumed:
                decision = asyncio.get_running_loop().create_future()
                self.notify("request", Request(link, code, decision))
                # 等待期间对端不会发送数据，读到 EOF 说明控制端已取消请求。
                withdrawn = asyncio.ensure_future(reader.read(1))
                await asyncio.wait({decision, withdrawn}, timeout=120, return_when=asyncio.FIRST_COMPLETED)
                withdrawn.cancel()
                allowed = decision.done() and decision.result()
                if allowed is not True:
                    self.notify("request_closed", link)
                    raise Refused("denied")
            if code:
                self.close_window()
        except BaseException:
            self.busy = False
            raise
        self.notify("approved", link)


class Viewer:
    """控制端：按设备身份找到共享端，完成认证并交换 WebRTC 协商。"""

    def __init__(self, notify, saved=None, target=None, browser=None):
        self.notify, self.saved, self.target, self.browser = notify, saved, target, browser
        self.writer = None

    async def connect(self, endpoints, pin, prefix):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        for host, port in dict.fromkeys(endpoints):
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(
                    host, port, ssl=ctx, server_hostname=host, limit=LIMIT), 5)
            except (OSError, TimeoutError):
                continue
            peer = digest(writer.get_extra_info("ssl_object").getpeercert(binary_form=True))
            if secrets.compare_digest(peer, pin) if pin else instance(peer) == prefix:
                self.address, self.pin = host, peer
                return reader, writer
            writer.close()
        raise ValueError("未找到对方。请确认两台 Mac 在同一网络，且对方已打开 Townscroll。")

    async def offer(self):
        if self.saved:
            pin, name, last, token, expires = self.saved
            if expires <= time.time():
                raise ValueError("配对已到期，请重新配对。")
            endpoints = await self.browser.lookup(instance(pin), 3) if self.browser else []
            endpoints.append((last, PORT))
            self.reader, self.writer = await self.connect(endpoints, pin, None)
            hello = {"token": token}
        else:
            target = self.target
            self.reader, self.writer = await self.connect([(target["address"], target["port"])],
                                                         target.get("pin"), target.get("instance"))
            controller_nonce = secrets.token_hex(16)
            hello = {"pair": commitment(controller_nonce), "name": local_name()}
        try:
            await send(self.writer, **hello)
            if self.saved:
                self.notify("pending", f"等待 {self.saved[1]} 允许本次控制。")
            else:
                host_nonce = (await read(self.reader, 10)).get("nonce")
                if not isinstance(host_nonce, str) or not re.fullmatch(r"[0-9a-f]{32}", host_nonce):
                    raise ValueError("配对消息无效")
                await send(self.writer, reveal=controller_nonce)
                self.notify("code", short_code(self.pin, controller_nonce, host_nonce))
            return (await read(self.reader, 130))["offer"]
        except BaseException:
            self.close()
            raise

    async def answer(self, answer):
        try:
            await send(self.writer, answer=answer)
            record = await read(self.reader, 15)
            ticket, expires = record.get("ticket"), record.get("expires")
            if not isinstance(ticket, str) or not re.fullmatch(TOKEN, ticket) or type(expires) is not int:
                raise ValueError("设备配对回执无效")
            await send(self.writer, received=True)
            if (await read(self.reader, 10)).get("paired") is not True:
                raise ValueError("对方未完成配对")
            with database() as db:
                db.execute("INSERT OR REPLACE INTO devices VALUES (?,?,?,?,?)",
                           (self.pin, display_name(record.get("name", "")), self.address,
                            ticket, min(expires, int(time.time()) + MONTH)))
        finally:
            self.close()

    def close(self):
        if self.writer:
            self.writer.close()
