using System.Diagnostics;
using System.Net;
using System.Net.NetworkInformation;
using System.Net.Sockets;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Diagnostics.Tracing;
using Microsoft.Diagnostics.Tracing.Parsers;
using Microsoft.Diagnostics.Tracing.Session;

internal record Actor(string Name, string Kind, int Parent);
internal record Flow(int Pid, string Name, string Owner, string Proto, string Local, int LocalPort, string Remote, int Port, string Via);
internal sealed class TrafficWatch
{
    static readonly Guid Dns = new("1c95126e-7eea-49a9-a3fe-a378b03ddb4d");
    static readonly Regex PackagePath = new(@"[\\/]WindowsApps[\\/]AnthropicPBC\.Claude_[^\\/]+__fnn82j28hfe8t[\\/]app[\\/]", RegexOptions.IgnoreCase);
    readonly Dictionary<int, Actor> actors = new();
    readonly Dictionary<int,string> clashProcesses = new();
    readonly Dictionary<Flow,(int packets,long bytes)> active = new();
    Dictionary<string,string> interfaces = new();
    readonly object gate = new();
    readonly string folder;
    HashSet<string> guests = new();
    string guestStatus = "inventory-pending";
    readonly string? pilot;
    long skipped;
    readonly DateTime started = DateTime.UtcNow;
    readonly HashSet<string> seenDomains = new();
    TrafficWatch(string path, string? pilotPath) { folder=path; pilot=pilotPath; Directory.CreateDirectory(path); }

    public static int Main(string[] args)
    {
        if (args is ["probe", var port]) {
            using var client=new TcpClient();
            Thread.Sleep(1300);
            client.Connect(IPAddress.Loopback, int.Parse(port));
            client.GetStream().WriteByte(0);
            try { System.Net.Dns.GetHostAddresses("localhost"); } catch(SocketException) { }
            using var child=Process.Start(new ProcessStartInfo(Environment.ProcessPath!, "probe-child") { UseShellExecute=false });
            child?.WaitForExit(5000); Thread.Sleep(1300);
            return 0;
        }
        if (args is ["probe-child"]) {
            Thread.Sleep(1200);
            using var udp=new UdpClient();
            udp.Send(new byte[16],16,new IPEndPoint(IPAddress.Loopback,9));
            if(Socket.OSSupportsIPv6) {
                using var udp6=new UdpClient(AddressFamily.InterNetworkV6);
                udp6.Send(new byte[16],16,new IPEndPoint(IPAddress.IPv6Loopback,9));
            }
            Thread.Sleep(1200); return 0;
        }
        if(args is ["probe-deny",var ip]) {
            using var tcp=new TcpClient();
            try { if(!tcp.ConnectAsync(IPAddress.Parse(ip),443).Wait(1800)) return 3; return 4; }
            catch(AggregateException ex) when (ex.GetBaseException() is SocketException se) {
                Console.WriteLine(se.SocketErrorCode); return se.SocketErrorCode==SocketError.AccessDenied ? 0 : 5;
            }
        }
        if(args is ["probe-deny-udp",var gateway]) {
            var endpoint=new IPEndPoint(IPAddress.Parse(gateway),443);
            using var udp=new UdpClient(endpoint.AddressFamily);
            udp.Client.Bind(new IPEndPoint(endpoint.AddressFamily==AddressFamily.InterNetwork?IPAddress.Any:IPAddress.IPv6Any,0));
            Console.WriteLine(((IPEndPoint)udp.Client.LocalEndPoint!).Port);
            try { udp.Connect(endpoint); udp.Send(new byte[1],1); return 4; }
            catch(SocketException ex){return ex.SocketErrorCode==SocketError.AccessDenied?0:5;}
        }
        if(args.Length is not (2 or 3) || args[0]!="watch") return 2;
        var watcher=new TrafficWatch(args[1],args.Length==3 ? Path.GetFullPath(args[2]) : null);
        try { watcher.Run(); return 0; }
        catch(Exception ex) { watcher.Log("observer-error",new{type=ex.GetType().Name,message=ex.Message}); return 1; }
    }

    void Log(string kind, object data)
    {
        lock(gate) {
            var now=DateTime.UtcNow;
            var file=Path.Combine(folder,$"traffic-{now:yyyy-MM-dd}.jsonl");
            if(new FileInfo(file) is { Exists:true, Length: > 8*1024*1024 }) File.Move(file,file+".1",true);
            File.AppendAllText(file,JsonSerializer.Serialize(new {time=now,kind,data})+"\n");
        }
    }
    void Interfaces()
    {
        var result=new Dictionary<string,string>();
        foreach(var nic in NetworkInterface.GetAllNetworkInterfaces()) {
            if(nic.OperationalStatus!=OperationalStatus.Up) continue;
            string tag=nic.NetworkInterfaceType==NetworkInterfaceType.Loopback?"loopback":
                nic.Name.Equals("FlClash",StringComparison.OrdinalIgnoreCase) && nic.Description.Contains("Meta",StringComparison.OrdinalIgnoreCase)?"flclash-tun":
                nic.Name.StartsWith("vEthernet",StringComparison.OrdinalIgnoreCase)?"virtual-interface":"host-interface";
            foreach(var entry in nic.GetIPProperties().UnicastAddresses) result[entry.Address.ToString().Split('%')[0]]=tag;
        }
        interfaces=result;
        string inventory=Path.Combine(folder,"guest-state.json");
        guests.Clear();
        if(File.Exists(inventory) && DateTime.UtcNow-File.GetLastWriteTimeUtc(inventory)<TimeSpan.FromMinutes(3)) {
            try {
                using var doc=JsonDocument.Parse(File.ReadAllText(inventory)); var root=doc.RootElement;
                guests=root.GetProperty("addresses").EnumerateArray().Select(a=>a.GetString()!).ToHashSet();
                guestStatus=string.Join(",",root.GetProperty("states").EnumerateArray().Select(a=>a.GetString()));
            } catch(JsonException) { guestStatus="invalid-inventory"; }
        } else guestStatus="inventory-missing-or-stale";
    }
    static string ExePath(int id)
    {
        try { using var proc=Process.GetProcessById(id); return proc.MainModule?.FileName ?? ""; } catch { return ""; }
    }
    void TrackFlClash(int id, string file)
    {
        if(pilot!=null) return;
        var name=Path.GetFileName(file);
        if(!name.Equals("FlClash.exe",StringComparison.OrdinalIgnoreCase) &&
           !name.Equals("FlClashCore.exe",StringComparison.OrdinalIgnoreCase)) return;
        if(ExePath(id).Equals(Path.Combine(@"E:\Apps\FlClash",name),StringComparison.OrdinalIgnoreCase))
            clashProcesses[id]=name.ToLowerInvariant();
    }

    void ProcessEnd(int id,int exitStatus)
    {
        actors.Remove(id);
        if(!clashProcesses.Remove(id,out var name) || exitStatus==0) return;
        var path=Path.Combine(folder,name+".fault.json");
        File.WriteAllText(path+".new",JsonSerializer.Serialize(new {utc=DateTime.UtcNow,pid=id,exitStatus}));
        File.Move(path+".new",path,true);
    }
    static object[] CoreProcesses()
    {
        var verified=new List<object>();
        foreach(var process in Process.GetProcessesByName("FlClashCore")) {
            using(process) try {
                var path=process.MainModule?.FileName ?? "";
                var approved=Environment.GetEnvironmentVariable("ProgramFiles") + @"\FlClash\FlClashCore.exe";
                if(path.Equals(@"E:\Apps\FlClash\FlClashCore.exe",StringComparison.OrdinalIgnoreCase) ||
                   path.Equals(approved,StringComparison.OrdinalIgnoreCase))
                    verified.Add(new {pid=process.Id,started=process.StartTime.ToUniversalTime()});
            } catch(System.ComponentModel.Win32Exception) { } catch(InvalidOperationException) { }
        }
        return verified.ToArray();
    }
    void ProcessStart(int id,int parent,string file,bool bootstrap=false)
    {
        if(id<=0) return;
        // Duplicate rundown/live start records must not lose a known child.
        if(!bootstrap) actors.Remove(id);
        string leaf=Path.GetFileName(file);
        string? kind=null;
        if(pilot!=null && string.Equals(file,pilot,StringComparison.OrdinalIgnoreCase)) kind=actors.ContainsKey(parent)?"test-child":"test-root";
        else if(PackagePath.IsMatch(file)) kind=leaf.Equals("cowork-svc.exe",StringComparison.OrdinalIgnoreCase)?"cowork-service":"claude-package";
        else if(actors.TryGetValue(parent,out var pa)) kind=pa.Kind.StartsWith("test")?"test-child":"claude-child";
        if(kind==null) return;
        if(actors.TryGetValue(id,out var existing) && existing.Name==leaf) return;
        actors[id]=new(leaf,kind,parent);
        Log("process",new{pid=id,parent,name=leaf,owner=kind,existing=bootstrap});
    }

    [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
    struct ProcessEntry { public uint Size,Usage,Pid; public UIntPtr Heap; public uint Module,Threads,Parent; public int Priority; public uint Flags; [MarshalAs(UnmanagedType.ByValTStr,SizeConst=260)] public string Name; }
    [DllImport("kernel32",SetLastError=true)] static extern IntPtr CreateToolhelp32Snapshot(uint flags,uint pid);
    [DllImport("kernel32",CharSet=CharSet.Unicode)] static extern bool Process32FirstW(IntPtr snapshot,ref ProcessEntry entry);
    [DllImport("kernel32",CharSet=CharSet.Unicode)] static extern bool Process32NextW(IntPtr snapshot,ref ProcessEntry entry);
    [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);

    void Seed()
    {
        var snapshot=CreateToolhelp32Snapshot(2,0);
        if(snapshot==new IntPtr(-1)) return;
        var all=new List<(int pid,int parent,string file)>();
        try {
            var entry=new ProcessEntry {Size=(uint)Marshal.SizeOf<ProcessEntry>(),Name=""};
            if(Process32FirstW(snapshot,ref entry)) do {
                all.Add(((int)entry.Pid,(int)entry.Parent,entry.Name));
            } while(Process32NextW(snapshot,ref entry));
        } finally { CloseHandle(snapshot); }
        // Verify roots by installed path. Check parent/child creation times for
        // the initial snapshot, where a departed parent's PID may be reused.
        foreach(var p in all.Where(x=>x.file.EndsWith(".exe",StringComparison.OrdinalIgnoreCase))) {
            TrackFlClash(p.pid,p.file);
            if(!LikelyRoot(p.file))continue;
            ProcessStart(p.pid,p.parent,ExePath(p.pid),true);
        }
        int before;
        do {
            before=actors.Count;
            foreach(var p in all.Where(x=>!actors.ContainsKey(x.pid)&&actors.ContainsKey(x.parent))) {
                try { using var a=Process.GetProcessById(p.pid); using var b=Process.GetProcessById(p.parent);
                    if (a.StartTime>=b.StartTime) ProcessStart(p.pid,p.parent,p.file,true);
                } catch { }
            }
        } while(before!=actors.Count);
    }
    bool LikelyRoot(string name) => name.Contains("claude",StringComparison.OrdinalIgnoreCase) || name.Contains("cowork",StringComparison.OrdinalIgnoreCase)
        || name.Equals("chrome-native-host.exe",StringComparison.OrdinalIgnoreCase) || name.Equals("github-mcp-server.exe",StringComparison.OrdinalIgnoreCase)
        || (pilot!=null && name.Equals(Path.GetFileName(pilot),StringComparison.OrdinalIgnoreCase));
    static int Field(TraceEvent e,string name,int fallback=0) {
        var x=e.PayloadByName(name);return x==null?fallback:unchecked((int)Convert.ToInt64(x));
    }
    void NetworkFlow(int pid, string proto, IPAddress src, int sport, IPAddress dst, int dport, int bytes)
    {
        lock(gate) {
            string local=src.ToString();
            if(!actors.TryGetValue(pid,out var actor)) {
                if(!guests.Contains(local)) return;
                actor=new Actor("guest","guest-IP-match",0);
            }
            var flow=new Flow(pid,actor.Name,actor.Kind,proto,local,sport,dst.ToString(),dport,interfaces.GetValueOrDefault(local,"unknown-interface"));
            if(!active.TryGetValue(flow,out var count) && active.Count>=8192) Flush();
            active[flow]=(count.packets+1,count.bytes+Math.Max(bytes,0));
        }
    }
    void DnsEvent(TraceEvent e)
    {
        if(e.ProviderGuid!=Dns || (int)e.ID is not (3006 or 3010))return;
        lock(gate) try {
            int pid=Field(e,"ClientPID",e.ProcessID);
            if(!actors.TryGetValue(pid,out var actor))return;
            string host=Convert.ToString(e.PayloadByName("QueryName"))??"";
            if(host.Length==0 || host.Length>254 || !seenDomains.Add(pid+"|"+e.ID+"|"+host)) return;
            Log("dns",new{pid,owner=actor.Kind,host,eventId=(int)e.ID,server=Convert.ToString(e.PayloadByName("DnsServerIpAddress")),ifIndex=Field(e,"InterfaceIndex")});
        } catch(Exception ex) when(ex is not IOException){skipped++;}
    }
    void Flush()
    {
        foreach(var (flow,counts) in active) Log("outbound",new{flow,events=counts.packets,bytes=counts.bytes});
        active.Clear();seenDomains.Clear();
    }
    void Run()
    {
        Interfaces();
        foreach(var file in Directory.EnumerateFiles(folder,"traffic-*.jsonl*"))
            if(File.GetLastWriteTimeUtc(file)<DateTime.UtcNow.AddDays(-7)) File.Delete(file);
        using var session=new TraceEventSession(pilot==null?"ClaudeNetworkWatch":"ClaudeNetworkWatch-Test");
        session.StopOnDispose=true;
        // Obtaining Source starts a regular session. Start the kernel session first.
        session.EnableKernelProvider(KernelTraceEventParser.Keywords.Process | KernelTraceEventParser.Keywords.NetworkTCPIP);
        session.EnableProvider(Dns,TraceEventLevel.Verbose);
        using var source=session.Source;
        var decoder=new RegisteredTraceEventParser(source);
        decoder.All += DnsEvent;
        source.AllEvents += DnsEvent;
        var kernel=source.Kernel;
        kernel.ProcessStart += e=> {
            lock(gate) {
                var name=e.ImageFileName;
                TrackFlClash(e.ProcessID,name);
                if(!PackagePath.IsMatch(name) && LikelyRoot(Path.GetFileName(name))) {
                    var full=ExePath(e.ProcessID); if(full.Length>0)name=full;
                }
                ProcessStart(e.ProcessID,e.ParentID,name);
            }
        };
        kernel.ProcessStop += e=> {lock(gate) ProcessEnd(e.ProcessID,e.ExitStatus);};
        kernel.TcpIpConnect += e=>NetworkFlow(e.ProcessID,"tcp",e.saddr,e.sport,e.daddr,e.dport,0);
        kernel.TcpIpSend += e=>NetworkFlow(e.ProcessID,"tcp",e.saddr,e.sport,e.daddr,e.dport,e.size);
        kernel.TcpIpConnectIPV6 += e=>NetworkFlow(e.ProcessID,"tcp",e.saddr,e.sport,e.daddr,e.dport,0);
        kernel.TcpIpSendIPV6 += e=>NetworkFlow(e.ProcessID,"tcp",e.saddr,e.sport,e.daddr,e.dport,e.size);
        kernel.UdpIpSend += e=>NetworkFlow(e.ProcessID,"udp",e.saddr,e.sport,e.daddr,e.dport,e.size);
        kernel.UdpIpSendIPV6 += e=>NetworkFlow(e.ProcessID,"udp",e.saddr,e.sport,e.daddr,e.dport,e.size);
        Seed();
        Log("observer-start",new{tracked=actors.Count,pilot=pilot!=null});
        int tick=0;
        using var timer=new Timer(_=>{
            lock(gate) try {
                Flush();
                if(tick++%6==0){
                    Interfaces();
                    var status=new{utc=DateTime.UtcNow,started,pid=Environment.ProcessId,tracked=actors.Count,trackedPids=actors.Keys.ToArray(),eventsLost=session.EventsLost,decodeErrors=skipped,
                        coreProcesses=CoreProcesses(),tunPresent=interfaces.ContainsValue("flclash-tun"),guestCoverage=guestStatus,identifiedGuestIPs=guests.Count};
                    var path=Path.Combine(folder,"status.json");
                    File.WriteAllText(path+".tmp",JsonSerializer.Serialize(status)); File.Move(path+".tmp",path,true);
                    if(tick%360==1) foreach(var f in Directory.EnumerateFiles(folder,"traffic-*.jsonl*"))
                        if(File.GetLastWriteTimeUtc(f)<DateTime.UtcNow.AddDays(-7)) File.Delete(f);
                }
            } catch(Exception ex){ Console.Error.WriteLine(ex.GetType().Name); }
        },null,0,2000);
        Console.CancelKeyPress+=(_,ev)=>{ev.Cancel=true;source.StopProcessing();};
        source.Process();
        lock(gate) Flush();
    }
}
