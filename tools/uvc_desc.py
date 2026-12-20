"""Read-only: decode the UVC class-specific descriptors (VC units, XU GUIDs, VS formats/frames)
of the Elgato Facecam from libusb's cached configuration descriptor. Sends no control requests
except what libusb does to read descriptors.
Run: tools/.venv/Scripts/python.exe -I tools/uvc_desc.py [pid]
"""
import sys, struct, uuid
import usb.core, libusb_package

VC = {1:'HEADER',2:'INPUT_TERMINAL',3:'OUTPUT_TERMINAL',4:'SELECTOR_UNIT',5:'PROCESSING_UNIT',6:'EXTENSION_UNIT',7:'ENCODING_UNIT'}
VS = {1:'INPUT_HEADER',2:'OUTPUT_HEADER',3:'STILL_IMAGE_FRAME',4:'FORMAT_UNCOMPRESSED',5:'FRAME_UNCOMPRESSED',6:'FORMAT_MJPEG',7:'FRAME_MJPEG',
      0xd:'COLORFORMAT',0x10:'FORMAT_FRAME_BASED',0x11:'FRAME_FRAME_BASED'}
CT_BITS = ['ScanMode','AEMode','AEPriority','ExposureAbs','ExposureRel','FocusAbs','FocusRel','IrisAbs','IrisRel','ZoomAbs','ZoomRel',
           'PanTiltAbs','PanTiltRel','RollAbs','RollRel','r15','r16','FocusAuto','Privacy','FocusSimple','Window','ROI']
PU_BITS = ['Brightness','Contrast','Hue','Saturation','Sharpness','Gamma','WBTemp','WBComponent','BacklightComp','Gain','PowerLineFreq',
           'HueAuto','WBTempAuto','WBCompAuto','DigitalMult','DigitalMultLimit','AnalogVideoStd','AnalogLockStatus','ContrastAuto']

def bits(bm, names):
    return [names[i] if i < len(names) else f'b{i}' for i in range(len(bm)*8) if bm[i//8] >> (i%8) & 1]

def walk(raw, kind):
    i = 0
    while i + 2 < len(raw):
        ln, typ = raw[i], raw[i+1]
        d = raw[i:i+ln]; i += ln
        if typ != 0x24 or ln < 3: continue
        sub = d[2]
        if kind == 'vc':
            n = VC.get(sub, hex(sub))
            if sub == 1: print(f'  VC HEADER bcdUVC {d[4]:x}.{d[3]:02x} clock {struct.unpack_from("<I",d,7)[0]} Hz')
            elif sub == 2:
                tt = struct.unpack_from('<H', d, 4)[0]; cs = d[14]; bm = d[15:15+cs] if tt == 0x201 else b''
                print(f'  IT id {d[3]} type {tt:#06x}', 'controls:', bits(bm, CT_BITS))
            elif sub == 3: print(f'  OT id {d[3]} type {struct.unpack_from("<H",d,4)[0]:#06x} source {d[7]}')
            elif sub == 5:
                cs = d[7]; bm = d[8:8+cs]
                print(f'  PU id {d[3]} source {d[4]} maxMult {struct.unpack_from("<H",d,5)[0]} controls:', bits(bm, PU_BITS))
            elif sub == 6:
                g = uuid.UUID(bytes_le=bytes(d[4:20])); nc = d[20]; np_ = d[21]; srcs = list(d[22:22+np_])
                cs = d[22+np_]; bm = d[23+np_:23+np_+cs]
                sel = [i+1 for i in range(cs*8) if bm[i//8] >> (i%8) & 1]
                print(f'  XU id {d[3]} GUID {{{g}}} numControls {nc} sources {srcs} selectors {sel}')
            else: print(f'  VC {n}', bytes(d).hex())
        else:
            n = VS.get(sub, hex(sub))
            if sub in (4, 0x10):
                g = uuid.UUID(bytes_le=bytes(d[5:21]))
                print(f'  FORMAT idx {d[3]} {n} guid {g} fourcc {bytes(d[5:9])!r} bpp {d[21]} frames {d[4]}')
            elif sub == 6: print(f'  FORMAT idx {d[3]} MJPEG frames {d[4]}')
            elif sub in (5, 7, 0x11):
                w, h = struct.unpack_from('<HH', d, 5)
                if sub == 0x11:
                    ivals = d[21:]; nint = d[21+4-4] if False else None
                minbr, maxbr = struct.unpack_from('<II', d, 9)
                if sub in (5, 7):
                    maxbuf = struct.unpack_from('<I', d, 17)[0]; dflt = struct.unpack_from('<I', d, 21)[0]; t = d[25]
                    iv = [struct.unpack_from('<I', d, 26+4*k)[0] for k in range(t)] if t else list(struct.unpack_from('<III', d, 26))
                else:
                    dflt = struct.unpack_from('<I', d, 17)[0]; t = d[21]; maxbuf = None
                    iv = [struct.unpack_from('<I', d, 26+4*k)[0] for k in range(t)] if t else list(struct.unpack_from('<III', d, 26))
                fps = [round(1e7/x, 2) for x in iv if x]
                print(f'    FRAME idx {d[3]} {w}x{h} fps {fps} maxbuf {maxbuf} default_int {dflt}')
            elif sub == 3:
                ne = d[4]; sz = [struct.unpack_from('<HH', d, 5+4*k) for k in range(ne)]
                print(f'  STILL {sz}')
            elif sub == 1: print(f'  VS INPUT_HEADER formats {d[3]} ep {d[6]:#x} stillMethod {d[9]} trigger {d[10]}')
            elif sub == 0xd: print(f'  COLORFORMAT primaries {d[3]} transfer {d[4]} matrix {d[5]}')
            else: print(f'  VS {n}', bytes(d).hex())

def main():
    pid = int(sys.argv[1], 0) if len(sys.argv) > 1 else 0x78
    dev = usb.core.find(idVendor=0x0FD9, idProduct=pid, backend=libusb_package.get_libusb1_backend())
    if dev is None: sys.exit('not found')
    cfg = dev.get_active_configuration() if False else dev[0]
    for intf in cfg:
        print(f'IF {intf.bInterfaceNumber} alt {intf.bAlternateSetting} class {intf.bInterfaceClass:#x}/{intf.bInterfaceSubClass:#x}')
        raw = bytes(intf.extra_descriptors)
        if intf.bInterfaceClass == 0xE:
            walk(raw, 'vc' if intf.bInterfaceSubClass == 1 else 'vs')
        elif raw: print('  extra', raw.hex())
        for ep in intf:
            print(f'  EP {ep.bEndpointAddress:#x} attr {ep.bmAttributes:#x} maxp {ep.wMaxPacketSize} interval {ep.bInterval} extra {bytes(ep.extra_descriptors).hex()}')

if __name__ == '__main__':
    main()
