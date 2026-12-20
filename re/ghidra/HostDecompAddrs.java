// Decompile functions at given addresses (thunks followed) and functions referencing strings matching
// regexes read from a file (one regex per line, avoids shell quoting).
// Args: <outdir> <addrs-file> [regex-file]
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.StringDataInstance;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.regex.*;

public class HostDecompAddrs extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        File out = new File(a[0]);
        out.mkdirs();
        FunctionManager fm = currentProgram.getFunctionManager();
        Set<Function> fs = new LinkedHashSet<>();
        for (String line : Files.readAllLines(Paths.get(a[1]))) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            if (line.contains("-")) {
                String[] rg = line.split("-");
                Address lo = toAddr(Long.parseUnsignedLong(rg[0].replace("0x", ""), 16));
                Address hi = toAddr(Long.parseUnsignedLong(rg[1].replace("0x", ""), 16));
                for (Function f : fm.getFunctions(new AddressSet(lo, hi), true)) if (!f.isThunk()) fs.add(f);
                continue;
            }
            Address ad = toAddr(Long.parseUnsignedLong(line.replace("0x", ""), 16));
            Function f = fm.getFunctionContaining(ad);
            if (f == null) f = createFunction(ad, null);
            if (f == null) { println("no function at " + line); continue; }
            while (f.isThunk() && f.getThunkedFunction(false) != null) f = f.getThunkedFunction(false);
            fs.add(f);
        }
        if (a.length > 2) {
            List<Pattern> pats = new ArrayList<>();
            for (String l : Files.readAllLines(Paths.get(a[2]))) if (!l.isEmpty()) pats.add(Pattern.compile(l));
            PrintWriter idx = new PrintWriter(new FileWriter(new File(out, "index.txt"), true));
            DataIterator it = currentProgram.getListing().getDefinedData(true);
            ReferenceManager rm = currentProgram.getReferenceManager();
            while (it.hasNext()) {
                Data d = it.next();
                if (!d.hasStringValue()) continue;
                String s;
                try { s = StringDataInstance.getStringDataInstance(d).getStringValue(); } catch (Exception e) { continue; }
                if (s == null) continue;
                boolean m = false;
                for (Pattern p : pats) if (p.matcher(s).find()) { m = true; break; }
                if (!m) continue;
                StringBuilder sb = new StringBuilder();
                for (Reference r : rm.getReferencesTo(d.getAddress())) {
                    Function f = fm.getFunctionContaining(r.getFromAddress());
                    if (f == null) continue;
                    fs.add(f);
                    sb.append(" ").append(f.getName()).append("@").append(f.getEntryPoint());
                }
                idx.println(d.getAddress() + "\t" + s.replace("\n", "\\n") + "\t->" + sb);
            }
            idx.close();
        }
        PrintWriter cw = new PrintWriter(new FileWriter(new File(out, "callers.txt"), true));
        for (Function f : new ArrayList<>(fs)) {
            StringBuilder sb = new StringBuilder(f.getName() + "@" + f.getEntryPoint() + " <-");
            List<Function> tgts = new ArrayList<>();
            tgts.add(f);
            for (Address th : f.getFunctionThunkAddresses(true) == null ? new Address[0] : f.getFunctionThunkAddresses(true)) tgts.add(fm.getFunctionAt(th));
            for (Function t : tgts) {
                if (t == null) continue;
                for (Reference r : currentProgram.getReferenceManager().getReferencesTo(t.getEntryPoint())) {
                    Function c = fm.getFunctionContaining(r.getFromAddress());
                    sb.append(" ").append(c == null ? ("data:" + r.getFromAddress()) : (c.getName() + "@" + r.getFromAddress()));
                }
            }
            cw.println(sb);
        }
        cw.close();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        for (Function f : fs) {
            DecompileResults r = di.decompileFunction(f, 180, monitor);
            String c = r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// FAILED " + r.getErrorMessage();
            try (PrintWriter pw = new PrintWriter(new FileWriter(new File(out, f.getEntryPoint() + "_" + f.getName().replaceAll("[^A-Za-z0-9_]", "_") + ".c")))) {
                pw.println("// " + f.getName() + " @ " + f.getEntryPoint());
                pw.println(c);
            }
        }
        println("decompiled " + fs.size());
    }
}
