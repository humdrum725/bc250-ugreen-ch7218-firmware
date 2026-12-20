// ExportAll2: ExportAll plus recovery of code Ghidra cannot follow on its own, plus names and register signatures.
// Args: <outdir> <ccase hex> <scdc_read hex> <scdc_write hex> <watchdog-site hex> <quirk-site hex> [data ranges]
//   (any of the four naming addresses may be 0 = unknown, skipped; see docs/DECOMPILE.md for known values)
//  - Keil ?C?CCASE switch tables (inline after the LCALL: {addr16 BE, value8}..., 0x0000, default addr16)
//  - JMP @A+DPTR tables of LJMP/AJMP entries (base from the nearest MOV DPTR,#imm before the jump)
//  - every CALL/LCALL target becomes a function; repeated until nothing new is found
//  - names: keil_ccase, edid_desc_compare (0x043d), sink_scdc_read/write (R7 = SCDC register, R5 = value,
//    read returns R7), tmds_scdc_watchdog, sink_quirk_match; XRAM labels sink_quirk_id (0x507a),
//    tmds_wd_budget (0x5054) when the program has an XRAM space.
// Read-only analysis of a firmware image you supply; writes only into <outdir>.
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.address.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.*;
import ghidra.program.model.lang.Register;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import java.io.*;
import java.util.*;

public class ExportAll2 extends GhidraScript {
    AddressSpace code;
    long codeEnd;
    int seeded = 0, ccaseTables = 0, jmpTables = 0;
    Set<Long> seenTables = new HashSet<>(), seenCcase = new HashSet<>();
    PrintWriter rep;

    int b(long a) throws Exception { return getByte(code.getAddress(a)) & 0xff; }

    boolean seed(long a) throws Exception {
        if (a <= 0 || a >= codeEnd) return false;
        Address x = code.getAddress(a);
        if (getInstructionAt(x) != null) return false;
        DisassembleCommand c = new DisassembleCommand(x, null, true);
        c.applyTo(currentProgram, monitor);
        seeded++;
        return true;
    }

    // Keil ?C?CCASE: table right after the 3-byte LCALL
    void ccase(long helper) throws Exception {
        for (long s = 0; s + 3 < codeEnd; s++) {
            if (b(s) != 0x12 || ((b(s + 1) << 8) | b(s + 2)) != helper) continue;
            Instruction i = getInstructionAt(code.getAddress(s));
            if (i == null) continue;                       // only real call sites
            long p = s + 3; List<Long> t = new ArrayList<>(); long def = -1;
            for (int k = 0; k < 128 && p + 3 < codeEnd; k++) {
                long a = (b(p) << 8) | b(p + 1);
                if (a == 0) { def = (b(p + 2) << 8) | b(p + 3); break; }
                t.add(a); p += 3;
            }
            if (def < 0 || def >= codeEnd) continue;
            if (seenCcase.add(s)) ccaseTables++;
            long tableEnd = p + 4;
            clearListing(code.getAddress(s + 3), code.getAddress(tableEnd - 1));
            createData(code.getAddress(s + 3), new ArrayDataType(ByteDataType.dataType, (int) (tableEnd - s - 3), 1));
            setEOLComment(code.getAddress(s + 3), "?C?CCASE table: " + t.size() + " cases, default " + Long.toHexString(def));
            List<Long> all = new ArrayList<>(t); all.add(def);
            Set<Long> tgt = new HashSet<>(all);
            // Ghidra falls through the helper call and decodes the table as code; stray branches from that can
            // land inside case stubs. Remove any instruction overlapping [target, target+2] that does not start
            // at a case target, then decode the targets.
            ghidra.app.util.PseudoDisassembler pd = new ghidra.app.util.PseudoDisassembler(currentProgram);
            for (long a : all) {
              int len = 1;
              try { len = pd.disassemble(code.getAddress(a)).getLength(); } catch (Exception e) { }
              for (long k = a; k < a + len && k < codeEnd; k++) {
                Instruction c = currentProgram.getListing().getInstructionContaining(code.getAddress(k));
                if (c != null && !tgt.contains(c.getAddress().getOffset())) {
                    rep.printf("ccase %04x: removed misaligned %s at %s%n", s, c, c.getAddress());
                    clearListing(c.getMinAddress(), c.getMaxAddress());
                }
              }
            }
            for (long a : all) { seed(a); addRef(s, a); }
            rep.printf("ccase %04x: %d cases default %04x%n", s, t.size(), def);
        }
    }

    void addRef(long from, long to) {
        currentProgram.getReferenceManager().addMemoryReference(code.getAddress(from), code.getAddress(to),
            RefType.COMPUTED_JUMP, SourceType.ANALYSIS, 0);
    }

    // JMP @A+DPTR (0x73) with a table of LJMP (02 hh ll) or AJMP (xxx00001 ll) entries
    void jmpTables() throws Exception {
        InstructionIterator it = currentProgram.getListing().getInstructions(true);
        List<Long> sites = new ArrayList<>();
        while (it.hasNext()) { Instruction i = it.next(); if ((i.getByte(0) & 0xff) == 0x73) sites.add(i.getAddress().getOffset()); }
        for (long s : sites) {
            long base = -1; Instruction i = getInstructionAt(code.getAddress(s));
            for (int k = 0; k < 12 && i != null; k++) {
                i = getInstructionBefore(i.getAddress());
                if (i != null && (i.getByte(0) & 0xff) == 0x90) { base = ((i.getByte(1) & 0xff) << 8) | (i.getByte(2) & 0xff); break; }
            }
            boolean explicit = base >= 0;
            if (base < 0) base = s + 1;
            long p = base;
            List<long[]> ent = new ArrayList<>();                 // {entry address, target or -1}
            int jumps = 0;
            while (ent.size() < 64 && p + 2 < codeEnd) {
                int op = b(p);
                if (op == 0x22 && b(p + 1) == 0x22 && b(p + 2) == 0x22 && explicit) { ent.add(new long[]{p, -1}); p += 3; }  // "return" slot
                else if (op == 0x02) { ent.add(new long[]{p, (b(p + 1) << 8) | b(p + 2)}); p += 3; jumps++; }
                else if ((op & 0x1f) == 0x01) { ent.add(new long[]{p, ((p + 2) & 0xf800) | ((op & 0xe0) << 3) | b(p + 1)}); p += 2; jumps++; }
                else break;
            }
            if (jumps < 2) continue;                               // not a table: seed nothing
            for (long[] e : ent) { seed(e[0]); if (e[1] >= 0) seed(e[1]); }
            if (seenTables.add(s)) jmpTables++;
            rep.printf("jmptab %04x base %04x: %d entries%n", s, base, ent.size());
        }
    }

    // Keil lays functions out back to back: an undecoded gap right after a RET/RETI/LJMP/SJMP is usually the next
    // function. Decode it unless its bytes look like text or a table (more than half printable ASCII, or
    // all 0x00/0xff).
    int gaps() throws Exception {
        int n = 0;
        Listing l = currentProgram.getListing();
        for (long p = 0x86; p < codeEnd; ) {
            Address x = code.getAddress(p);
            if (l.getCodeUnitContaining(x) instanceof Instruction || l.getDefinedDataContaining(x) != null) {
                CodeUnit cu = l.getCodeUnitContaining(x); p = cu.getMaxAddress().getOffset() + 1; continue;
            }
            long q = p; while (q < codeEnd && l.getInstructionContaining(code.getAddress(q)) == null
                               && l.getDefinedDataContaining(code.getAddress(q)) == null) q++;
            int len = (int) (q - p), printable = 0, blank = 0;
            for (long k = p; k < Math.min(q, p + 32); k++) { int c = b(k); if (c >= 0x20 && c < 0x7f) printable++; if (c == 0 || c == 0xff) blank++; }
            int look = (int) Math.min(len, 32);
            Instruction prev = getInstructionBefore(x);
            String m = prev == null ? "" : prev.getMnemonicString();
            boolean afterEnd = m.equals("RET") || m.equals("RETI") || m.equals("LJMP") || m.equals("SJMP") || m.equals("AJMP");
            // text guard: 6+ consecutive letters/digits/space at the start = a string, not code
            int run = 0, maxRun = 0;
            for (long k = p; k < Math.min(q, p + 32); k++) { int c = b(k);
                boolean t = (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == ' ';
                run = t ? run + 1 : 0; maxRun = Math.max(maxRun, run); }
            boolean valid = new ghidra.app.util.PseudoDisassembler(currentProgram).isValidSubroutine(x, false);
            boolean oldTest = printable * 2 <= look;               // pass-2 test (kept: it found switch-case fragments)
            if (len >= 3 && afterEnd && maxRun < 6 && blank < look && (valid || oldTest) && seed(p)) {
                new CreateFunctionCmd(x).applyTo(currentProgram, monitor); n++;
            }
            p = q;
        }
        return n;
    }

    int functionsFromCalls() throws Exception {
        int made = 0;
        ReferenceManager rm = currentProgram.getReferenceManager();
        Set<Address> targets = new TreeSet<>();
        for (Address src : rm.getReferenceSourceIterator(currentProgram.getMinAddress(), true))
            for (Reference r : rm.getReferencesFrom(src))
                if (r.getReferenceType().isCall() && r.getToAddress().getAddressSpace() == code) targets.add(r.getToAddress());
        for (Address t : targets) {
            if (getFunctionAt(t) != null) continue;
            if (getInstructionAt(t) == null) seed(t.getOffset());
            if (new CreateFunctionCmd(t).applyTo(currentProgram, monitor)) made++;
        }
        return made;
    }

    Register reg(String n) { return currentProgram.getRegister(n); }

    void name(long a, String n) throws Exception {
        if (a == 0) return;                                  // 0 = not known for this version: skip
        Address x = code.getAddress(a);
        Function f = getFunctionAt(x);
        if (f == null) f = getFunctionContaining(x);
        if (f == null) { if (getInstructionAt(x) == null) seed(a); new CreateFunctionCmd(x).applyTo(currentProgram, monitor); f = getFunctionAt(x); }
        if (f != null) f.setName(n, SourceType.USER_DEFINED);
        else rep.println("could not name " + n + " at " + Long.toHexString(a));
    }

    void sig(long a, boolean returns, String... params) throws Exception {
        if (a == 0) return;
        Function f = getFunctionAt(code.getAddress(a));
        if (f == null) return;
        f.setCustomVariableStorage(true);
        List<Variable> ps = new ArrayList<>();
        for (String p : params) {
            String[] nr = p.split(":");
            ps.add(new ParameterImpl(nr[0], ByteDataType.dataType, reg(nr[1]), currentProgram));
        }
        f.replaceParameters(ps, Function.FunctionUpdateType.CUSTOM_STORAGE, true, SourceType.USER_DEFINED);
        if (returns) f.setReturn(ByteDataType.dataType, new VariableStorage(currentProgram, reg("R7")), SourceType.USER_DEFINED);
    }

    void xramLabel(long a, String n) {
        for (AddressSpace sp : currentProgram.getAddressFactory().getAddressSpaces())
            if (sp.getName().toUpperCase().contains("EXT")) {
                try { createLabel(sp.getAddress(a), n, true); rep.println("label " + n + " in " + sp.getName()); } catch (Exception e) { }
            }
    }

    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        String out = a[0];
        long ccase = Long.parseLong(a[1], 16), rd = Long.parseLong(a[2], 16), wr = Long.parseLong(a[3], 16);
        long wd = Long.parseLong(a[4], 16), qm = Long.parseLong(a[5], 16);
        code = currentProgram.getAddressFactory().getDefaultAddressSpace();
        codeEnd = 0;
        for (ghidra.program.model.mem.MemoryBlock mb : currentProgram.getMemory().getBlocks())
            if (mb.getStart().getAddressSpace() == code) codeEnd = Math.max(codeEnd, mb.getEnd().getOffset() + 1);
        rep = new PrintWriter(new FileWriter(out + "/recovery.txt"));
        if (a.length > 6) for (String r : a[6].split(",")) {          // known data ranges, e.g. 2031-24fb
            String[] se = r.split("-"); long ds = Long.parseLong(se[0], 16), de = Long.parseLong(se[1], 16);
            clearListing(code.getAddress(ds), code.getAddress(de));
            createData(code.getAddress(ds), new ArrayDataType(ByteDataType.dataType, (int) (de - ds + 1), 1));
            setPlateComment(code.getAddress(ds), "data: strings, sink quirk descriptors, timing tables");
            rep.printf("data range %04x-%04x%n", ds, de);
        }
        // Only the vectors this firmware uses (reset, INT0, timer 0, INT1). 0x1b and up are ordinary code here;
        // seeding them splits instructions (verified).
        int[] vec = {0x00, 0x03, 0x0B, 0x13};
        for (int v : vec) new DisassembleCommand(code.getAddress(v), null, true).applyTo(currentProgram, monitor);
        analyzeAll(currentProgram);
        int before = currentProgram.getFunctionManager().getFunctionCount();
        for (int round = 1; round <= 12; round++) {
            int s0 = seeded;
            ccase(ccase);
            jmpTables();
            int made = functionsFromCalls();
            made += gaps();
            analyzeAll(currentProgram);
            rep.printf("round %d: %d new code starts, %d new functions%n", round, seeded - s0, made);
            if (seeded == s0 && made == 0) break;
        }
        // Orphan code: decoded instructions outside every function (reached by tail LJMP/SJMP or table jumps).
        // Each one that is not a fall-through from the previous instruction becomes a function head.
        for (int pass = 0; pass < 6; pass++) {
            int made = 0;
            List<Address> heads = new ArrayList<>();
            for (Instruction i : currentProgram.getListing().getInstructions(true)) {
                if (getFunctionContaining(i.getAddress()) != null) continue;
                Instruction prev = getInstructionBefore(i.getAddress());
                boolean fallsIn = prev != null && prev.getMaxAddress().next() != null
                    && prev.getMaxAddress().next().equals(i.getAddress()) && prev.getFlowType().hasFallthrough();
                if (!fallsIn) heads.add(i.getAddress());
            }
            for (Address h : heads)
                if (getFunctionContaining(h) == null && new CreateFunctionCmd(h).applyTo(currentProgram, monitor)) made++;
            rep.printf("orphan pass %d: %d heads, %d functions made%n", pass + 1, heads.size(), made);
            if (made == 0) break;
        }
        name(ccase, "keil_ccase");
        name(0x043d, "edid_desc_compare");
        name(rd, "sink_scdc_read");
        name(wr, "sink_scdc_write");
        name(wd, "tmds_scdc_watchdog");
        name(qm, "sink_quirk_match");
        sig(rd, true, "scdc_reg:R7");
        sig(wr, false, "scdc_reg:R7", "value:R5");
        xramLabel(0x507a, "sink_quirk_id");
        xramLabel(0x5054, "tmds_wd_budget");
        int after = currentProgram.getFunctionManager().getFunctionCount();
        rep.printf("functions: %d before recovery, %d after; ccase tables %d, jump tables %d%n", before, after, ccaseTables, jmpTables);
        // export
        Listing listing = currentProgram.getListing();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        long covered = 0;
        try (PrintWriter c = new PrintWriter(new FileWriter(out + "/decompiled.c"));
             PrintWriter s = new PrintWriter(new FileWriter(out + "/listing.asm"));
             PrintWriter idx = new PrintWriter(new FileWriter(out + "/functions.tsv"))) {
            idx.println("entry\tname\tbytes\tcallers\tcallees");
            for (Function f : listing.getFunctions(true)) {
                covered += f.getBody().getNumAddresses();
                idx.printf("%s\t%s\t%d\t%d\t%d%n", f.getEntryPoint(), f.getName(), f.getBody().getNumAddresses(),
                           f.getCallingFunctions(monitor).size(), f.getCalledFunctions(monitor).size());
                DecompileResults r = di.decompileFunction(f, 60, monitor);
                c.println("// ---- " + f.getName() + " @ " + f.getEntryPoint());
                c.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// decompile failed: " + r.getErrorMessage());
                s.println("; ---- " + f.getName() + " @ " + f.getEntryPoint());
                for (Instruction i : listing.getInstructions(f.getBody(), true))
                    s.printf("%s  %-10s %s%n", i.getAddress(), bytes(i), i);
            }
            // code outside any function (so nothing disassembled is lost from the listing)
            s.println("; ---- code outside functions");
            for (Instruction i : listing.getInstructions(true))
                if (getFunctionContaining(i.getAddress()) == null) s.printf("%s  %-10s %s%n", i.getAddress(), bytes(i), i);
        }
        rep.printf("bytes inside functions: %d of %d code bytes (%.1f%%)%n", covered, codeEnd, 100.0 * covered / codeEnd);
        rep.close();
        println("ExportAll2 done");
    }

    private String bytes(Instruction i) throws Exception {
        StringBuilder sb = new StringBuilder();
        for (byte x : i.getBytes()) sb.append(String.format("%02x", x));
        return sb.toString();
    }
}
