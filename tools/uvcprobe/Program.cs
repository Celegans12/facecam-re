// uvcprobe: READ-ONLY UVC control reader for the Elgato Facecam via DirectShow.
// Only GET operations: IAMVideoProcAmp/IAMCameraControl GetRange+Get, and IKsControl
// KSPROPERTY_TYPE_GET / BASICSUPPORT on extension-unit nodes. There is no code path that sets anything.
// Usage: uvcprobe std            -> standard PU/CT controls
//        uvcprobe xu <sel,...>   -> XU GET_LEN/GET_CUR (+basic support) for listed selectors
using System;
using System.Linq;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

static class P {
    static readonly Guid CLSID_SystemDeviceEnum = new("62BE5D10-60EB-11d0-BD3B-00A0C911CE86");
    static readonly Guid CLSID_VideoInputDeviceCategory = new("860BB310-5D01-11d0-BD3B-00A0C911CE86");
    static readonly Guid XU_GUID = new("a8e5782b-36e6-4fa1-87f8-83e32b323124");
    const uint KSPROPERTY_TYPE_GET = 0x1, KSPROPERTY_TYPE_BASICSUPPORT = 0x200, KSPROPERTY_TYPE_TOPOLOGY = 0x10000000;

    [ComImport, Guid("29840822-5B84-11D0-BD3B-00A0C911CE86"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface ICreateDevEnum { [PreserveSig] int CreateClassEnumerator([In] ref Guid cls, out IEnumMoniker e, int flags); }
    [ComImport, Guid("C6E13360-30AC-11d0-A18C-00A0C9118956"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAMVideoProcAmp {
        [PreserveSig] int GetRange(int p, out int min, out int max, out int step, out int def, out int flags);
        [PreserveSig] int Set(int p, int v, int flags);
        [PreserveSig] int Get(int p, out int v, out int flags);
    }
    [ComImport, Guid("C6E13370-30AC-11d0-A18C-00A0C9118956"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAMCameraControl {
        [PreserveSig] int GetRange(int p, out int min, out int max, out int step, out int def, out int flags);
        [PreserveSig] int Set(int p, int v, int flags);
        [PreserveSig] int Get(int p, out int v, out int flags);
    }
    [ComImport, Guid("28F54685-06FD-11D2-B27A-00A0C9223196"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IKsControl {
        [PreserveSig] int KsProperty(IntPtr prop, int propLen, IntPtr data, int dataLen, out int ret);
        [PreserveSig] int KsMethod(IntPtr m, int ml, IntPtr d, int dl, out int r);
        [PreserveSig] int KsEvent(IntPtr e, int el, IntPtr d, int dl, out int r);
    }
    [ComImport, Guid("720D4AC0-7533-11D0-A5D6-28DB04C10000"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IKsTopologyInfo {
        [PreserveSig] int get_NumCategories(out int n);
        [PreserveSig] int get_Category(int i, out Guid g);
        [PreserveSig] int get_NumConnections(out int n);
        [PreserveSig] int get_ConnectionInfo(int i, IntPtr c);
        [PreserveSig] int get_NodeName(int i, IntPtr name, int len, out int got);
        [PreserveSig] int get_NumNodes(out int n);
        [PreserveSig] int get_NodeType(int i, out Guid g);
        [PreserveSig] int CreateNodeInstance(int i, ref Guid iid, out IntPtr o);
    }

    static object OpenFacecam() {
        var t = Type.GetTypeFromCLSID(CLSID_SystemDeviceEnum);
        var de = (ICreateDevEnum)Activator.CreateInstance(t);
        var cat = CLSID_VideoInputDeviceCategory;
        if (de.CreateClassEnumerator(ref cat, out var em, 0) != 0 || em == null) throw new Exception("no video devices");
        var m = new IMoniker[1];
        while (em.Next(1, m, IntPtr.Zero) == 0) {
            m[0].GetDisplayName(null, null, out string dn);
            if (dn.IndexOf("vid_0fd9&pid_0078", StringComparison.OrdinalIgnoreCase) < 0) continue;
            Guid iid = new("56a86895-0ad4-11ce-b03a-0020af0ba770"); // IBaseFilter
            m[0].BindToObject(null, null, ref iid, out object f);
            Console.WriteLine("device: " + dn.Split('#').Take(3).Aggregate((a, b) => a + "#" + b).Split('&').Take(2).Aggregate((a,b)=>a+"&"+b));
            return f;
        }
        throw new Exception("Facecam 0FD9:0078 not found");
    }

    static void Std(object f) {
        string[] pa = { "Brightness","Contrast","Hue","Saturation","Sharpness","Gamma","ColorEnable","WhiteBalance","BacklightComp","Gain","PowerlineFreq(10)" };
        string[] ca = { "Pan","Tilt","Roll","Zoom","Exposure","Iris","Focus" };
        var a = (IAMVideoProcAmp)f; var c = (IAMCameraControl)f;
        for (int i = 0; i <= 10; i++) { int r = a.GetRange(i, out var mn, out var mx, out var st, out var df, out var fl);
            if (r != 0) { Console.WriteLine($"PU {pa[i]} hr 0x{r:X8}"); continue; } a.Get(i, out var v, out var vf);
            Console.WriteLine($"PU {pa[i],-18} cur {v,6} (flags {vf}) min {mn} max {mx} step {st} def {df} caps {fl}"); }
        for (int i = 0; i <= 6; i++) { int r = c.GetRange(i, out var mn, out var mx, out var st, out var df, out var fl);
            if (r != 0) { Console.WriteLine($"CT {ca[i]} hr 0x{r:X8}"); continue; } c.Get(i, out var v, out var vf);
            Console.WriteLine($"CT {ca[i],-18} cur {v,6} (flags {vf}) min {mn} max {mx} step {st} def {df} caps {fl}"); }
    }

    // KSP_NODE: KSPROPERTY{Guid Set; uint Id; uint Flags} + uint NodeId + uint Reserved = 32 bytes
    static IntPtr Prop(int node, int sel, uint flags) {
        var p = Marshal.AllocHGlobal(32); var g = XU_GUID.ToByteArray();
        Marshal.Copy(g, 0, p, 16); Marshal.WriteInt32(p, 16, sel); Marshal.WriteInt32(p, 20, (int)flags);
        Marshal.WriteInt32(p, 24, node); Marshal.WriteInt32(p, 28, 0); return p;
    }

    static void Xu(object f, int[] sels) {
        var topo = (IKsTopologyInfo)f; var ks = (IKsControl)f;
        topo.get_NumNodes(out int n); int node = -1;
        for (int i = 0; i < n; i++) { topo.get_NodeType(i, out var g); Console.WriteLine($"node {i} type {g}"); if (g == XU_GUID || g == new Guid("941c7ac0-c559-11d0-8a2b-00a0c9255ac1")) node = i; }
        if (node < 0) throw new Exception("XU node not found");
        Console.WriteLine($"XU node {node}");
        foreach (int s in sels) {
            var p = Prop(node, s, KSPROPERTY_TYPE_GET | KSPROPERTY_TYPE_TOPOLOGY);
            int hr = ks.KsProperty(p, 32, IntPtr.Zero, 0, out int need);   // size query (= GET_LEN)
            var buf = Marshal.AllocHGlobal(Math.Max(need, 64)); int got = 0;
            if (need > 0) hr = ks.KsProperty(p, 32, buf, need, out got);       // GET_CUR
            else foreach (int tryLen in new[] { 1, 2, 4, 8, 41 }) {             // driver gives no size: try lengths
                hr = ks.KsProperty(p, 32, buf, tryLen, out got); need = tryLen;
                if (hr == 0) break; }
            var b = new byte[got]; if (got > 0) Marshal.Copy(buf, b, 0, got);
            Console.WriteLine($"XU sel {s,2}: len {need} hr 0x{hr:X8} cur {BitConverter.ToString(b)}");
            var pb = Prop(node, s, KSPROPERTY_TYPE_BASICSUPPORT | KSPROPERTY_TYPE_TOPOLOGY);
            var bs = Marshal.AllocHGlobal(256); int hr2 = ks.KsProperty(pb, 32, bs, 256, out int got2);
            var bb = new byte[Math.Max(0, got2)]; if (got2 > 0) Marshal.Copy(bs, bb, 0, got2);
            Console.WriteLine($"        basicsupport hr 0x{hr2:X8} ({got2} B) {BitConverter.ToString(bb)}");
            Marshal.FreeHGlobal(p); Marshal.FreeHGlobal(pb); Marshal.FreeHGlobal(buf); Marshal.FreeHGlobal(bs);
        }
    }

    [STAThread]
    static int Main(string[] args) {
        var f = OpenFacecam();
        if (args.Length > 0 && args[0] == "std") Std(f);
        else if (args.Length > 1 && args[0] == "xu") Xu(f, args[1].Split(',').Select(int.Parse).ToArray());
        else if (args.Length > 0 && args[0] == "nodes") Xu(f, new int[0]);
        else Console.WriteLine("usage: uvcprobe std | nodes | xu 8,18");
        Marshal.ReleaseComObject(f); return 0;
    }
}
