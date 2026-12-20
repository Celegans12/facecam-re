// Post-script (round 2, after IspSwitchFix2): give every __ARM_common_switch8 call site an explicit
// decompiler jump-table override (as Ghidra's SwitchOverride.java does) built from the inline byte
// table: count N at the return address, N+1 entries, target = table + 2*entry (Thumb).
// With the override the decompiler no longer has to recover the table itself and emits real switches.
//@category Facecam
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.pcode.JumpTable;
import ghidra.program.model.symbol.*;
import java.math.BigInteger;
import java.util.*;

public class IspSwitchOverride extends GhidraScript {
    @Override
    public void run() throws Exception {
        var tmode = currentProgram.getRegister("TMode");
        int sites = 0, written = 0, nofunc = 0;
        List<Function> helpers = new ArrayList<>();
        for (Function f : currentProgram.getFunctionManager().getFunctions(true))
            if (f.getName().equals("__ARM_common_switch8")) helpers.add(f);
        for (Function h : helpers) {
            for (Reference r : getReferencesTo(h.getEntryPoint())) {
                if (!r.getReferenceType().isCall()) continue;
                Instruction call = getInstructionAt(r.getFromAddress());
                if (call == null) continue;
                sites++;
                Address tbl = call.getMaxAddress().add(1);
                int n = getByte(tbl) & 0xFF;
                LinkedHashSet<Address> dests = new LinkedHashSet<>();
                for (int i = 0; i <= n; i++) {
                    int e = getByte(tbl.add(1 + i)) & 0xFF;
                    Address t = toAddr(tbl.getOffset() + 2L * e);
                    if (getInstructionAt(t) == null) {
                        try { currentProgram.getProgramContext().setValue(tmode, t, t, BigInteger.ONE); } catch (Exception ex) { }
                        disassemble(t);
                    }
                    dests.add(t);
                    call.addOperandReference(0, t, RefType.COMPUTED_JUMP, SourceType.USER_DEFINED);
                }
                Function f = getFunctionContaining(call.getAddress());
                if (f == null) { nofunc++; continue; }
                JumpTable jt = new JumpTable(call.getAddress(), new ArrayList<>(dests), true, 0);
                jt.writeOverride(f);
                try { CreateFunctionCmd.fixupFunctionBody(currentProgram, f, monitor); } catch (Exception ex) { }
                written++;
            }
        }
        println("IspSwitchOverride: sites=" + sites + " overrides=" + written + " outside-function=" + nofunc);
    }
}
