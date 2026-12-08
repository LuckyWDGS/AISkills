"""Read the host's active, unambiguous WSL NAT prefixes without starting a guest."""
import ctypes as ct
from ctypes import wintypes as wt
import ipaddress
import socket


class SocketAddress(ct.Structure):
    _fields_ = [("pointer", ct.c_void_p), ("size", ct.c_int)]


class Unicast(ct.Structure):
    pass


Unicast._fields_ = [
    ("alignment", ct.c_uint64), ("next", ct.POINTER(Unicast)), ("address", SocketAddress),
    ("prefix_origin", ct.c_int), ("suffix_origin", ct.c_int), ("dad_state", ct.c_int),
    ("valid", wt.ULONG), ("preferred", wt.ULONG), ("lease", wt.ULONG), ("prefix", ct.c_ubyte)]


class Adapter(ct.Structure):
    pass


Adapter._fields_ = [
    ("alignment", ct.c_uint64), ("next", ct.POINTER(Adapter)), ("id", ct.c_void_p),
    ("unicast", ct.POINTER(Unicast)), ("anycast", ct.c_void_p), ("multicast", ct.c_void_p),
    ("dns", ct.c_void_p), ("suffix", ct.c_void_p), ("description", ct.c_void_p),
    ("friendly", wt.LPWSTR), ("mac", ct.c_ubyte*8), ("mac_length", wt.ULONG),
    ("flags", wt.ULONG), ("mtu", wt.ULONG), ("type", wt.ULONG), ("status", ct.c_int)]


def wsl_networks():
    get = ct.windll.iphlpapi.GetAdaptersAddresses
    get.argtypes = [wt.ULONG, wt.ULONG, ct.c_void_p, ct.c_void_p, ct.POINTER(wt.ULONG)]
    get.restype = wt.ULONG
    size = wt.ULONG(16384)
    for _ in range(3):
        buf = ct.create_string_buffer(size.value)
        result = get(socket.AF_UNSPEC, 0x0e, None, buf, ct.byref(size))
        if result != 111:   # ERROR_BUFFER_OVERFLOW
            break
    if result:
        raise OSError(result, "Windows adapter inventory unavailable")
    host, wsl, other = set(), set(), set()
    ptr = ct.cast(buf, ct.POINTER(Adapter))
    while ptr:
        adapter = ptr.contents
        label = (adapter.friendly or "").casefold()
        named = label == "vethernet (wsl)" or label.startswith("vethernet (wsl (")
        addr = adapter.unicast
        while addr and adapter.status == 1:
            entry = addr.contents
            raw = ct.string_at(entry.address.pointer, entry.address.size)
            family = int.from_bytes(raw[:2], "little")
            packed = raw[4:8] if family == socket.AF_INET else raw[8:24] if family == socket.AF_INET6 else b""
            if packed:
                ip = ipaddress.ip_address(packed)
                host.add(ip)
                if not ip.is_link_local and not ip.is_loopback and 0 < entry.prefix <= ip.max_prefixlen:
                    net = ipaddress.ip_network((ip,entry.prefix), strict=False)
                    (wsl if named else other).add(net)
            addr = entry.next
        ptr = adapter.next
    return host, {net for net in wsl if not any(net.version==n.version and net.overlaps(n) for n in other)}


def wsl_source(value, host, nets):
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return False
    return addr not in host and any(addr in net for net in nets)
