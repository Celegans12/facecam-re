// Post-script: undo bad prologue splits. A function F of <= 8 bytes whose last instruction falls
// through into the entry of the next function G (pattern "cmp r0,#n ; stmdb sp!,{..,lr}") is one
// function: remove G and F, recreate F so its body covers G.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;

public class FixSplits extends GhidraScript {
    @Override
    public void run() throws Exception {
        int fixed = 0;
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            if (f.getBody().getNumAddresses() > 8) continue;
            Address end = f.getBody().getMaxAddress();
            Instruction last = getInstructionContaining(end);
            if (last == null || !last.getFlowType().hasFallthrough()) continue;
            Address next = last.getAddress().add(last.getLength());
            Function g = getFunctionAt(next);
            if (g == null) continue;
            Address fe = f.getEntryPoint();
            String fname = f.getName();
            removeFunction(g);
            removeFunction(f);
            Function nf = createFunction(fe, null);
            if (nf != null && !fname.startsWith("FUN_")) nf.setName(fname, ghidra.program.model.symbol.SourceType.USER_DEFINED);
            fixed++;
        }
        analyzeChanges(currentProgram);
        println("FixSplits: merged=" + fixed + " total=" + currentProgram.getFunctionManager().getFunctionCount());
    }
}
