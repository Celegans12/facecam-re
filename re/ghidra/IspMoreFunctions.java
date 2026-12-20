// Post-script (round 2): raise function coverage of the ISP main image.
// 1) every CALL reference whose target has no function -> create a function there (Thumb/ARM as decoded);
// 2) raw scan of undefined (not data, not instruction) bytes in RO 0x27C00040..0x27CC4573 for Thumb
//    BL/BLX pairs whose target is an existing function entry: such bytes are code, so disassemble from the
//    nearest preceding Thumb "push {..,lr}" (0xB5xx) inside the same undefined run and create a function;
// 3) repeat until nothing changes; print counts and RO coverage.
// Arg (optional): "dry" to only count.
//@category Facecam
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.mem.*;
import ghidra.program.model.symbol.*;
import java.math.BigInteger;
import java.util.*;

public class IspMoreFunctions extends GhidraScript {
    long LO = 0x27C00040L, CODE_HI = 0x27C80000L, RO_HI = 0x27CC4574L;

    boolean undef(Address a) {
        return getInstructionContaining(a) == null && getDataContaining(a) == null;
    }

    @Override
    public void run() throws Exception {
        boolean dry = getScriptArgs().length > 0 && getScriptArgs()[0].equals("dry");
        var tmode = currentProgram.getRegister("TMode");
        FunctionManager fm = currentProgram.getFunctionManager();
        Memory mem = currentProgram.getMemory();
        int created1 = 0, created2 = 0;
        for (int pass = 0; pass < 4; pass++) {
            int before = created1 + created2;
            // 1) call targets without function
            ReferenceManager rm = currentProgram.getReferenceManager();
            Set<Address> tg = new TreeSet<>();
            for (Address src : rm.getReferenceSourceIterator(toAddr(LO), true)) {
                for (Reference r : rm.getReferencesFrom(src))
                    if (r.getReferenceType().isCall() && fm.getFunctionAt(r.getToAddress()) == null
                        && getInstructionAt(r.getToAddress()) != null
                        && fm.getFunctionContaining(r.getToAddress()) == null)
                        tg.add(r.getToAddress());
            }
            for (Address t : tg) {
                if (dry) { created1++; continue; }
                if (createFunction(t, null) != null) created1++;
            }
            // 2) raw Thumb BL scan in undefined bytes
            for (long o = LO; o < RO_HI - 4; o += 2) {
                Address a = toAddr(o);
                if (!undef(a) || !undef(a.add(2))) continue;
                int h1 = mem.getShort(a) & 0xFFFF, h2 = mem.getShort(a.add(2)) & 0xFFFF;
                if ((h1 >> 11) != 0x1E || ((h2 >> 11) != 0x1F && (h2 >> 11) != 0x1D)) continue;
                long off = ((long) (h1 & 0x7FF) << 12) | ((h2 & 0x7FF) << 1);
                if ((off & 0x400000) != 0) off -= 0x800000;
                long t = o + 4 + off;
                if ((h2 >> 11) == 0x1D) t &= ~3L;
                if (fm.getFunctionAt(toAddr(t)) == null) continue;
                // walk back to a push {..,lr} in the same undefined run (max 0x200 bytes)
                Address start = null;
                for (long b = o; b > o - 0x200 && b >= LO; b -= 2) {
                    Address ab = toAddr(b);
                    if (!undef(ab)) break;
                    if ((mem.getShort(ab) & 0xFF00) == 0xB500) { start = ab; }
                }
                if (start == null) continue;
                if (dry) { created2++; o += 0x40; continue; }
                try { currentProgram.getProgramContext().setValue(tmode, start, start, BigInteger.ONE); } catch (Exception ex) { }
                disassemble(start);
                if (fm.getFunctionAt(start) == null && fm.getFunctionContaining(start) == null
                    && createFunction(start, null) != null) created2++;
            }
            if (dry || created1 + created2 == before) break;
        }
        long cov = 0;
        AddressSet ro = new AddressSet(toAddr(LO), toAddr(RO_HI - 1));
        AddressSet code = new AddressSet(toAddr(LO), toAddr(CODE_HI - 1));
        long covCode = 0; int nf = 0;
        for (Function f : fm.getFunctions(true)) {
            nf++;
            cov += f.getBody().intersect(ro).getNumAddresses();
            covCode += f.getBody().intersect(code).getNumAddresses();
        }
        long insnBytes = 0, dataBytes = 0;
        for (Instruction i : currentProgram.getListing().getInstructions(ro, true)) insnBytes += i.getLength();
        for (Data d : currentProgram.getListing().getDefinedData(ro, true)) dataBytes += d.getLength();
        println(String.format("IspMoreFunctions: created from call refs=%d, from raw BL scan=%d; functions=%d; RO bytes in functions=%d/%d (%.1f%%); 0x27C00040-0x27C7FFFF in functions %.1f%%; RO instruction bytes=%d, defined data bytes=%d",
            created1, created2, nf, cov, ro.getNumAddresses(), 100.0 * cov / ro.getNumAddresses(),
            100.0 * covCode / code.getNumAddresses(), insnBytes, dataBytes));
    }
}
