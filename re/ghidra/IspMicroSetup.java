// Pre-script for the ISP "micro boot" (first 16 KB of the ISP blob, flash 0x60100).
// Import work/isp/microboot_01000100.bin with BinaryLoader at 0x01000100, ARM:BE:32:v5t.
// The CX3 writes it to ISP memory 0x01000100 (I2C memory-write, FUN_40011cf8). Its RVCT region table
// (0x010002F0) copies 0x359C bytes from 0x01000320 to 0x00000000 (ITCM), 0x84 bytes 0x010038BC -> 0x4200,
// zero-fills 0x310 bytes at 0x4284; then branches to 0x50 (ITCM).
// Script arg 1: path to work/isp/isp_blob.bin.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import java.io.*;
import java.nio.file.*;

public class IspMicroSetup extends GhidraScript {
    @Override
    public void run() throws Exception {
        byte[] blob = Files.readAllBytes(Paths.get(getScriptArgs()[0]));
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
        Memory m = currentProgram.getMemory();
        for (MemoryBlock b : m.getBlocks()) { b.setRead(true); b.setWrite(true); b.setExecute(true); }
        byte[] itcm = new byte[0x8000];
        System.arraycopy(blob, 0x220, itcm, 0, 0x359C);
        System.arraycopy(blob, 0x37BC, itcm, 0x4200, 0x84);
        MemoryBlock it = m.createInitializedBlock("itcm", toAddr(0), new ByteArrayInputStream(itcm), 0x8000, monitor, false);
        it.setRead(true); it.setWrite(true); it.setExecute(true);
        for (long a : new long[]{0x01000104L, 0x50L, 0x0L}) {
            Address ad = toAddr(a);
            disassemble(ad);
            createFunction(ad, a == 0x01000104L ? "micro_entry" : (a == 0x50L ? "micro_main" : "micro_vectors"));
        }
        println("IspMicroSetup done");
    }
}
