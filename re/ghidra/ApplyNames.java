// Apply re/cx3_names.tsv (address, name, kind func|label, evidence) to the CX3 program:
// creates missing functions (splitting a containing function if needed), renames them,
// adds labels for data, puts the evidence in a plate comment. Script arg 1: TSV path.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.nio.file.*;
import java.util.*;

public class ApplyNames extends GhidraScript {
    @Override
    public void run() throws Exception {
        List<String> lines = Files.readAllLines(Paths.get(getScriptArgs()[0]));
        int created = 0, renamed = 0, labels = 0, failed = 0;
        List<Address> redo = new ArrayList<>();
        for (int pass = 0; pass < 2; pass++) {
        if (pass == 1) { created = renamed = labels = failed = 0; }
        for (String ln : lines.subList(1, lines.size())) {
            String[] c = ln.split("\t", -1);
            if (c.length < 3) continue;
            Address a = toAddr(Long.parseLong(c[0], 16));
            String name = c[1], kind = c[2], ev = c.length > 3 ? c[3] : "";
            if (currentProgram.getMemory().getBlock(a) == null) { failed++; continue; }
            try {
                if (kind.equals("merge")) {
                    // split piece: fold it back into the function that falls through into it
                    Function g = getFunctionAt(a);
                    Function p = getFunctionContaining(a.subtract(4));
                    if (g != null && p != null && p != g) {
                        Address pe = p.getEntryPoint(); String pn = p.getName();
                        removeFunction(g); removeFunction(p);
                        Function np = createFunction(pe, null);
                        if (np != null && !pn.startsWith("FUN_")) np.setName(pn, SourceType.USER_DEFINED);
                    }
                    if (getFunctionContaining(a) == null) {
                        Function nf = createFunction(a, name);   // could not merge: keep as own function
                        if (nf != null) nf.setComment(ev);
                    } else renamed++;
                    continue;
                }
                if (kind.equals("func")) {
                    Function f = getFunctionAt(a);
                    if (f == null) {
                        Function outer = getFunctionContaining(a);
                        if (outer != null) {
                            Address oe = outer.getEntryPoint();
                            removeFunction(outer);
                            redo.add(oe);
                        }
                        if (getInstructionAt(a) == null) {
                            clearListing(a, a.add(3));
                            disassemble(a);
                        }
                        // true entry a few instructions before a Ghidra entry (cmp/ldr before push)
                        for (int d = 4; d <= 12; d += 4) {
                            Function g = getFunctionAt(a.add(d));
                            if (g != null && g.getName().startsWith("FUN_")) removeFunction(g);
                        }
                        f = createFunction(a, name);
                        if (f != null) created++;
                    }
                    // tiny function that falls through into an unnamed one = one function
                    if (f != null && f.getBody().getNumAddresses() <= 16) {
                        Instruction last = getInstructionContaining(f.getBody().getMaxAddress());
                        if (last != null && last.getFlowType().hasFallthrough()) {
                            Function g = getFunctionAt(last.getAddress().add(last.getLength()));
                            if (g != null && g.getName().startsWith("FUN_")) {
                                removeFunction(g); removeFunction(f);
                                f = createFunction(a, name);
                            }
                        }
                    }
                    if (f == null) { failed++; println("FAIL func " + c[0] + " " + name); continue; }
                    f.setName(name, SourceType.USER_DEFINED);
                    f.setComment(ev);
                    renamed++;
                } else {
                    createLabel(a, name, true, SourceType.USER_DEFINED);
                    labels++;
                }
            } catch (Exception ex) {
                failed++; println("FAIL " + c[0] + " " + name + ": " + ex.getMessage());
            }
        }
        for (Address oe : redo) {
            if (getFunctionAt(oe) == null) createFunction(oe, null);
        }
        redo.clear();
        }
        analyzeChanges(currentProgram);
        println("ApplyNames: renamed=" + renamed + " created=" + created + " labels=" + labels
                + " failed=" + failed + " total functions=" + currentProgram.getFunctionManager().getFunctionCount());
    }
}
