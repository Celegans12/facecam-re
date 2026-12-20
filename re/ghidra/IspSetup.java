// Pre-script for the Facecam ISP main firmware ("2M", Fujitsu Milbeaut, ARM946E-S big-endian BE32).
// Import work/isp/main_27c00000.bin (blob 0x4000..0xD5000) with BinaryLoader at 0x27C00000, ARM:BE:32:v5t.
// Script arg 1: path to work/isp/isp_blob.bin (whole ISP blob, flash 0x60100).
// Adds the scatter-load execution regions from the RVCT region table at 0x27CB7708 (blob 0xBB708):
//   0x27CC4574 -> 0x27D00000 len 0xC2C0 (RW), 0x27CD0834 -> 0x01000000 len 0xC,
//   0x27CD0840 -> 0x00000000 len 0x298 (vectors), 0x27CD0AD8 -> 0x00004000 len 0x3CC, ZI 0x27CC4574 len 0x17C7C.
// Also maps the mode table (blob 0x200000 -> 0x27DFC000, sent by the CX3 together with the image).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.lang.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.math.BigInteger;
import java.nio.file.*;

public class IspSetup extends GhidraScript {
    byte[] blob;
    long blobOff(long addr) { return addr - 0x27C00000L + 0x4000L; }

    void block(String name, long start, long len, long srcBlob, boolean exec) throws Exception {
        Memory m = currentProgram.getMemory();
        byte[] data = new byte[(int) len];
        if (srcBlob >= 0) {
            int n = (int) Math.max(0, Math.min(len, blob.length - srcBlob));
            System.arraycopy(blob, (int) srcBlob, data, 0, n);
        }
        MemoryBlock b = m.createInitializedBlock(name, toAddr(start), new ByteArrayInputStream(data), len, monitor, false);
        b.setRead(true); b.setWrite(true); b.setExecute(exec);
    }

    @Override
    public void run() throws Exception {
        blob = Files.readAllBytes(Paths.get(getScriptArgs()[0]));
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
        Memory m = currentProgram.getMemory();
        // RO block came from the loader; mark it RWX, then split off the RW/ZI load data at 0x27CC4574
        for (MemoryBlock b : m.getBlocks()) { b.setRead(true); b.setWrite(true); b.setExecute(true); }
        m.split(m.getBlock(toAddr(0x27C00000L)), toAddr(0x27CC4574L));
        MemoryBlock tail = m.getBlock(toAddr(0x27CC4574L));
        tail.setName("rwload"); tail.setExecute(false);
        m.getBlock(toAddr(0x27C00000L)).setWrite(false);   // code/const: lets the decompiler read jump tables
        // ITCM 0x0..0x8000: vectors (0x298) + region at 0x4000 (0x3CC)
        byte[] itcm = new byte[0x8000];
        System.arraycopy(blob, (int) blobOff(0x27CD0840L), itcm, 0, 0x298);
        long s = blobOff(0x27CD0AD8L);
        int n = (int) Math.max(0, Math.min(0x3CC, blob.length - s));
        System.arraycopy(blob, (int) s, itcm, 0x4000, n);
        MemoryBlock it = m.createInitializedBlock("itcm", toAddr(0), new ByteArrayInputStream(itcm), 0x8000, monitor, false);
        it.setRead(true); it.setWrite(true); it.setExecute(true);
        // DTCM-ish 0x01000000 (0xC bytes initialised)
        byte[] dt = new byte[0x8000];
        System.arraycopy(blob, (int) blobOff(0x27CD0834L), dt, 0, 0xC);
        MemoryBlock d = m.createInitializedBlock("tcm01", toAddr(0x01000000L), new ByteArrayInputStream(dt), 0x8000, monitor, false);
        d.setRead(true); d.setWrite(true); d.setExecute(true);
        // RW data at 0x27D00000
        block("rw", 0x27D00000L, 0xC2C0, blobOff(0x27CC4574L), true);
        // heap / work RAM up to mode table
        MemoryBlock r = m.createUninitializedBlock("ram", toAddr(0x27D0C2C0L), 0x27DFC000L - 0x27D0C2C0L, false);
        r.setRead(true); r.setWrite(true);
        block("modetbl", 0x27DFC000L, 0x3400, 0x200000L, false);
        // RVCT Thumb switch helper: Ghidra's ARM cspec has a callfixup for this exact name
        for (long sw : new long[]{0x27C7686CL, 0x27D08F78L}) {
            Address a = toAddr(sw);
            currentProgram.getProgramContext().setValue(currentProgram.getRegister("TMode"), a, a, BigInteger.ZERO);
            disassemble(a);
            createFunction(a, "__ARM_common_switch8");
        }
        Address entry = toAddr(0x27C00040L);
        disassemble(entry);
        createFunction(entry, "isp_reset_entry");
        currentProgram.getSymbolTable().addExternalEntryPoint(entry);
        // vectors at 0: ARM "ldr pc,[pc,#x]"
        for (int i = 0; i < 8; i++) disassemble(toAddr(i * 4));
        println("IspSetup done");
    }
}
