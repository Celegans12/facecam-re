// Diagnostic: for each address arg (hex), print the function, listing instructions around it,
// references to it, and the decompiler error of the containing function.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;

public class IspDiag extends GhidraScript {
    @Override
    public void run() throws Exception {
        DecompInterface d = new DecompInterface();
        d.openProgram(currentProgram);
        for (String s : getScriptArgs()) {
            Address a = toAddr(Long.parseLong(s, 16));
            Function f = getFunctionContaining(a);
            println("== " + a + " in " + (f == null ? "none" : f.getName() + "@" + f.getEntryPoint()));
            Instruction i = getInstructionContaining(a);
            println("  insn containing: " + (i == null ? "null" : i.getAddress() + " " + i));
            for (long o = -4; o <= 4; o += 2) {
                Address b = a.add(o);
                Instruction j = getInstructionAt(b);
                Data dd = getDataAt(b);
                println("   " + b + " insn=" + j + " data=" + dd);
                for (Reference r : getReferencesTo(b)) println("     ref from " + r.getFromAddress() + " " + r.getReferenceType());
            }
            if (f != null) {
                DecompileResults r = d.decompileFunction(f, 60, monitor);
                println("  decomp ok=" + r.decompileCompleted() + " err=" + r.getErrorMessage());
            }
        }
    }
}
