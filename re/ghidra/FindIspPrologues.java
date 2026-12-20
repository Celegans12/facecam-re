// Post-script for the big-endian ISP images: create functions at ARM "stmdb sp!,{..,lr}" (0xE92D4xxx,
// 4-aligned) and Thumb "push {..,lr}" (0xB5xx, 2-aligned) not yet covered, then re-run analysis.
// Thumb candidates get TMode=1. A Thumb candidate is accepted only if Ghidra can disassemble at least
// 4 instructions from it without hitting existing code/data.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.lang.*;
import java.math.BigInteger;

public class FindIspPrologues extends GhidraScript {
    boolean free(Address a) {
        return getFunctionContaining(a) == null && getInstructionContaining(a) == null && getDataContaining(a) == null;
    }
    @Override
    public void run() throws Exception {
        Register tmode = currentProgram.getRegister("TMode");
        int made = 0;
        for (int pass = 0; pass < 4; pass++) {
            int before = made;
            for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
                if (!b.isExecute() || !b.isInitialized()) continue;
                Address a = b.getStart();
                while (a.compareTo(b.getEnd()) < 0) {
                    if (monitor.isCancelled()) return;
                    long off = a.getOffset();
                    short h = getShort(a);
                    boolean arm = (off & 3) == 0 && (getInt(a) & 0xFFFF4000) == 0xE92D4000;
                    boolean thumb = !arm && (h & 0xFF00) == 0xB500 && (h & 0xFF) != 0;
                    if ((arm || thumb) && free(a)) {
                        try {
                            currentProgram.getProgramContext().setValue(tmode, a, a, BigInteger.valueOf(thumb ? 1 : 0));
                        } catch (Exception e) { }
                        if (disassemble(a)) {
                            Instruction i = getInstructionAt(a);
                            int cnt = 0;
                            while (i != null && cnt < 4) { cnt++; i = i.getNext(); }
                            if (cnt >= 4 && createFunction(a, null) != null) made++;
                        }
                    }
                    a = a.add(2);
                }
            }
            analyzeChanges(currentProgram);
            println("pass " + pass + ": +" + (made - before));
            if (made == before) break;
        }
        println("FindIspPrologues created " + made + " functions; total " + currentProgram.getFunctionManager().getFunctionCount());
    }
}
