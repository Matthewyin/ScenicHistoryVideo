import argparse
import asyncio
import base64
import binascii
import os
import sys
import threading
import textwrap

from aiortc import RTCConfiguration, RTCIceServer, RTCPeerConnection, RTCSessionDescription


def show(text):
    print(text, flush=True)


def terminal_input(loop):
    lines = asyncio.Queue(maxsize=8)

    def read():
        while True:
            line = sys.stdin.readline()
            try:
                asyncio.run_coroutine_threadsafe(lines.put(line), loop).result()
            except RuntimeError:
                return
            if not line:
                return

    threading.Thread(target=read, daemon=True).start()
    return lines


def encode(description):
    body = base64.urlsafe_b64encode(description.sdp.encode()).decode()
    return f"ts1.{description.type}.{body}"


def decode(token, kind, *, desktop=False):
    prefix = f"ts1.{kind}."
    if len(token) > 65536 or not token.startswith(prefix):
        raise ValueError("配对码类型或长度有误")
    try:
        sdp = base64.b64decode(token[len(prefix):], altchars=b"-_", validate=True).decode()
    except (UnicodeError, binascii.Error) as error:
        raise ValueError("配对码不完整") from error
    media = [line for line in sdp.splitlines() if line.startswith("m=")]
    expected = ["m=application", "m=video"] if desktop else ["m=application"]
    if sorted(line.split()[0] for line in media) != expected or "a=fingerprint:" not in sdp:
        raise ValueError("配对码缺少数据通道或证书指纹")
    return RTCSessionDescription(sdp=sdp, type=kind)


async def session(role, stun):
    servers = [RTCIceServer(urls=stun)] if stun else []
    pc = RTCPeerConnection(RTCConfiguration(iceServers=servers))
    lines = terminal_input(asyncio.get_running_loop())
    ready = asyncio.Event()
    ended = asyncio.Event()
    channel = None

    @pc.on("connectionstatechange")
    def state_changed():
        if pc.connectionState in ("failed", "closed"):
            ended.set()

    def bind(dc):
        nonlocal channel
        if dc.label != "townscroll" or channel is not None:
            dc.close()
            return
        channel = dc
        dc.on("open", ready.set)
        dc.on("close", ended.set)

        @dc.on("message")
        def received(message):
            if isinstance(message, str):
                show("对方 > " + "".join(c if c.isprintable() else "�" for c in message))

        if dc.readyState == "open":
            ready.set()

    pc.on("datachannel", bind)

    async def remote(kind):
        show("粘贴对方的" + ("邀请" if kind == "offer" else "应答") + "码后回车")
        token = ""
        while len(token) <= 65536:
            line = await lines.get()
            if not line:
                raise ValueError("输入已关闭，配对结束")
            token += line.strip()
            if token.endswith("~"):
                await pc.setRemoteDescription(decode(token[:-1], kind))
                return
        raise ValueError("配对码过长")

    async def publish(description):
        await pc.setLocalDescription(description)
        show("将下面的配对码完整发给对方，包括结尾的 ~")
        show("\n".join(textwrap.wrap(encode(pc.localDescription) + "~", 180, break_on_hyphens=False)))

    try:
        if role == "invite":
            bind(pc.createDataChannel("townscroll"))
            await publish(await pc.createOffer())
            await remote("answer")
        else:
            await remote("offer")
            await publish(await pc.createAnswer())

        connected = asyncio.create_task(ready.wait())
        closed = asyncio.create_task(ended.wait())
        try:
            await asyncio.wait({connected, closed}, timeout=45, return_when=asyncio.FIRST_COMPLETED)
            if not ready.is_set() or ended.is_set():
                raise ValueError("直连失败，请检查配对码、网络和 UDP 防火墙设置")
            show("已建立直连。输入消息后回车，输入 /quit 退出。")
            while not ended.is_set():
                line = asyncio.create_task(lines.get())
                await asyncio.wait({line, closed}, return_when=asyncio.FIRST_COMPLETED)
                if closed.done():
                    line.cancel()
                    break
                text = line.result().rstrip("\r\n")
                if not line.result() or text == "/quit":
                    break
                if len(text.encode()) > 16384:
                    show("单条消息上限为 16 KiB")
                elif text:
                    channel.send(text)
        finally:
            connected.cancel()
            closed.cancel()
    finally:
        await pc.close()


def main():
    parser = argparse.ArgumentParser(description="Townscroll 点对点连接")
    parser.add_argument("role", choices=("invite", "join"), help="发起邀请或加入连接")
    parser.add_argument("--stun", default=os.getenv("TOWNSCROLL_STUN", "stun:stun.l.google.com:19302"),
                        help="STUN 服务地址；传入空字符串时只使用本机候选地址")
    args = parser.parse_args()
    if args.stun and not args.stun.startswith("stun:"):
        parser.error("请输入以 stun: 开头的地址")
    try:
        asyncio.run(session(args.role, args.stun))
    except KeyboardInterrupt:
        pass
    except Exception as error:
        parser.exit(1, f"连接结束：{error}\n")
