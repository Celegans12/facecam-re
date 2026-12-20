// Post-script: make Thumb switch statements of the RVCT helper __ARM_common_switch8 decompile.
// 1) attach Ghidra's ARM callfixup "switch8_r3" to every function named __ARM_common_switch8;
// 2) for each call to it: parse the inline byte table (count N at the return address, N+1 entries,
//    target = table_start + 2*entry), disassemble the targets as Thumb and add jump references;
// 3) re-run analysis so the targets end up in the caller's body.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.math.BigInteger;
import java.util.*;

public class IspSwitchFix extends GhidraScript {
    @Override
    public void run() throws Exception {
        var tmode = currentProgram.getRegister("TMode");
        int sites = 0, targets = 0;
        // the decompiler only reads jump tables from non-writable memory
        currentProgram.getMemory().getBlock(toAddr(0x27C00000L)).setWrite(false);
        List<Function> helpers = new ArrayList<>();
        for (Function f : currentProgram.getFunctionManager().getFunctions(true))
            if (f.getName().equals("__ARM_common_switch8")) { f.setCallFixup("switch8_r3"); f.setNoReturn(false); helpers.add(f); }
        Set<Function> callers = new HashSet<>();
        for (Function h : helpers) {
            for (Reference r : getReferencesTo(h.getEntryPoint())) {
                if (!r.getReferenceType().isCall()) continue;
                Instruction call = getInstructionAt(r.getFromAddress());
                if (call == null) continue;
                Address tbl = call.getMaxAddress().add(1);   // table starts right after the BL/BLX
                int n = getByte(tbl) & 0xFF;
                sites++;
                // the bytes after the call are data, not code
                clearListing(tbl, tbl.add(n + 1));
                for (int i = 0; i <= n; i++) {
                    int e = getByte(tbl.add(1 + i)) & 0xFF;
                    // lr = tbl|1; helper returns to (lr + 2*e) & ~1 = tbl + 2*e
                    Address t = toAddr((tbl.getOffset() + 1 + 2L * e) & ~1L);
                    try { currentProgram.getProgramContext().setValue(tmode, t, t, BigInteger.ONE); } catch (Exception ex) { }
                    disassemble(t);
                    call.addOperandReference(0, t, RefType.COMPUTED_JUMP, SourceType.ANALYSIS);
                    targets++;
                }
                try { createData(tbl, new ghidra.program.model.data.ArrayDataType(ghidra.program.model.data.ByteDataType.dataType, n + 2, 1)); } catch (Exception ex) { }
                Function c = getFunctionContaining(call.getAddress());
                if (c != null) callers.add(c);
            }
        }
        analyzeChanges(currentProgram);
        for (Function c : callers) {
            try { ghidra.app.cmd.function.CreateFunctionCmd.fixupFunctionBody(currentProgram, c, monitor); } catch (Exception ex) { }
        }
        println("IspSwitchFix: helpers=" + helpers.size() + " call sites=" + sites + " targets=" + targets + " callers=" + callers.size());
    }
}
