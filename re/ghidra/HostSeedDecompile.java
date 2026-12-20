// Decompile functions in a host DLL that reference strings matching a regex (plus depth-1 callees).
// Args: <outdir> <regex> [depth]
// Writes <outdir>/<addr>_<name>.c and <outdir>/index.txt (string -> functions).
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.StringDataInstance;
import java.io.*;
import java.util.*;
import java.util.regex.*;

public class HostSeedDecompile extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        File out = new File(a[0]);
        out.mkdirs();
        Pattern re = Pattern.compile(a[1]);
        int depth = a.length > 2 ? Integer.parseInt(a[2]) : 1;
        Listing lst = currentProgram.getListing();
        ReferenceManager rm = currentProgram.getReferenceManager();
        FunctionManager fm = currentProgram.getFunctionManager();
        Set<Function> seeds = new LinkedHashSet<>();
        PrintWriter idx = new PrintWriter(new FileWriter(new File(out, "index.txt")));
        DataIterator it = lst.getDefinedData(true);
        while (it.hasNext() && !monitor.isCancelled()) {
            Data d = it.next();
            if (!d.hasStringValue()) continue;
            String s;
            try { s = StringDataInstance.getStringDataInstance(d).getStringValue(); } catch (Exception e) { continue; }
            if (s == null || !re.matcher(s).find()) continue;
            StringBuilder sb = new StringBuilder();
            for (Reference r : rm.getReferencesTo(d.getAddress())) {
                Function f = fm.getFunctionContaining(r.getFromAddress());
                if (f == null) continue;
                seeds.add(f);
                sb.append(" ").append(f.getName()).append("@").append(f.getEntryPoint());
            }
            idx.println(d.getAddress() + "\t" + s.replace("\n", "\\n") + "\t->" + sb);
        }
        idx.close();
        Set<Function> all = new LinkedHashSet<>(seeds);
        Set<Function> frontier = new LinkedHashSet<>(seeds);
        for (int i = 0; i < depth; i++) {
            Set<Function> next = new LinkedHashSet<>();
            for (Function f : frontier)
                for (Function c : f.getCalledFunctions(monitor))
                    if (!c.isThunk() && !c.isExternal() && c.getBody().getNumAddresses() < 20000 && all.add(c)) next.add(c);
            frontier = next;
        }
        println("seeds=" + seeds.size() + " total=" + all.size());
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        int n = 0;
        for (Function f : all) {
            if (monitor.isCancelled()) break;
            DecompileResults r = di.decompileFunction(f, 120, monitor);
            String c = r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// FAILED " + r.getErrorMessage();
            String nm = f.getName().replaceAll("[^A-Za-z0-9_]", "_");
            if (nm.length() > 80) nm = nm.substring(0, 80);
            try (PrintWriter pw = new PrintWriter(new FileWriter(new File(out, f.getEntryPoint() + "_" + nm + ".c")))) {
                pw.println("// " + f.getName() + " @ " + f.getEntryPoint() + (seeds.contains(f) ? " [seed]" : ""));
                pw.println(c);
            }
            n++;
        }
        println("decompiled " + n);
    }
}
