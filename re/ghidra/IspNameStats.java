// Post-script: name default-named functions after the first string they reference ("s_<text>"),
// and print coverage of the RO code region 0x27C00040..0x27CC4574 plus counts.
// Script arg 1 (optional): path of a TSV to write (address, name, string).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import java.io.*;

public class IspNameStats extends GhidraScript {
    @Override
    public void run() throws Exception {
        PrintWriter out = getScriptArgs().length > 0 ? new PrintWriter(new FileWriter(getScriptArgs()[0])) : null;
        int named = 0, total = 0;
        long covered = 0;
        AddressSet ro = new AddressSet(toAddr(0x27C00040L), toAddr(0x27CC4573L));
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            total++;
            covered += f.getBody().intersect(ro).getNumAddresses();
            String str = null;
            for (Address a : f.getBody().getAddresses(true)) {
                for (Reference r : getReferencesFrom(a)) {
                    Data d = getDataAt(r.getToAddress());
                    if (d != null && d.hasStringValue()) {
                        String v = String.valueOf(d.getValue());
                        if (v.replaceAll("[^A-Za-z]", "").length() >= 4) { str = v; break; }
                    }
                }
                if (str != null) break;
            }
            if (str != null && f.getName().startsWith("FUN_")) {
                String n = str.replaceAll("%[-0-9.lh]*[a-zA-Z]", "").replaceAll("[^A-Za-z0-9_]+", "_").replaceAll("^_+|_+$", "");
                if (n.length() > 40) n = n.substring(0, 40);
                if (n.length() >= 3) {
                    try {
                        f.setName("s_" + n + "_" + f.getEntryPoint().toString().substring(4), SourceType.ANALYSIS);
                        named++;
                    } catch (Exception e) { }
                }
            }
            if (out != null) out.println(f.getEntryPoint() + "\t" + f.getName() + "\t" + (str == null ? "" : str.replace('\t', ' ').replace('\n', ' ')));
        }
        if (out != null) out.close();
        println("ISPSTATS functions=" + total + " named_from_strings=" + named + " ro_code_bytes_in_functions=" + covered
                + " of " + ro.getNumAddresses() + String.format(" (%.1f%%)", 100.0 * covered / ro.getNumAddresses()));
    }
}
