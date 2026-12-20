// Headless: disassemble from the 8051 vectors, then write every function's decompiled C and assembly listing.
// Usage (postScript): ExportAll.java <out_dir>
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import java.io.*;

public class ExportAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        String out = getScriptArgs()[0];
        AddressSpace code = currentProgram.getAddressFactory().getDefaultAddressSpace();
        // reset + interrupt vectors of an 8051 (0x00, 0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, more on extended parts)
        int[] vec = {0x00, 0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B, 0x43, 0x4B, 0x53, 0x5B, 0x63, 0x6B, 0x73, 0x7B, 0x83};
        for (int v : vec) {
            Address a = code.getAddress(v);
            new DisassembleCommand(a, null, true).applyTo(currentProgram, monitor);
        }
        analyzeAll(currentProgram);
        Listing listing = currentProgram.getListing();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        int n = 0;
        try (PrintWriter c = new PrintWriter(new FileWriter(out + "/decompiled.c"));
             PrintWriter s = new PrintWriter(new FileWriter(out + "/listing.asm"));
             PrintWriter idx = new PrintWriter(new FileWriter(out + "/functions.tsv"))) {
            idx.println("entry\tname\tbytes\tcallers\tcallees");
            for (Function f : listing.getFunctions(true)) {
                n++;
                idx.printf("%s\t%s\t%d\t%d\t%d%n", f.getEntryPoint(), f.getName(), f.getBody().getNumAddresses(),
                           f.getCallingFunctions(monitor).size(), f.getCalledFunctions(monitor).size());
                DecompileResults r = di.decompileFunction(f, 60, monitor);
                c.println("// ---- " + f.getName() + " @ " + f.getEntryPoint());
                c.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// decompile failed: " + r.getErrorMessage());
                s.println("; ---- " + f.getName() + " @ " + f.getEntryPoint());
                for (Instruction i : listing.getInstructions(f.getBody(), true))
                    s.printf("%s  %-10s %s%n", i.getAddress(), bytes(i), i);
            }
        }
        println("exported " + n + " functions");
    }
    private String bytes(Instruction i) throws Exception {
        StringBuilder b = new StringBuilder();
        for (byte x : i.getBytes()) b.append(String.format("%02x", x));
        return b.toString();
    }
}
