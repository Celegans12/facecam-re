// Pre-script (round 4) for the second-core program of the Facecam ISP (Milbeaut, second ARM946E-S, BE-32).
// Import work/isp/core2_27d00000.bin (blob 0xC8574..0xD4833 = main-image RW load region, 0xC2C0 B) with
// BinaryLoader at 0x27D00000, ARM:BE:32:v5t.  Script arg 1: work/isp/isp_blob.bin.
// Layout (V, from the core2 scatter table at 0x27D0BE80):
//   0x27D00000 reset code (ARM; sets BE-32, mode stacks in its DTCM 0x4000-0x7800, enables I/D TCM)
//   0x27D0C060 len 0x244 -> 0x00000000 (its own ITCM: vector table, IRQ/SWI handlers)
//   ZI 0x27D0C060 len 0x5C0, heap 0x27D0C620-0x27D0D620
// The program is also mapped inside the main project (work/ghidra_isp2, block "rw"), but there its ITCM
// vectors collide with the main core's ITCM; this project gives it its own address space.
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.*;
import ghidra.program.model.mem.*;
import java.io.*;
import java.math.BigInteger;
import java.nio.file.*;

public class IspCore2Setup extends GhidraScript {
    @Override
    public void run() throws Exception {
        byte[] blob = Files.readAllBytes(Paths.get(getScriptArgs()[0]));
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
        Memory m = currentProgram.getMemory();
        for (MemoryBlock b : m.getBlocks()) { b.setRead(true); b.setWrite(false); b.setExecute(true); b.setName("core2"); }
        byte[] itcm = new byte[0x4000];
        System.arraycopy(blob, 0xC8574 + 0xC060, itcm, 0, 0x244);
        MemoryBlock it = m.createInitializedBlock("core2_itcm", toAddr(0), new ByteArrayInputStream(itcm), 0x4000, monitor, false);
        it.setRead(true); it.setWrite(true); it.setExecute(true);
        MemoryBlock dt = m.createUninitializedBlock("core2_dtcm", toAddr(0x4000), 0x4000, false);
        dt.setRead(true); dt.setWrite(true);
        MemoryBlock zi = m.createUninitializedBlock("core2_zi_heap", toAddr(0x27D0C2C0L), 0x27D0D620L - 0x27D0C2C0L, false);
        zi.setRead(true); zi.setWrite(true);
        var tmode = currentProgram.getRegister("TMode");
        Address sw = toAddr(0x27D08F78L);
        currentProgram.getProgramContext().setValue(tmode, sw, sw, BigInteger.ZERO);
        disassemble(sw);
        createFunction(sw, "__ARM_common_switch8");
        Address e = toAddr(0x27D00000L);
        currentProgram.getProgramContext().setValue(tmode, e, e, BigInteger.ZERO);
        disassemble(e);
        createFunction(e, "core2_reset_entry");
        currentProgram.getSymbolTable().addExternalEntryPoint(e);
        for (int i = 0; i < 8; i++) disassemble(toAddr(i * 4));
        long[][] vec = {{0x50, 0}, {0xA0, 0}};
        String[] vn = {"core2_irq_vector", "core2_swi_vector"};
        for (int i = 0; i < vec.length; i++) {
            Address a = toAddr(vec[i][0]);
            disassemble(a);
            createFunction(a, vn[i]);
        }
        println("IspCore2Setup done");
    }
}
