// stilltest: list the Facecam's photo (still) stream formats via Windows MediaCapture and take one photo per format.
// Normal camera use only (UVC still probe/commit/trigger); no vendor requests. Photos go to <outdir> (not git).
using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using Windows.Devices.Enumeration;
using Windows.Media.Capture;
using Windows.Media.MediaProperties;
using Windows.Storage.Streams;

class P {
    static async Task<int> Main(string[] args) {
        string outDir = args.Length > 0 ? args[0] : ".";
        Directory.CreateDirectory(outDir);
        var devs = await DeviceInformation.FindAllAsync(DeviceClass.VideoCapture);
        var dev = devs.FirstOrDefault(d => d.Id.IndexOf("vid_0fd9&pid_0078", StringComparison.OrdinalIgnoreCase) >= 0);
        if (dev == null) { Console.WriteLine("Facecam not found"); return 1; }
        var mc = new MediaCapture();
        await mc.InitializeAsync(new MediaCaptureInitializationSettings {
            VideoDeviceId = dev.Id, StreamingCaptureMode = StreamingCaptureMode.Video,
            PhotoCaptureSource = args.Length > 1 && args[1] == "auto" ? PhotoCaptureSource.Auto : PhotoCaptureSource.Photo, MemoryPreference = MediaCaptureMemoryPreference.Cpu });
        var vdc = mc.VideoDeviceController;
        Console.WriteLine($"photo-independent stream: {mc.MediaCaptureSettings.ConcurrentRecordAndPhotoSupported} concurrent; source {mc.MediaCaptureSettings.PhotoCaptureSource}");
        var photo = vdc.GetAvailableMediaStreamProperties(MediaStreamType.Photo).OfType<ImageEncodingProperties>().ToList();
        var photoV = vdc.GetAvailableMediaStreamProperties(MediaStreamType.Photo).OfType<VideoEncodingProperties>().ToList();
        Console.WriteLine($"photo stream formats: {photo.Count} image, {photoV.Count} video-typed");
        foreach (var p in photo) Console.WriteLine($"  image {p.Subtype} {p.Width}x{p.Height}");
        foreach (var p in photoV) Console.WriteLine($"  video-typed {p.Subtype} {p.Width}x{p.Height}");
        var targets = photo.Cast<IMediaEncodingProperties>().Concat(photoV).ToList();
        int i = 0;
        foreach (var t in targets) {
            try {
                await vdc.SetMediaStreamPropertiesAsync(MediaStreamType.Photo, t);
                var sw = Stopwatch.StartNew();
                using var ras = new InMemoryRandomAccessStream();
                await mc.CapturePhotoToStreamAsync(ImageEncodingProperties.CreateJpeg(), ras);
                sw.Stop();
                var bytes = new byte[ras.Size];
                using (var dr = new DataReader(ras.GetInputStreamAt(0))) { await dr.LoadAsync((uint)ras.Size); dr.ReadBytes(bytes); }
                var (w, h) = JpegSize(bytes);
                string name = Path.Combine(outDir, $"still_{i++}_{(t as ImageEncodingProperties)?.Width ?? (t as VideoEncodingProperties)?.Width}.jpg");
                File.WriteAllBytes(name, bytes);
                Console.WriteLine($"  -> requested {Desc(t)}: got JPEG {w}x{h}, {bytes.Length} B, {sw.ElapsedMilliseconds} ms");
            } catch (Exception e) { Console.WriteLine($"  -> {Desc(t)}: FAILED {e.GetType().Name} 0x{e.HResult:X8} {e.Message.Split('\n')[0]}"); }
        }
        mc.Dispose();
        return 0;
    }
    static string Desc(IMediaEncodingProperties t) => t is ImageEncodingProperties a ? $"{a.Subtype} {a.Width}x{a.Height}" : t is VideoEncodingProperties v ? $"{v.Subtype} {v.Width}x{v.Height}" : t.Subtype;
    static (int, int) JpegSize(byte[] b) {   // read SOF0/SOF2 dimensions
        for (int i = 2; i + 9 < b.Length;) {
            if (b[i] != 0xFF) { i++; continue; }
            byte m = b[i + 1]; int len = (b[i + 2] << 8) | b[i + 3];
            if (m >= 0xC0 && m <= 0xC3) return ((b[i + 7] << 8) | b[i + 8], (b[i + 5] << 8) | b[i + 6]);
            i += 2 + len;
        }
        return (0, 0);
    }
}
