// Post-script for the ISP main image: create functions at code pointers found in data.
// Odd words in [0x27C00000, 0x27CC4574) -> Thumb function at word-1; even words that hit an ARM
// "stmdb sp!,{..,lr}" -> ARM function. Run before FindIspPrologues.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.listing.*;
import java.math.BigInteger;

public class IspPointers extends GhidraScript {
    static final long LO = 0x27C00000L, HI = 0x27CC4574L;
    @Override
    public void run() throws Exception {
        var tmode = currentProgram.getRegister("TMode");
        Memory m = currentProgram.getMemory();
        int made = 0;
        for (MemoryBlock b : m.getBlocks()) {
            if (!b.isInitialized()) continue;
            for (Address a = b.getStart(); a.compareTo(b.getEnd().subtract(3)) < 0; a = a.add(4)) {
                if (getInstructionContaining(a) != null) continue;
                long w = getInt(a) & 0xFFFFFFFFL;
                if (w < LO || w >= HI) continue;
                boolean thumb = (w & 1) == 1;
                Address t = toAddr(w & ~1L);
                if (getFunctionAt(t) != null || getInstructionContaining(t) != null) continue;
                if (!thumb && ((w & 3) != 0 || (getInt(t) & 0xFFFF4000) != 0xE92D4000)) continue;
                if (thumb) {
                    short h = getShort(t);
                    // accept push{..,lr}, or short leaf-ish starts; reject 0x0000/0xFFFF
                    if (h == 0 || h == (short) 0xFFFF) continue;
                }
                try { currentProgram.getProgramContext().setValue(tmode, t, t, BigInteger.valueOf(thumb ? 1 : 0)); } catch (Exception e) { }
                if (disassemble(t) && createFunction(t, null) != null) made++;
            }
        }
        analyzeChanges(currentProgram);
        println("IspPointers created " + made + " functions; total " + currentProgram.getFunctionManager().getFunctionCount());
    }
}
