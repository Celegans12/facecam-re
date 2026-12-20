// Post-script (round 2): remove bogus functions in the RO constant-data area 0x27C80000..0x27CC4573
// (JPEG/IQ/sensor tables, strings). None of the ~300 "functions" there is called from the code region
// 0x27C00040..0x27C7FFFF or the RW code at 0x27D00000 (checked on the decompile: 0 callers, transitive),
// and all 72 remaining decompile failures ("No pcode", "overlaps") are among them.
// Removes each such function and clears its instructions (bytes become undefined data again).
// Arg "dry" = count only.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import java.util.*;

public class IspDropDataFunctions extends GhidraScript {
    @Override
    public void run() throws Exception {
        boolean dry = getScriptArgs().length > 0 && getScriptArgs()[0].equals("dry");
        AddressSet data = new AddressSet(toAddr(0x27C80000L), toAddr(0x27CC4573L));
        AddressSet code = new AddressSet(toAddr(0x27C00040L), toAddr(0x27C7FFFFL));
        code.add(new AddressSet(toAddr(0x27D00000L), toAddr(0x27D0C2BFL)));
        List<Function> drop = new ArrayList<>();
        for (Function f : currentProgram.getFunctionManager().getFunctions(data, true)) {
            boolean ext = false;
            for (Reference r : getReferencesTo(f.getEntryPoint()))
                if (code.contains(r.getFromAddress())) { ext = true; break; }
            if (!ext) drop.add(f);
        }
        long bytes = 0;
        for (Function f : drop) {
            bytes += f.getBody().getNumAddresses();
            if (dry) continue;
            AddressSetView body = f.getBody();
            removeFunction(f);
            for (AddressRange rg : body) clearListing(rg.getMinAddress(), rg.getMaxAddress());
        }
        println("IspDropDataFunctions: " + (dry ? "would drop " : "dropped ") + drop.size() + " functions, " + bytes + " bytes");
    }
}
