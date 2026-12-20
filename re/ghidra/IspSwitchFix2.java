// Post-script (round 2): fix Thumb switch decompilation.
// Root cause of the 78 "instruction overlaps" decompile failures: Ghidra's built-in ARM callfixup
// "switch8_r3" ends with  TB = (r12 & 1) != 1;  which for a Thumb caller (lr odd) sets TB = 0, so the
// decompiler decodes the case targets in ARM mode -> 4-byte instructions overlapping the Thumb code.
// Fix: install a program-specific callfixup "switch8_thumb" (same table logic, TB = 1) via
// SpecExtension and attach it to every __ARM_common_switch8 copy (RO 0x27C7686C, RW 0x27D08F78).
//@category Facecam
import ghidra.app.script.GhidraScript;
import ghidra.program.database.SpecExtension;
import ghidra.program.model.listing.*;

public class IspSwitchFix2 extends GhidraScript {
    static final String XML =
        "<callfixup name=\"switch8_thumb\">\n" +
        "  <target name=\"switch8_thumb\"/>\n" +
        "  <pcode>\n" +
        "    <body><![CDATA[\n" +
        "      tmpptr = lr - 1;\n" +
        "      tblsize = *:1 tmpptr;\n" +
        "      r12 = zext(tblsize);\n" +
        "      inbounds = r3 < r12;\n" +
        "      if (!inbounds) goto <next1>;\n" +
        "      offset = *:1 (lr + r3);\n" +
        "      r3 = zext(offset);\n" +
        "      <next1>\n" +
        "      if (inbounds) goto <next2>;\n" +
        "      offset = *:1 (lr + r12);\n" +
        "      r3 = zext(offset);\n" +
        "      <next2>\n" +
        "      r3 = r3 * 2;\n" +
        "      r12 = lr + r3;\n" +
        "      TB = 1;\n" +
        "      pc = r12 & 0xfffffffe;\n" +
        "      goto [pc];\n" +
        "    ]]></body>\n" +
        "  </pcode>\n" +
        "</callfixup>\n";

    @Override
    public void run() throws Exception {
        SpecExtension ext = new SpecExtension(currentProgram);
        ext.addReplaceCompilerSpecExtension(XML, monitor);
        int n = 0;
        for (Function f : currentProgram.getFunctionManager().getFunctions(true))
            if (f.getName().equals("__ARM_common_switch8")) { f.setCallFixup("switch8_thumb"); n++; }
        println("IspSwitchFix2: switch8_thumb fixup installed on " + n + " helper(s)");
    }
}
