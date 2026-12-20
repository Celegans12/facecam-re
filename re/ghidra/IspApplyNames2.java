// Apply work/isp/isp_names2.tsv (address, name, evidence) to the ISP main program:
// Rows whose address lies inside a function, or whose evidence says "not a Ghidra function"/"(label", become labels.
// creates missing Thumb functions (e.g. category write hooks), renames, puts the evidence in a plate comment.
// Script arg 1: TSV path.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.math.BigInteger;
import java.nio.file.*;
import java.util.*;

public class IspApplyNames2 extends GhidraScript {
    @Override
    public void run() throws Exception {
        var tmode = currentProgram.getRegister("TMode");
        List<String> lines = Files.readAllLines(Paths.get(getScriptArgs()[0]));
        int created = 0, renamed = 0, failed = 0, labels = 0;
        for (String ln : lines.subList(1, lines.size())) {
            String[] c = ln.split("\t", -1);
            if (c.length < 2) continue;
            Address a = toAddr(Long.parseLong(c[0], 16));
            Function f = getFunctionAt(a);
            String ev = c.length > 2 ? c[2] : "";
            if (f == null && (getFunctionContaining(a) != null || ev.contains("not a Ghidra function") || ev.contains("(label"))) {
                // code label inside / outside a function (tsv says it is not a function): label only, keep function count
                createLabel(a, c[1], true, SourceType.USER_DEFINED);
                setPlateComment(a, ev);
                labels++;
                continue;
            }
            if (f == null) {
                if (getInstructionAt(a) == null) {
                    clearListing(a, a.add(1));
                    try { currentProgram.getProgramContext().setValue(tmode, a, a, BigInteger.ONE); } catch (Exception e) { }
                    disassemble(a);
                }
                f = createFunction(a, null);
                if (f != null) created++;
            }
            if (f == null) { println("FAILED " + c[0] + " " + c[1]); failed++; continue; }
            f.setName(c[1], SourceType.USER_DEFINED);
            if (c.length > 2) f.setComment(c[2]);
            renamed++;
        }
        println("IspApplyNames2: renamed=" + renamed + " created=" + created + " labels=" + labels + " failed=" + failed);
    }
}
