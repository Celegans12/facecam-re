// xu18: the ONLY XU write tool. Allowlist: selector 18 (noise reduction), value 0 or 1, nothing else.
// XU 18 SET_CUR -> CX3 writes ISP register 02.0C (RAM only, no flash; cx3-firmware.md). Use: xu18 get | xu18 set 0|1
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

static class P {
    static readonly Guid XU = new("a8e5782b-36e6-4fa1-87f8-83e32b323124");
    static readonly Guid DEVSPEC = new("941c7ac0-c559-11d0-8a2b-00a0c9255ac1");
    const int SEL = 18;
    [ComImport, Guid("29840822-5B84-11D0-BD3B-00A0C911CE86"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ICreateDevEnum { [PreserveSig] int CreateClassEnumerator([In] ref Guid c, out IEnumMoniker e, int f); }
    [ComImport, Guid("28F54685-06FD-11D2-B27A-00A0C9223196"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IKsControl { [PreserveSig] int KsProperty(IntPtr p, int pl, IntPtr d, int dl, out int r);
        [PreserveSig] int KsMethod(IntPtr m, int ml, IntPtr d, int dl, out int r); [PreserveSig] int KsEvent(IntPtr e, int el, IntPtr d, int dl, out int r); }
    [ComImport, Guid("720D4AC0-7533-11D0-A5D6-28DB04C10000"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IKsTopologyInfo { [PreserveSig] int a(out int n); [PreserveSig] int b(int i, out Guid g); [PreserveSig] int c(out int n);
        [PreserveSig] int d(int i, IntPtr x); [PreserveSig] int e(int i, IntPtr n, int l, out int g); [PreserveSig] int get_NumNodes(out int n);
        [PreserveSig] int get_NodeType(int i, out Guid g); [PreserveSig] int f(int i, ref Guid iid, out IntPtr o); }
    static int Main(string[] a) {
        if (a.Length < 1 || (a[0] == "set" && (a.Length < 2 || (a[1] != "0" && a[1] != "1")))) { Console.WriteLine("usage: xu18 get | xu18 set 0|1"); return 2; }
        var de = (ICreateDevEnum)Activator.CreateInstance(Type.GetTypeFromCLSID(new Guid("62BE5D10-60EB-11d0-BD3B-00A0C911CE86")));
        var cat = new Guid("860BB310-5D01-11d0-BD3B-00A0C911CE86"); de.CreateClassEnumerator(ref cat, out var em, 0);
        var m = new IMoniker[1]; object f = null;
        while (em.Next(1, m, IntPtr.Zero) == 0) { m[0].GetDisplayName(null, null, out string dn);
            if (dn.IndexOf("vid_0fd9&pid_0078", StringComparison.OrdinalIgnoreCase) < 0) continue;
            var iid = new Guid("56a86895-0ad4-11ce-b03a-0020af0ba770"); m[0].BindToObject(null, null, ref iid, out f); break; }
        if (f == null) { Console.WriteLine("Facecam not found"); return 1; }
        var t = (IKsTopologyInfo)f; t.get_NumNodes(out int n); int node = -1;
        for (int i = 0; i < n; i++) { t.get_NodeType(i, out var g); if (g == XU || g == DEVSPEC) node = i; }
        uint flags = (a[0] == "set" ? 0x2u : 0x1u) | 0x10000000u;
        var p = Marshal.AllocHGlobal(32); Marshal.Copy(XU.ToByteArray(), 0, p, 16);
        Marshal.WriteInt32(p, 16, SEL); Marshal.WriteInt32(p, 20, (int)flags); Marshal.WriteInt32(p, 24, node); Marshal.WriteInt32(p, 28, 0);
        var d = Marshal.AllocHGlobal(1); Marshal.WriteByte(d, a[0] == "set" ? byte.Parse(a[1]) : (byte)0);
        int hr = ((IKsControl)f).KsProperty(p, 32, d, 1, out int got);
        Console.WriteLine($"XU 18 {a[0]} hr 0x{hr:X8} value {Marshal.ReadByte(d)}");
        return hr == 0 ? 0 : 1;
    }
}
