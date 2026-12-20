// Decompile every function of the current program into <outdir>/<program>.c, plus an index TSV.
// Script arg 1: output directory.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import java.io.*;
import java.nio.file.*;

public class DecompileAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        Path out = Paths.get(getScriptArgs()[0]);
        Files.createDirectories(out);
        String name = currentProgram.getName();
        DecompInterface d = new DecompInterface();
        DecompileOptions opt = new DecompileOptions();
        d.setOptions(opt);
        d.toggleCCode(true);
        d.toggleSyntaxTree(false);
        d.setSimplificationStyle("decompile");
        if (!d.openProgram(currentProgram)) throw new Exception("decompiler: " + d.getLastMessage());
        int ok = 0, fail = 0;
        try (PrintWriter c = new PrintWriter(Files.newBufferedWriter(out.resolve(name + ".c")));
             PrintWriter idx = new PrintWriter(Files.newBufferedWriter(out.resolve(name + ".functions.tsv")))) {
            c.println("// " + name + " - Ghidra decompilation of Elgato Facecam firmware. Not compilable as-is.");
            idx.println("address\tname\tsize\tcallers");
            for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
                if (monitor.isCancelled()) return;
                if (f.isThunk() || f.isExternal()) continue;
                idx.println(f.getEntryPoint() + "\t" + f.getName(true) + "\t" + f.getBody().getNumAddresses()
                        + "\t" + f.getCallingFunctions(monitor).size());
                DecompileResults r = d.decompileFunction(f, 60, monitor);
                c.println("// ---- " + f.getName(true) + " @ " + f.getEntryPoint());
                if (r != null && r.decompileCompleted() && r.getDecompiledFunction() != null) {
                    c.println(r.getDecompiledFunction().getC());
                    ok++;
                } else {
                    c.println("// decompile failed: " + (r == null ? "null" : r.getErrorMessage()) + "\n");
                    fail++;
                }
            }
        }
        d.dispose();
        println("DECOMPILED " + name + " ok=" + ok + " fail=" + fail);
    }
}
