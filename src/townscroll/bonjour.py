import asyncio
import ctypes as c
import socket

SERVICE = b"_townscroll._tcp"
FLAG_ADD = 0x2
IPV4 = 0x1

dnssd = c.CDLL("/usr/lib/libSystem.B.dylib")
Ref = c.c_void_p
RegisterReply = c.CFUNCTYPE(None, Ref, c.c_uint32, c.c_int32, c.c_char_p, c.c_char_p, c.c_char_p, c.c_void_p)
BrowseReply = c.CFUNCTYPE(None, Ref, c.c_uint32, c.c_uint32, c.c_int32, c.c_char_p, c.c_char_p, c.c_char_p, c.c_void_p)
ResolveReply = c.CFUNCTYPE(None, Ref, c.c_uint32, c.c_uint32, c.c_int32, c.c_char_p, c.c_char_p,
                           c.c_uint16, c.c_uint16, c.POINTER(c.c_ubyte), c.c_void_p)
AddressReply = c.CFUNCTYPE(None, Ref, c.c_uint32, c.c_uint32, c.c_int32, c.c_char_p, c.POINTER(c.c_ubyte),
                           c.c_uint32, c.c_void_p)
for name, args in [
    ("DNSServiceRegister", [c.POINTER(Ref), c.c_uint32, c.c_uint32, c.c_char_p, c.c_char_p, c.c_char_p,
                            c.c_char_p, c.c_uint16, c.c_uint16, c.c_char_p, RegisterReply, c.c_void_p]),
    ("DNSServiceBrowse", [c.POINTER(Ref), c.c_uint32, c.c_uint32, c.c_char_p, c.c_char_p, BrowseReply, c.c_void_p]),
    ("DNSServiceResolve", [c.POINTER(Ref), c.c_uint32, c.c_uint32, c.c_char_p, c.c_char_p, c.c_char_p,
                           ResolveReply, c.c_void_p]),
    ("DNSServiceGetAddrInfo", [c.POINTER(Ref), c.c_uint32, c.c_uint32, c.c_uint32, c.c_char_p, AddressReply, c.c_void_p]),
    ("DNSServiceUpdateRecord", [Ref, c.c_void_p, c.c_uint32, c.c_uint16, c.c_char_p, c.c_uint32]),
    ("DNSServiceRefSockFD", [Ref]),
    ("DNSServiceProcessResult", [Ref]),
    ("DNSServiceRefDeallocate", [Ref]),
]:
    getattr(dnssd, name).argtypes = args
    getattr(dnssd, name).restype = None if name == "DNSServiceRefDeallocate" else c.c_int32


def txt_record(fields):
    data = b""
    for key, value in fields.items():
        item = f"{key}={value}".encode()[:255]
        data += bytes([len(item)]) + item
    return data


def parse_txt(pointer, length):
    data, fields, pos = bytes(pointer[:length]), {}, 0
    while pos < len(data):
        item = data[pos + 1:pos + 1 + data[pos]]
        pos += 1 + data[pos]
        key, _, value = item.decode(errors="replace").partition("=")
        fields[key] = value
    return fields


class Operation:
    """把一次 dns_sd 调用接到 asyncio 事件循环上，关闭时释放系统句柄。"""

    def __init__(self, start, callback):
        self.callback = callback
        self.ref = Ref()
        error = start(c.byref(self.ref), callback)
        if error:
            raise OSError(f"Bonjour 调用失败（{error}）")
        self.fd = dnssd.DNSServiceRefSockFD(self.ref)
        self.loop = asyncio.get_running_loop()
        self.loop.add_reader(self.fd, dnssd.DNSServiceProcessResult, self.ref)

    def close(self):
        if self.ref:
            self.loop.remove_reader(self.fd)
            dnssd.DNSServiceRefDeallocate(self.ref)
            self.ref = None


class Advertisement:
    def __init__(self, instance, port, fields):
        self.registered = asyncio.get_running_loop().create_future()

        def done(ref, flags, error, *_):
            if not self.registered.done():
                if error:
                    self.registered.set_exception(OSError(f"Bonjour 注册失败（{error}）"))
                else:
                    self.registered.set_result(True)

        txt = txt_record(fields)
        self.operation = Operation(lambda ref, cb: dnssd.DNSServiceRegister(
            ref, 0, 0, instance.encode(), SERVICE, None, None, socket.htons(port), len(txt), txt, cb, None),
            RegisterReply(done))

    def update(self, fields):
        txt = txt_record(fields)
        dnssd.DNSServiceUpdateRecord(self.operation.ref, None, 0, len(txt), txt, 0)

    def close(self):
        self.operation.close()


class Browser:
    """持续浏览局域网内的 Townscroll 共享端，记录实例名对应的地址、端口和 TXT 字段。"""

    def __init__(self, changed):
        self.changed = changed
        self.found = {}
        self.pending = {}
        self.operation = Operation(lambda ref, cb: dnssd.DNSServiceBrowse(ref, 0, 0, SERVICE, None, cb, None),
                                   BrowseReply(self.browsed))

    def browsed(self, ref, flags, interface, error, name, regtype, domain, context):
        if error:
            return
        key = (name.decode(errors="replace"), interface)
        if flags & FLAG_ADD:
            if key not in self.pending:
                self.pending[key] = []
                self.resolve(key, name, regtype, domain, interface)
        else:
            for operation in self.pending.pop(key, []):
                operation.close()
            if self.found.pop(key, None):
                self.changed()

    def resolve(self, key, name, regtype, domain, interface):
        def resolved(ref, flags, index, error, fullname, target, port, length, txt, context):
            if error or key not in self.pending:
                return
            fields, port = parse_txt(txt, length), socket.ntohs(port)

            def addressed(ref, flags, index, error, hostname, address, ttl, context):
                if error or not address or key not in self.pending or address[1] != socket.AF_INET:
                    return
                ip = socket.inet_ntoa(bytes(address[4:8]))
                self.found[key] = {"instance": key[0], "address": ip, "port": port, "fields": fields}
                self.changed()

            self.pending[key].append(Operation(lambda r, cb: dnssd.DNSServiceGetAddrInfo(
                r, 0, index, IPV4, target, cb, None), AddressReply(addressed)))

        self.pending[key].append(Operation(lambda ref, cb: dnssd.DNSServiceResolve(
            ref, 0, interface, name, regtype, domain, cb, None), ResolveReply(resolved)))

    async def lookup(self, instance, timeout):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            hits = [(s["address"], s["port"]) for s in self.found.values() if s["instance"] == instance]
            if hits or loop.time() >= deadline:
                return hits
            await asyncio.sleep(0.2)

    def services(self):
        return list(self.found.values())

    def close(self):
        for operations in self.pending.values():
            for operation in operations:
                operation.close()
        self.pending.clear()
        self.operation.close()
