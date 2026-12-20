// Post-script: create functions at every ARM "stmdb sp!,{...,lr}" (0xE92D4xxx) word in executable
// blocks that is not yet inside a function, then re-run auto-analysis. Helps on raw FX3/CX3 images.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.listing.*;

public class FindArmPrologues extends GhidraScript {
    @Override
    public void run() throws Exception {
        int made = 0;
        for (int pass = 0; pass < 3; pass++) {
            int before = made;
            for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
                if (!b.isExecute() || !b.isInitialized()) continue;
                Address a = b.getStart();
                while (a.compareTo(b.getEnd()) < 0) {
                    int w = getInt(a);
                    if ((w & 0xFFFF4000) == 0xE92D4000
                            && getFunctionContaining(a) == null && getInstructionAt(a) == null
                            && getDataAt(a) == null) {
                        if (disassemble(a) && createFunction(a, null) != null) made++;
                    }
                    a = a.add(4);
                }
            }
            analyzeChanges(currentProgram);
            println("pass " + pass + ": +" + (made - before));
            if (made == before) break;
        }
        println("FindArmPrologues created " + made + " functions; total " + currentProgram.getFunctionManager().getFunctionCount());
    }
}
