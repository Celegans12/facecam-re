// List references (with containing function) to each address in a file. Args: <addrs-file> <out-file>
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import java.io.*;
import java.nio.file.*;

public class HostRefsTo extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        FunctionManager fm = currentProgram.getFunctionManager();
        ReferenceManager rm = currentProgram.getReferenceManager();
        try (PrintWriter pw = new PrintWriter(new FileWriter(a[1]))) {
            for (String line : Files.readAllLines(Paths.get(a[0]))) {
                line = line.trim();
                if (line.isEmpty() || line.startsWith("#")) continue;
                Address ad = toAddr(Long.parseUnsignedLong(line.replace("0x", ""), 16));
                StringBuilder sb = new StringBuilder(line + " <-");
                for (Reference r : rm.getReferencesTo(ad)) {
                    Function f = fm.getFunctionContaining(r.getFromAddress());
                    sb.append(" ").append(f == null ? "?" : f.getName()).append("@").append(r.getFromAddress());
                }
                pw.println(sb);
            }
        }
    }
}
