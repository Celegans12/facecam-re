// Post-script: every ARM "stmdb sp!,{...,lr}" word (0xE92D4xxx) that is already an instruction
// (or undefined) but not a function entry becomes a function entry. Functions that had swallowed
// it (switch flows, fall-through) are removed and recreated, so their bodies are recomputed.
// Complements FindArmPrologues (which skips addresses already disassembled).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.listing.*;
import java.util.*;

public class SplitAtPrologues extends GhidraScript {
    @Override
    public void run() throws Exception {
        List<Address> starts = new ArrayList<>();
        Set<Address> outers = new LinkedHashSet<>();
        for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
            if (!b.isExecute() || !b.isInitialized()) continue;
            for (Address a = b.getStart(); a.compareTo(b.getEnd()) < 0; a = a.add(4)) {
                int w = getInt(a);
                if ((w & 0xFFFF4000) != 0xE92D4000) continue;
                if (getFunctionAt(a) != null || getDataAt(a) != null) continue;
                Instruction ins = getInstructionContaining(a);
                if (ins != null && !ins.getAddress().equals(a)) continue;
                Instruction prev = getInstructionAt(a.subtract(4));
                if (prev != null && prev.getFlowType().hasFallthrough()) continue;
                Function outer = getFunctionContaining(a);
                if (outer != null) outers.add(outer.getEntryPoint());
                starts.add(a);
            }
        }
        for (Address oe : outers) { Function f = getFunctionAt(oe); if (f != null) removeFunction(f); }
        int made = 0;
        for (Address a : starts) {
            if (getInstructionAt(a) == null) disassemble(a);
            if (createFunction(a, null) != null) made++;
        }
        for (Address oe : outers) if (getFunctionAt(oe) == null) createFunction(oe, null);
        analyzeChanges(currentProgram);
        println("SplitAtPrologues: new=" + made + " recreated outers=" + outers.size()
                + " total=" + currentProgram.getFunctionManager().getFunctionCount());
    }
}
