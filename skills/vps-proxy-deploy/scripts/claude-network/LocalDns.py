"""Loopback-only NRPT endpoint forwarding AI A queries to the existing local FlClash DNS."""
import asyncio
import ipaddress
import socket
import struct
import threading
import time

ADDRESS = "127.0.0.2"


def windows_policy_domains():
    """Read only the namespaces Windows assigns to this loopback service."""
    try:
        import winreg
    except ImportError:
        return set()
    domains = set()
    path = r"SYSTEM\CurrentControlSet\Services\Dnscache\Parameters\DnsPolicyConfig"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as root:
            for index in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, index)) as rule:
                        label = winreg.QueryValueEx(rule, "DisplayName")[0]
                        servers = winreg.QueryValueEx(rule, "GenericDNSServers")[0]
                        if label == "ClaudeNetworkGuard DNS v1" and servers == ADDRESS:
                            names = winreg.QueryValueEx(rule, "Name")[0]
                            domains.update(n.strip(".").lower() for n in names if n.strip("."))
                except OSError:
                    continue
    except OSError:
        pass
    return domains


def question(packet):
    if len(packet)<17 or packet[2]&0x80 or packet[4:6]!=b"\x00\x01":
        raise ValueError("unsupported DNS request")
    labels=[]
    pos=12
    while pos<len(packet) and packet[pos]:
        size=packet[pos]
        pos+=1
        if size>63 or pos+size>=len(packet): raise ValueError("invalid DNS label")
        labels.append(packet[pos:pos+size].decode("ascii").lower())
        pos+=size
    if pos+5>len(packet): raise ValueError("truncated DNS question")
    typ,cls=struct.unpack_from("!HH",packet,pos+1)
    return ".".join(labels),typ,cls,pos+5


def response(packet,end,code):
    return packet[:2]+struct.pack("!HHHHH",0x8080|(packet[2]&1)<<8|code,1,0,0,0)+packet[12:end]


class DnsBridge:
    def __init__(self,suffixes,verify,observe=None):
        self.suffixes=set(suffixes) | windows_policy_domains()
        self.verify=verify
        self.observe=observe
        self.state="starting"

    async def answer(self,packet):
        host,typ,cls,end=question(packet)
        if cls!=1 or not any(host==d or host.endswith("."+d) for d in self.suffixes):
            return response(packet,end,5)
        if typ==1:
            result=await self.forward_ipv4(packet,end)
        else:
            result=response(packet,end,0)
        if self.observe:
            self.observe("windows-dns",domain=host,qtype=typ,rcode=result[3]&15,
                         answers=struct.unpack_from("!H",result,6)[0])
        return result

    async def forward_ipv4(self,packet,end):
        writer=None
        try:
            reader,writer=await asyncio.wait_for(asyncio.open_connection("127.0.0.1",1053),1)
            self.verify(writer.get_extra_info("sockname")[1],1053)
            writer.write(struct.pack("!H",len(packet))+packet)
            await writer.drain()
            size=struct.unpack("!H",await asyncio.wait_for(reader.readexactly(2),2))[0]
            answer=await asyncio.wait_for(reader.readexactly(size),2)
            _,_,_,offset=question(answer[:2]+bytes([answer[2]&127])+answer[3:])
            # The Windows client gets only fake IPv4 answers from the current TUN range.
            if answer[:2]!=packet[:2] or answer[3]&15 or struct.unpack_from("!H",answer,6)[0]!=1:
                return response(packet,end,2)
            if answer[offset:offset+2]!=b"\xc0\x0c": return response(packet,end,2)
            atype,aclass,ttl,length=struct.unpack_from("!HHIH",answer,offset+2)
            address=ipaddress.IPv4Address(answer[offset+12:offset+16])
            if atype==aclass==1 and length==4 and address in ipaddress.ip_network("198.18.0.0/15"):
                return response(packet,end,0)[:6]+b"\x00\x01"+b"\0"*4+packet[12:end]+b"\xc0\x0c"+struct.pack("!HHIH",1,1,min(ttl,30),4)+address.packed
        except (OSError,ValueError,asyncio.TimeoutError,asyncio.IncompleteReadError,struct.error):
            pass
        finally:
            if writer: writer.close()
        return response(packet,end,2)

    async def serve(self):
        slots=asyncio.Semaphore(32)
        bridge=self
        class Datagram(asyncio.DatagramProtocol):
            def connection_made(self,transport): self.transport=transport
            def datagram_received(self,data,peer):
                if slots.locked() or len(data)>4096: return
                async def reply():
                    async with slots:
                        try: self.transport.sendto(await bridge.answer(data),peer)
                        except (ValueError,OSError): pass
                asyncio.create_task(reply())
        async def stream(reader,writer):
            try:
                async with slots:
                    n=struct.unpack("!H",await asyncio.wait_for(reader.readexactly(2),2))[0]
                    if n>4096: return
                    data=await asyncio.wait_for(reader.readexactly(n),2)
                    result=await self.answer(data)
                    writer.write(struct.pack("!H",len(result))+result)
                    await writer.drain()
            except (ValueError,OSError,asyncio.TimeoutError,asyncio.IncompleteReadError): pass
            finally: writer.close()
        tcp=await asyncio.start_server(stream,ADDRESS,53)
        try:
            udp,_=await asyncio.get_running_loop().create_datagram_endpoint(Datagram,local_addr=(ADDRESS,53),family=socket.AF_INET)
            try:
                self.state="ready"
                async with tcp: await tcp.serve_forever()
            finally: udp.close()
        finally: tcp.close()

    def start(self):
        def worker():
            while True:
                try:
                    asyncio.run(self.serve())
                    return
                except OSError:
                    self.state = "unavailable"
                    # The previous monitor may still be releasing the loopback port.
                    time.sleep(2)
        threading.Thread(target=worker,daemon=True).start()
