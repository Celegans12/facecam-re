// Pre-script for the Facecam CX3 image: adds the I-TCM section (vectors at 0x100) as its own
// block, marks the entry point and turns on the ARM aggressive instruction finder.
// Script arg 1: path to cx3_00000100.bin. Entry 0x4001FB84 (from the CY boot image).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import java.io.*;

public class Cx3Setup extends GhidraScript {
    @Override
    public void run() throws Exception {
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
        File f = new File(getScriptArgs()[0]);
        try (InputStream in = new FileInputStream(f)) {
            Memory m = currentProgram.getMemory();
            MemoryBlock b = m.createInitializedBlock("itcm", toAddr(0x100), in, f.length(), monitor, false);
            b.setRead(true); b.setWrite(true); b.setExecute(true);
        }
        for (long a : new long[]{0x4001FB84L, 0x100L}) {
            Address ad = toAddr(a);
            disassemble(ad);
            createFunction(ad, a == 0x4001FB84L ? "cx3_entry" : "itcm_start");
            currentProgram.getSymbolTable().addExternalEntryPoint(ad);
        }
        println("Cx3Setup done");
    }
}
