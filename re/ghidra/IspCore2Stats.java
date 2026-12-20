// Post-script (round 4): coverage numbers for the second-core program project.
// Code/const range 0x27D00000-0x27D0C05F (the rest of the image is the ITCM vector copy, mapped at 0).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;

public class IspCore2Stats extends GhidraScript {
    @Override
    public void run() throws Exception {
        AddressSet img = new AddressSet(toAddr(0x27D00000L), toAddr(0x27D0C05FL));
        long inFn = 0; int nf = 0, named = 0, thumb = 0;
        var tmode = currentProgram.getRegister("TMode");
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            nf++;
            if (!f.getName().startsWith("FUN_")) named++;
            var v = currentProgram.getProgramContext().getValue(tmode, f.getEntryPoint(), false);
            if (v != null && v.intValue() == 1) thumb++;
            inFn += f.getBody().intersect(img).getNumAddresses();
        }
        long insn = 0;
        for (Instruction i : currentProgram.getListing().getInstructions(img, true)) insn += i.getLength();
        println(String.format("CORE2STATS functions=%d (thumb %d) named=%d; image bytes in functions=%d/%d (%.1f%%); instruction bytes=%d (%.1f%%)",
            nf, thumb, named, inFn, img.getNumAddresses(), 100.0 * inFn / img.getNumAddresses(), insn, 100.0 * insn / img.getNumAddresses()));
    }
}
