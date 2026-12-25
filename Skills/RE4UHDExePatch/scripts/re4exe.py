#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""re4exe.py - toolkit for writing exe patches for bio4.exe (RE4 UHD 1.0.6 default, 1.1.0 optional).

Everything is File Offset (FO) based for the user; RVA/VA are shown only for understanding.

usage: python3 re4exe.py [--ver 106|110] [--exe bio4.exe] [--c bio4-106.c|bio4-110.c] <command> ...
--ver omitted: detected from the exe (size 9135568 = 1.1.0), otherwise 1.0.6.

 info                         sections, md5, version check, diff summary vs bio4_Original.exe
 conv  fo:X | rva:X | va:X    convert between FO / RVA / VA (section aware, flags BSS)
 hex   fo:X [N]               raw bytes at FO
 find  REGEX                  function names in the C file -> RVA / FO
 func  NAME | rva:X | fo:X    print the C body of a function + FO + first bytes (--dis to disassemble)
 grep  REGEX [--ctx N]        search INSIDE the C bodies; shows enclosing function RVA/FO per hit
 dis   fo:X|rva:X [N] | --func NAME   disassemble (calls/globals/imports annotated with names)
 xref  NAME | rva:X           who calls / jumps to a function (E8/E9 scan of .text)
 caves [--near fo:X] [--need N] [--min N] [--conf high|med|low] [--top K]
                              REAL free cave space = CC padding runs still intact in YOUR exe
 diff                         every byte range where your exe differs from bio4_Original.exe
 sig   fo:X [N]               wildcarded byte signature + uniqueness test
 jmp   fo:FROM fo:TO [--pad N]   E9 rel32 (and EB if reachable) from a hook to a cave
 asm   fo:X "asm;asm;..."     assemble at that FO (use @fo:X / @rva:X / @va:X for addresses)
 lint  PATCH.txt              verify a Find/Old/New/Paste patch file before delivering
 fetch-c [URL]                download the C file of the chosen --ver if the user has none
"""
import bisect
import glob
import hashlib
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
ASSETS = os.path.join(SKILL, "assets")
C_URL = "https://github.com/user-attachments/files/32160056/1.0.6.zip"
VERSIONS = {
    "106": dict(key="106", label="1.0.6", size=9126456, md5="ac6abb25e476b65b4f363247bd205217",
                orig=os.path.join(ASSETS, "bio4_Original.exe"), cname="bio4-106.c", hdr="rva",
                url=C_URL, text_vs=0x704E06),
    "110": dict(key="110", label="1.1.0", size=9135568, md5="27bb4414d2f9903a7b61ef08019310b0",
                orig=os.path.join(ASSETS, "bio4_Original_1.1.0.exe"), cname="bio4-110.c", hdr="va",
                url="https://raw.githubusercontent.com/BNLOS/re4-research/master/bio4-110.c",
                text_vs=0x706156),
}
VER = VERSIONS["106"]


def die(msg, code=2):
    print("ERROR: " + msg)
    sys.exit(code)


# ----------------------------------------------------------------------------- PE
class PE:
    def __init__(self, data):
        self.d = data
        if data[:2] != b"MZ":
            die("not an exe (no MZ)")
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            die("bad PE header")
        n, = struct.unpack_from("<H", data, pe + 6)
        osz, = struct.unpack_from("<H", data, pe + 0x14)
        self.base, = struct.unpack_from("<I", data, pe + 0x34)
        self.dllchar, = struct.unpack_from("<H", data, pe + 0x5E)
        self.imp_rva, = struct.unpack_from("<I", data, pe + 0x80)
        self.secs = []
        for i in range(n):
            o = pe + 0x18 + osz + i * 40
            nm = data[o:o + 8].rstrip(b"\0").decode("latin1")
            vs, va, rs, ro = struct.unpack_from("<IIII", data, o + 8)
            ch, = struct.unpack_from("<I", data, o + 36)
            self.secs.append(dict(name=nm, va=va, vs=vs, ro=ro, rs=rs, ch=ch))
        self.text = self.sec(".text")

    def sec(self, name):
        for s in self.secs:
            if s["name"] == name:
                return s

    def sec_of_rva(self, rva):
        for s in self.secs:
            if s["va"] <= rva < s["va"] + max(s["vs"], s["rs"]):
                return s

    def sec_of_fo(self, fo):
        for s in self.secs:
            if s["ro"] <= fo < s["ro"] + s["rs"]:
                return s

    def rva2fo(self, rva):
        s = self.sec_of_rva(rva)
        if s is None:
            return rva if rva < self.secs[0]["ro"] else None
        if rva - s["va"] >= s["rs"]:
            return None  # BSS / zero-fill: no bytes in the file
        return s["ro"] + rva - s["va"]

    def fo2rva(self, fo):
        s = self.sec_of_fo(fo)
        if s is None:
            return fo if fo < self.secs[0]["ro"] else None
        return s["va"] + fo - s["ro"]

    def text_fo_range(self):
        t = self.text
        return t["ro"], t["ro"] + min(t["vs"], t["rs"])

    def imports(self):
        """map VA of IAT slot -> 'dll!func'"""
        out = {}
        if not self.imp_rva:
            return out
        fo = self.rva2fo(self.imp_rva)
        d = self.d
        while fo is not None:
            oft, _, _, nm, ft = struct.unpack_from("<IIIII", d, fo)
            if nm == 0:
                break
            dll = self.cstr(nm)
            i = 0
            while True:
                src = self.rva2fo((oft or ft) + 4 * i)
                v, = struct.unpack_from("<I", d, src)
                if v == 0:
                    break
                if v & 0x80000000:
                    fn = "#%d" % (v & 0xFFFF)
                else:
                    fn = self.cstr(v + 2)
                out[self.base + ft + 4 * i] = "%s!%s" % (dll, fn)
                i += 1
            fo += 20
        return out

    def cstr(self, rva):
        fo = self.rva2fo(rva)
        e = self.d.index(b"\0", fo)
        return self.d[fo:e].decode("latin1")


def load_exe(path):
    return PE(bytearray(open(path, "rb").read()))


# ----------------------------------------------------------------------------- locating files
def find_exe(arg, ver=None):
    cands = [arg, os.environ.get("RE4_EXE"), "bio4.exe", "/mnt/user-data/uploads/bio4.exe"]
    cands += [p for p in glob.glob("/mnt/user-data/uploads/**/*.exe", recursive=True)
              if "original" not in os.path.basename(p).lower()]
    found = [c for c in cands if c and os.path.isfile(c)]
    if arg and found and found[0] == arg:
        return arg
    if ver:
        for c in found:
            if os.path.getsize(c) == VERSIONS[ver]["size"]:
                return c
    return found[0] if found else None


def find_c(arg):
    cands = [arg, os.environ.get("RE4_C"), VER["cname"]]
    for root in ("/mnt/user-data/uploads", "/home/claude", os.getcwd()):
        cands += glob.glob(os.path.join(root, "**", VER["cname"]), recursive=True)
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


# ----------------------------------------------------------------------------- C file index
class CFile:
    HDR = re.compile(r"^//----- \(([0-9A-Fa-f]{8})\) -+$")
    NAME = re.compile(r"([A-Za-z_~][\w:~<>,\*&\. ]*?)\(")
    GUESS = re.compile(r"^// ([0-9A-Fa-f]{6,8}): using guessed type (.+);\s*$")

    def __init__(self, path, hdr_va=False, base=0x400000):
        self.path = path
        self.lines = open(path, encoding="latin1").read().split("\n")
        self.rvas, self.names, self.hline = [], [], []
        self.globals = {}
        for i, ln in enumerate(self.lines):
            if ln.startswith("//----- ("):
                m = self.HDR.match(ln)
                if m:
                    j = i + 1
                    while j < len(self.lines) - 1 and (not self.lines[j].strip() or self.lines[j].startswith("//")):
                        j += 1
                    nm = self.fname(self.lines[j])
                    self.rvas.append(int(m.group(1), 16) - (base if hdr_va else 0))
                    self.names.append(nm)
                    self.hline.append(i)
            elif ln.startswith("// ") and "using guessed type" in ln:
                m = self.GUESS.match(ln)
                if m:
                    va = int(m.group(1), 16)
                    g = re.search(r"(\w+)\s*(\[[^\]]*\])*\s*$", m.group(2))
                    if g and va not in self.globals:
                        self.globals[va] = g.group(1)
        order = sorted(range(len(self.rvas)), key=lambda k: self.rvas[k])
        self.rvas = [self.rvas[k] for k in order]
        self.names = [self.names[k] for k in order]
        self.hline = [self.hline[k] for k in order]
        self.rvaset = set(self.rvas)
        self.byname = {}
        for r, n in zip(self.rvas, self.names):
            self.byname.setdefault(n, []).append(r)

    def snap(self, pe, orig):
        """The Hex-Rays header RVA of ~3% of functions points into the CC padding BEFORE the real
        first instruction (up to 0x30 bytes early). Move every start to the first non-CC byte."""
        self.hdr = list(self.rvas)
        self.moved = 0
        for i, r in enumerate(self.rvas):
            fo = pe.rva2fo(r)
            if fo is None or not (pe.text_fo_range()[0] <= fo < pe.text_fo_range()[1]):
                continue
            k = 0
            while k < 64 and orig[fo + k] == 0xCC:
                k += 1
            if k and k < 64:
                self.rvas[i] = r + k
                self.moved += 1
        self.rvaset = set(self.rvas)
        self.byname = {}
        for r, n in zip(self.rvas, self.names):
            self.byname.setdefault(n, []).append(r)

    @staticmethod
    def fname(sig):
        s = re.sub(r"@<\w+>", "", sig)
        s = re.sub(r"\b__(cdecl|thiscall|stdcall|fastcall|usercall|userpurge)\b", " ", s)
        m = re.search(r"((?:[\w:~<>]+::)?operator\s*[^\s\w(]+|[A-Za-z_~][\w:~<>]*)\s*\(", s)
        return m.group(1) if m else sig.strip()[:40]

    def func_at(self, rva):
        k = bisect.bisect_right(self.rvas, rva) - 1
        if k < 0:
            return None
        return self.rvas[k], self.names[k], k

    def func_end_rva(self, k):
        return self.rvas[k + 1] if k + 1 < len(self.rvas) else None

    def body(self, k):
        a = self.hline[k]
        nxt = self.hline[k + 1] if k + 1 < len(self.hline) else len(self.lines)
        return a, nxt

    def lookup(self, key):
        key = key.strip()
        m = re.match(r"(rva|fo|va):([0-9A-Fa-f]+)$", key)
        if m:
            return None, m
        if key in self.byname:
            return self.byname[key], None
        hits = [r for n, rs in self.byname.items() if re.search(key, n, re.I) for r in rs]
        return hits, None

    def line_to_func(self, i):
        k = bisect.bisect_right(self.hline, i) - 1
        return k if k >= 0 else None


# ----------------------------------------------------------------------------- address parsing
def parse_addr(s, pe):
    m = re.match(r"^(fo|rva|va)[:=](?:0x)?([0-9A-Fa-f]+)$", s.strip(), re.I)
    if not m:
        die("address must be written fo:HEX, rva:HEX or va:HEX (got %r). Bare hex is ambiguous." % s)
    kind, v = m.group(1).lower(), int(m.group(2), 16)
    if kind == "fo":
        fo = v
        rva = pe.fo2rva(fo)
    elif kind == "rva":
        rva = v
        fo = pe.rva2fo(rva)
    else:
        rva = v - pe.base
        fo = pe.rva2fo(rva)
    return fo, rva


def fmt_addr(fo, rva, pe):
    s = pe.sec_of_rva(rva) if rva is not None else None
    return "FO 0x%X | RVA 0x%X | VA 0x%X | %s%s" % (
        fo if fo is not None else -1, rva, rva + pe.base, s["name"] if s else "?",
        "" if fo is not None else "  <-- BSS/zero-fill: NO bytes in the file (runtime memory only)")


# ----------------------------------------------------------------------------- disassembler
def cs_engine():
    try:
        import capstone
    except ImportError:
        die("capstone missing. Run: python3 scripts/setup_env.py")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    md.detail = True
    return capstone, md


class Annot:
    def __init__(self, pe, cf):
        self.pe, self.cf = pe, cf
        self.iat = pe.imports()

    def name_va(self, va):
        if va in self.iat:
            return self.iat[va]
        if self.cf:
            if va in self.cf.globals:
                return self.cf.globals[va]
            r = va - self.pe.base
            if not (self.pe.text["va"] <= r < self.pe.text["va"] + self.pe.text["vs"]):
                return None
            fo = self.pe.rva2fo(r)
            if fo is not None and r not in self.cf.rvaset and self.pe.d[fo] == 0xE9:  # jmp thunk (j_Name)
                r2 = r + 5 + struct.unpack_from("<i", self.pe.d, fo + 1)[0]
                f2 = self.cf.func_at(r2)
                if f2:
                    off = r2 - f2[0]
                    return "thunk->" + f2[1] + ("+0x%X" % off if off else "")
            f = self.cf.func_at(r)
            if f and r - f[0] <= 0x4000:
                off = r - f[0]
                return f[1] + ("+0x%X" % off if off else "")
        return None


def insn_notes(cap, ins, an):
    notes = []
    for op in ins.operands:
        va = None
        if op.type == cap.x86.X86_OP_IMM:
            va = op.imm & 0xFFFFFFFF
        elif op.type == cap.x86.X86_OP_MEM and op.mem.base == 0 and op.mem.index == 0:
            va = op.mem.disp & 0xFFFFFFFF
        if va is not None and va >= an.pe.base:
            n = an.name_va(va)
            if n:
                notes.append(n)
    return notes


def dis(pe, an, fo, nbytes, count=None, data=None):
    cap, md = cs_engine()
    d = data if data is not None else pe.d
    rva = pe.fo2rva(fo)
    va = pe.base + rva
    out = []
    k = 0
    for ins in md.disasm(bytes(d[fo:fo + nbytes + 16]), va):
        if count is None and k >= nbytes:
            break
        if count is not None and len(out) >= count:
            break
        ifo = fo + k
        notes = insn_notes(cap, ins, an) if an else []
        out.append("%7X  %7X  %-22s %s %s%s" % (
            ifo, ins.address - pe.base, ins.bytes.hex().upper(), ins.mnemonic, ins.op_str,
            ("   ; " + ", ".join(notes)) if notes else ""))
        k += ins.size
        if count is None and k >= nbytes:
            break
    return out, k


# ----------------------------------------------------------------------------- caves
def scan_caves(pe, orig, cf, minlen=16):
    a, b = pe.text_fo_range()
    d = pe.d
    runs = []
    for m in re.finditer(b"\xcc{%d,}" % minlen, bytes(d[a:b])):
        s, e = a + m.start(), a + m.end()
        prev = orig[s - 1]
        ret = prev == 0xC3 or (s >= 3 and orig[s - 3] == 0xC2)
        nxt = pe.fo2rva(e)
        nf = bool(cf and nxt in cf.rvaset)
        conf = "high" if (ret and nf) else ("med" if (ret or nf) else "low")
        f = cf.func_at(pe.fo2rva(s - 1)) if cf else None
        runs.append(dict(fo=s, size=e - s, conf=conf, prev=f[1] if f else "?", fk=f[2] if f else None,
                         next_is_func=nf))
    return runs


# ----------------------------------------------------------------------------- patch file parsing
def parse_patch(path):
    blocks, cur = [], {}
    for n, raw in enumerate(open(path, encoding="utf8"), 1):
        line = raw.strip()
        if line.startswith(";"):
            continue
        if not line:
            if cur:
                blocks.append(cur)
                cur = {}
            continue
        m = re.match(r"(Find|Old|New|Paste)\s*:\s*([0-9A-Fa-f ]+)$", line)
        if not m:
            die("line %d not understood: %s" % (n, line[:60]))
        h = re.sub(r"\s+", "", m.group(2)).upper()
        if m.group(1) != "Find" and len(h) % 2:
            die("line %d: odd number of hex digits in bytes" % n)
        if "line" not in cur:
            cur["line"] = n
        cur[m.group(1).lower()] = h
    if cur:
        blocks.append(cur)
    return blocks


def sweep_boundaries(pe, data, start_fo, end_fo):
    cap, md = cs_engine()
    rva = pe.fo2rva(start_fo)
    bset = set()
    off = start_fo
    while off < end_fo:
        got = False
        for ins in md.disasm(bytes(data[off:end_fo + 16]), pe.base + pe.fo2rva(off), 0):
            bset.add(off + (ins.address - (pe.base + pe.fo2rva(off))))
            got = True
            last = ins
        if got:
            off = off + (last.address - (pe.base + pe.fo2rva(off))) + last.size
        else:
            off += 1
    return bset


# ============================================================================= commands
def main():
    argv = sys.argv[1:]
    global VER
    exe_arg = c_arg = ver_arg = None
    while argv and argv[0] in ("--exe", "--c", "--ver"):
        if argv[0] == "--exe":
            exe_arg = argv[1]
        elif argv[0] == "--c":
            c_arg = argv[1]
        else:
            ver_arg = argv[1].replace(".", "").replace("v", "")
            ver_arg = {"106": "106", "1060": "106", "110": "110", "1100": "110"}.get(ver_arg)
            if not ver_arg:
                die("--ver must be 106 or 110")
        argv = argv[2:]
    if ver_arg:
        VER = VERSIONS[ver_arg]
    if not argv:
        print(__doc__)
        return 1
    cmd, args = argv[0], argv[1:]
    if cmd in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if cmd == "fetch-c":
        return fetch_c(args[0] if args else VER["url"])

    path = find_exe(exe_arg, ver_arg)
    if not path:
        if os.path.isfile(VER["orig"]):
            print("NOTE: user's bio4.exe not found -> using bundled plain %s exe. Ask the user for THEIR bio4.exe." % VER["label"])
            path = VER["orig"]
        else:
            die("bio4.exe not found. Pass --exe PATH.")
    pe = load_exe(path)
    if not ver_arg:  # auto-detect from the exe, default 1.0.6
        for k, v in VERSIONS.items():
            if len(pe.d) == v["size"] or pe.text["vs"] == v["text_vs"]:
                VER = v
    print("[mode %s]" % VER["label"])
    orig = bytes(open(VER["orig"], "rb").read()) if os.path.isfile(VER["orig"]) else bytes(pe.d)
    cpath = find_c(c_arg)
    need_c = cmd in ("find", "func", "grep", "xref")
    cf = None
    if cpath and (need_c or cmd in ("dis", "caves", "lint", "info", "diff", "asm")):
        cf = CFile(cpath, hdr_va=(VER["hdr"] == "va"), base=pe.base)
        cf.snap(pe, orig)
    elif need_c:
        die("%s not found. Ask the user for it, or run: python3 re4exe.py --ver %s fetch-c  (link: %s)" % (VER["cname"], VER["key"], VER["url"]))
    an = Annot(pe, cf)

    fn = globals().get("cmd_" + cmd.replace("-", "_"))
    if not fn:
        print(__doc__)
        return 1
    return fn(pe, cf, an, orig, path, args) or 0


def fetch_c(url):
    import urllib.request
    import zipfile
    try:
        print("downloading", url)
        if url.lower().endswith(".c"):
            urllib.request.urlretrieve(url, VER["cname"])
            print("saved", VER["cname"], os.path.getsize(VER["cname"]), "bytes")
        else:
            urllib.request.urlretrieve(url, "download.zip")
            with zipfile.ZipFile("download.zip") as z:
                z.extractall(".")
                print("extracted:", [n for n in z.namelist() if n.endswith(".c")] or z.namelist()[:5])
    except Exception as e:
        die("download failed (%s). Tell the user: either upload the C file, or allow the domain "
            "(github.com / objects.githubusercontent.com) in the network settings." % e)
    return 0


def cmd_info(pe, cf, an, orig, path, args):
    d = bytes(pe.d)
    print("exe      :", path)
    print("mode     : %s   (C file %s, headers are %s)" % (VER["label"], VER["cname"], "VA (subtract 0x400000)" if VER["hdr"] == "va" else "RVA"))
    print("size     : %d  (plain %s = %d)%s" % (len(d), VER["label"], VER["size"], "" if len(d) == VER["size"] else "   <-- DIFFERENT SIZE: wrong version/mode? use --ver 106 or --ver 110"))
    print("md5      :", hashlib.md5(d).hexdigest(), "(plain %s original = %s)" % (VER["label"], VER["md5"]))
    print("ImageBase: 0x%X   DllCharacteristics 0x%X (%s)" % (pe.base, pe.dllchar, "ASLR flag ON" if pe.dllchar & 0x40 else "no ASLR"))
    print("sections :")
    for s in pe.secs:
        print("  %-7s RVA 0x%-8X vsize 0x%-8X FO 0x%-8X rawsize 0x%-8X delta(RVA-FO)=0x%X" % (
            s["name"], s["va"], s["vs"], s["ro"], s["rs"], s["va"] - s["ro"]))
    t = pe.text
    print("code cave rule: only CC padding inside .text FO 0x%X..0x%X is a cave. 00-bytes are NEVER a cave." % pe.text_fo_range())
    if cf:
        print("C index  : %d functions, %d named globals (from 'using guessed type' comments); %d C headers were inside CC padding and got snapped to the real start" % (len(cf.rvas), len(cf.globals), cf.moved))
    if len(d) == len(orig):
        n = sum(1 for i in range(0, len(d), 4096) if d[i:i + 4096] != orig[i:i + 4096])
        print("vs Original: %s" % ("IDENTICAL (plain)" if d == orig else "differs (%d 4K-blocks) -> run `diff` to see which patches/caves are already used" % n))
    return 0


def cmd_conv(pe, cf, an, orig, path, args):
    if not args:
        die("usage: conv fo:X | rva:X | va:X")
    for a in args:
        fo, rva = parse_addr(a, pe)
        print(fmt_addr(fo, rva, pe))
    return 0


def cmd_hex(pe, cf, an, orig, path, args):
    fo, rva = parse_addr(args[0], pe)
    n = int(args[1], 0) if len(args) > 1 else 32
    print(" ".join("%02X" % b for b in pe.d[fo:fo + n]))
    return 0


def cmd_find(pe, cf, an, orig, path, args):
    rx = re.compile(args[0], re.I)
    k = 0
    for r, n in zip(cf.rvas, cf.names):
        if rx.search(n):
            print("RVA 0x%-8X FO 0x%-8X %s" % (r, pe.rva2fo(r) or -1, n))
            k += 1
            if k >= 80:
                print("... (more; narrow the regex)")
                break
    if not k:
        print("no function matches")
    return 0


def resolve_func(pe, cf, key):
    hits, m = cf.lookup(key)
    if m:
        fo, rva = parse_addr(key, pe)
        f = cf.func_at(rva)
        return [(f[0], f[1], f[2])] if f else []
    out = []
    for r in hits:
        f = cf.func_at(r)
        out.append((f[0], f[1], f[2]))
    return out


def cmd_func(pe, cf, an, orig, path, args):
    key = args[0]
    maxl = 80
    if "--lines" in args:
        maxl = int(args[args.index("--lines") + 1])
    fl = resolve_func(pe, cf, key)
    if not fl:
        die("no such function")
    if len(fl) > 1:
        print("%d matches, pick one (use rva:X):" % len(fl))
        for r, n, k in fl[:30]:
            print("  RVA 0x%X FO 0x%X %s" % (r, pe.rva2fo(r) or -1, n))
        return 0
    r, n, k = fl[0]
    fo = pe.rva2fo(r)
    end = cf.func_end_rva(k)
    print("== %s | RVA 0x%X | FO 0x%X | next function RVA 0x%X (span ~0x%X incl. padding)" % (n, r, fo, end or 0, (end or r) - r))
    print("   bytes:", " ".join("%02X" % b for b in pe.d[fo:fo + 24]))
    if cf.hdr[k] != r:
        print("   NOTE: the C header says RVA 0x%X but that is CC padding; real first instruction = RVA 0x%X (snapped, +0x%X)" % (cf.hdr[k], r, r - cf.hdr[k]))
    a, b = cf.body(k)
    for i in range(a, min(b, a + maxl)):
        print("%7d| %s" % (i + 1, cf.lines[i]))
    if b - a > maxl:
        print("   ... %d more lines (use --lines N)" % (b - a - maxl))
    if "--dis" in args:
        print("--- disassembly (FO | RVA | bytes | asm ; names) ---")
        span = (end - r) if end else 256
        out, _ = dis(pe, an, fo, min(span, 4096))
        print("\n".join(out))
    return 0


def cmd_grep(pe, cf, an, orig, path, args):
    rx = re.compile(args[0])
    ctx = int(args[args.index("--ctx") + 1]) if "--ctx" in args else 0
    k = 0
    for i, ln in enumerate(cf.lines):
        if rx.search(ln):
            kk = cf.line_to_func(i)
            if kk is None or i < cf.hline[0]:
                continue
            r = cf.rvas[kk]
            print("line %d  in %s  RVA 0x%X FO 0x%X" % (i + 1, cf.names[kk], r, pe.rva2fo(r) or -1))
            for j in range(max(0, i - ctx), min(len(cf.lines), i + ctx + 1)):
                print("      %s" % cf.lines[j])
            k += 1
            if k >= 60:
                print("... stopped at 60 hits (narrow the regex)")
                break
    if not k:
        print("no hits")
    return 0


def cmd_dis(pe, cf, an, orig, path, args):
    if "--func" in args:
        key = args[args.index("--func") + 1]
        fl = resolve_func(pe, cf, key) if cf else []
        if len(fl) != 1:
            die("need exactly one function match (%d found); use rva:X" % len(fl))
        r, n, k = fl[0]
        end = cf.func_end_rva(k)
        fo = pe.rva2fo(r)
        n_b = (end - r) if end else 256
        print("== %s RVA 0x%X (to next function; trailing CC is padding)" % (n, r))
        out, _ = dis(pe, an, fo, min(n_b, 8192))
    else:
        fo, rva = parse_addr(args[0], pe)
        if fo is None:
            die("that address has no bytes in the file (BSS)")
        n_b = int(args[1], 0) if len(args) > 1 else 64
        out, _ = dis(pe, an, fo, n_b)
    print("     FO      RVA  bytes                  asm ; names")
    print("\n".join(out))
    return 0


def cmd_xref(pe, cf, an, orig, path, args):
    fl = resolve_func(pe, cf, args[0])
    if len(fl) != 1:
        die("need exactly one function (%d found); use rva:X" % len(fl))
    tr, tn, _ = fl[0]
    a, b = pe.text_fo_range()
    d = bytes(pe.d)
    print("callers/jumpers of %s (RVA 0x%X)   [raw E8/E9 scan: verify with `dis`]" % (tn, tr))
    k = 0
    for m in re.finditer(b"[\xe8\xe9]", d[a:b - 4], re.S):
        o = a + m.start()
        rel, = struct.unpack_from("<i", d, o + 1)
        if pe.fo2rva(o) + 5 + rel == tr:
            f = cf.func_at(pe.fo2rva(o))
            print("  %s  at FO 0x%X (RVA 0x%X)  in %s" % ("call" if d[o] == 0xE8 else "jmp ", o, pe.fo2rva(o), f[1] if f else "?"))
            k += 1
    if not k:
        print("  none found (called through a table / virtual call? use `grep` on the C file)")
    return 0


def cmd_caves(pe, cf, an, orig, path, args):
    def opt(n, dflt):
        return args[args.index(n) + 1] if n in args else dflt
    minlen = int(opt("--min", 16))
    need = int(opt("--need", 0))
    conf_min = {"high": 3, "med": 2, "low": 1}[opt("--conf", "med")]
    top = int(opt("--top", 25))
    rank = {"high": 3, "med": 2, "low": 1}
    runs = scan_caves(pe, orig, cf, minlen)
    runs = [r for r in runs if r["size"] >= need and rank[r["conf"]] >= conf_min]
    tgt = None
    if "--near" in args:
        tfo, trva = parse_addr(opt("--near", ""), pe)
        tf = cf.func_at(trva) if cf else None
        tgt = (tfo, tf)
        for r in runs:
            r["dist"] = abs(r["fo"] - tfo)
            r["adjacent"] = bool(tf and r["fk"] == tf[2])
        runs.sort(key=lambda r: (not r["adjacent"], r["dist"]))
        print("target FO 0x%X in function %s" % (tfo, tf[1] if tf else "?"))
    else:
        runs.sort(key=lambda r: -r["size"])
    print("free cave runs in THIS exe (CC bytes still intact). conf = how sure it's real padding (ret before + function start after)")
    print("%-9s %-9s %-8s %-5s %-34s %s" % ("FO", "RVA", "size", "conf", "after function", "notes"))
    shown = 0
    for r in runs:
        notes = []
        if tgt and r.get("adjacent"):
            notes.append("ADJACENT to target function (preferred)")
        if tgt and r["dist"] <= 127:
            notes.append("short jmp (EB) reachable")
        print("%-9X %-9X %-8d %-5s %-34s %s" % (r["fo"], pe.fo2rva(r["fo"]), r["size"], r["conf"], r["prev"][:34], " | ".join(notes)))
        shown += 1
        if shown >= top:
            break
    print("\nRules: cave must be CC padding inside .text. NEVER 00 bytes (file alignment tail at FO 0x%X.. is not a cave). "
          "Free = still CC in the exe you passed; other people may have patched the same offsets, so always run `diff` on THEIR exe." % pe.text_fo_range()[1])
    return 0


def cmd_diff(pe, cf, an, orig, path, args):
    d = bytes(pe.d)
    if len(d) != len(orig):
        die("sizes differ (%d vs %d): cannot byte-diff; is the mode (--ver) right?" % (len(d), len(orig)))
    diffs = []
    i = 0
    n = len(d)
    while i < n:
        if d[i:i + 4096] == orig[i:i + 4096]:
            i += 4096
            continue
        for j in range(i, min(i + 4096, n)):
            if d[j] != orig[j]:
                if diffs and j - diffs[-1][1] <= 16:
                    diffs[-1][1] = j + 1
                else:
                    diffs.append([j, j + 1])
        i += 4096
    if not diffs:
        print("IDENTICAL to bio4_Original.exe: no patches applied, every CC cave is free.")
        return 0
    print("%d changed ranges vs bio4_Original.exe  (kind: cave = was CC padding, edit = changed real code/data)" % len(diffs))
    print("%-9s %-6s %-6s %-9s %-28s old -> new" % ("FO", "len", "kind", "section", "near function"))
    for a, b in diffs:
        rva = pe.fo2rva(a)
        s = pe.sec_of_fo(a)
        kind = "cave" if set(orig[a:b]) == {0xCC} else "edit"
        f = cf.func_at(rva) if (cf and rva is not None and s and s["name"] == ".text") else None
        print("%-9X %-6d %-6s %-9s %-28s %s -> %s" % (
            a, b - a, kind, s["name"] if s else "?", (f[1] if f else "")[:28],
            orig[a:min(b, a + 12)].hex().upper() + ("..." if b - a > 12 else ""),
            d[a:min(b, a + 12)].hex().upper() + ("..." if b - a > 12 else "")))
    return 0


def mask_signature(pe, fo, nbytes):
    cap, md = cs_engine()
    rva = pe.fo2rva(fo)
    sig, k = [], 0
    for ins in md.disasm(bytes(pe.d[fo:fo + nbytes + 16]), pe.base + rva):
        b = list(ins.bytes)
        m = [False] * len(b)
        branch = ins.group(cap.CS_GRP_JUMP) or ins.group(cap.CS_GRP_CALL)
        if ins.imm_size and ins.imm_size >= 4 and (branch or 0x400000 <= (struct.unpack_from("<I", ins.bytes, ins.imm_offset)[0]) <= 0x1800000):
            for q in range(ins.imm_offset, ins.imm_offset + ins.imm_size):
                m[q] = True
        elif branch and ins.imm_size:
            for q in range(ins.imm_offset, ins.imm_offset + ins.imm_size):
                m[q] = True
        if ins.disp_size >= 4:
            dv = struct.unpack_from("<I", ins.bytes, ins.disp_offset)[0]
            if 0x400000 <= dv <= 0x1800000:
                for q in range(ins.disp_offset, ins.disp_offset + 4):
                    m[q] = True
        sig += [(x, mm) for x, mm in zip(b, m)]
        k += ins.size
        if k >= nbytes:
            break
    return sig


def cmd_sig(pe, cf, an, orig, path, args):
    fo, rva = parse_addr(args[0], pe)
    n = int(args[1], 0) if len(args) > 1 else 12
    sig = mask_signature(pe, fo, n)
    pat = b"".join((b"." if m else re.escape(bytes([x]))) for x, m in sig)
    rx = re.compile(pat, re.S)
    a, b = pe.text_fo_range()
    print("signature (%d bytes): %s" % (len(sig), " ".join("??" if m else "%02X" % x for x, m in sig)))
    for nm, data in (("your exe", bytes(pe.d)), ("Original", orig)):
        hits = [a + m.start() for m in rx.finditer(data[a:b])]
        print("  %-9s matches: %d %s" % (nm, len(hits), ["0x%X" % h for h in hits[:6]]))
    print("A good anchor matches exactly once. If >1, extend N.")
    return 0


def rel32(frm_rva, to_rva, ilen=5):
    return struct.pack("<i", to_rva - (frm_rva + ilen))


def cmd_jmp(pe, cf, an, orig, path, args):
    f, fr = parse_addr(args[0], pe)
    t, tr = parse_addr(args[1], pe)
    pad = int(args[args.index("--pad") + 1]) if "--pad" in args else 5
    e9 = b"\xE9" + rel32(fr, tr)
    print("E9 rel32 : %s   (from FO 0x%X to FO 0x%X)" % (e9.hex().upper(), f, t))
    d = tr - (fr + 2)
    print("EB rel8  : %s" % (("EB %02X" % (d & 0xFF)) if -128 <= d <= 127 else "out of range (%d)" % d))
    if pad > 5:
        print("hook of %d bytes: %s" % (pad, (e9 + b"\x90" * (pad - 5)).hex().upper()))
    return 0


def cmd_asm(pe, cf, an, orig, path, args):
    try:
        import keystone
    except ImportError:
        die("keystone missing. Run: python3 scripts/setup_env.py")
    fo, rva = parse_addr(args[0], pe)
    src = args[1]

    def sub(m):
        k, v = m.group(1).lower(), int(m.group(2), 16)
        if k == "fo":
            v = pe.fo2rva(v) + pe.base
        elif k == "rva":
            v += pe.base
        return "0x%X" % v
    src = re.sub(r"@(fo|rva|va):([0-9A-Fa-f]+)", sub, src, flags=re.I)
    ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
    try:
        enc, cnt = ks.asm(src, pe.base + rva)
    except keystone.KsError as e:
        die("assembler: %s" % e)
    b = bytes(enc)
    print("bytes (%d): %s" % (len(b), b.hex().upper()))
    cap, md = cs_engine()
    print("round-trip disassembly @ FO 0x%X:" % fo)
    for ins in md.disasm(b, pe.base + rva):
        print("  FO %-7X %-18s %s %s" % (fo + ins.address - pe.base - rva, ins.bytes.hex().upper(), ins.mnemonic, ins.op_str))
    return 0


def cmd_lint(pe, cf, an, orig, path, args):
    cap, md = cs_engine()
    blocks = parse_patch(args[0])
    d = bytes(pe.d)
    ta, tb = pe.text_fo_range()
    errs, warns = [], []
    spans = []
    items = []
    for b in blocks:
        fo = int(b["find"], 16)
        if "paste" in b:
            kind, old, new = "paste", None, bytes.fromhex(b["paste"])
        elif "old" in b and "new" in b:
            kind, old, new = "swap", bytes.fromhex(b["old"]), bytes.fromhex(b["new"])
            if len(old) != len(new):
                errs.append("line %d: Old (%d bytes) and New (%d bytes) differ in length" % (b["line"], len(old), len(new)))
        else:
            errs.append("line %d: block needs Find + (Old+New | Paste)" % b["line"])
            continue
        items.append((b["line"], kind, fo, old, new))
        spans.append((fo, fo + len(new), b["line"]))
    spans.sort()
    for i in range(1, len(spans)):
        if spans[i][0] < spans[i - 1][1]:
            errs.append("blocks at line %d and %d overlap" % (spans[i - 1][2], spans[i][2]))
    paste_ranges = [(fo, fo + len(new)) for _, k, fo, _, new in items if k == "paste"]
    # boundary caches (original code) per function
    bcache = {}

    def orig_boundary(target_fo):
        rva = pe.fo2rva(target_fo)
        f = cf.func_at(rva) if cf else None
        if not f:
            return None
        key = f[0]
        if key not in bcache:
            s = pe.rva2fo(f[0])
            e = pe.rva2fo(cf.func_end_rva(f[2]) or f[0] + 4096)
            bcache[key] = sweep_boundaries(pe, orig, s, e)
        return target_fo in bcache[key]

    print("%-6s %-6s %-9s %-9s %-5s %s" % ("line", "kind", "FO", "RVA", "len", "check"))
    for line, kind, fo, old, new in items:
        n = len(new)
        rva = pe.fo2rva(fo)
        s = pe.sec_of_fo(fo)
        tag = []
        if fo < 0 or fo + n > len(d):
            errs.append("line %d: FO outside file" % line)
            continue
        cur = d[fo:fo + n]
        if kind == "swap":
            if cur == new:
                tag.append("already applied")
            elif cur != old[:n]:
                errs.append("line %d: Old bytes do not match your exe at FO 0x%X (exe has %s, patch says %s). Wrong FO/RVA conversion or different exe version." % (line, fo, cur.hex().upper(), old.hex().upper()))
            if orig[fo:fo + n] != old and cur != new:
                warns.append("line %d: Old differs from bio4_Original.exe (your exe already carries another patch here)" % line)
            if s and s["name"] == ".text":
                off, last = 0, 0
                for ins in md.disasm(orig[fo:fo + n + 16], pe.base + rva):
                    off += ins.size
                    if off >= n:
                        break
                f0 = cf.func_at(rva) if cf else None
                if f0 and n > 1:
                    s0 = pe.rva2fo(f0[0])
                    e0 = pe.rva2fo(cf.func_end_rva(f0[2]) or f0[0] + 4096)
                    for ins in md.disasm(orig[s0:e0], pe.base + f0[0]):
                        if (ins.group(cap.CS_GRP_JUMP) or ins.group(cap.CS_GRP_CALL)) and ins.operands and ins.operands[0].type == cap.x86.X86_OP_IMM:
                            tfo = pe.rva2fo((ins.operands[0].imm & 0xFFFFFFFF) - pe.base)
                            if tfo is not None and fo < tfo < fo + n:
                                errs.append("line %d: the original instruction at FO 0x%X jumps to FO 0x%X, the MIDDLE of the bytes you overwrite (hook cannot be here; pick another site)" % (line, s0 + ins.address - (pe.base + f0[0]), tfo))
                if off != n:
                    errs.append("line %d: Old (%d bytes) cuts an instruction in half (instruction boundary at %d). Extend Old to %d bytes and pad New with 90 (NOP)." % (line, n, off if off < n else off, off))
        else:
            if s is None or s["name"] != ".text" or not (ta <= fo and fo + n <= tb):
                errs.append("line %d: Paste is not inside executable .text (FO 0x%X..0x%X). 00-areas/other sections are not caves." % (line, ta, tb))
            elif cur == new:
                tag.append("already applied")
            elif set(cur) != {0xCC}:
                errs.append("line %d: Paste region at FO 0x%X is not all CC in your exe (something already lives there)." % (line, fo))
            if orig[fo:fo + n] != b"\xCC" * n and cur != new:
                warns.append("line %d: region is not CC padding in bio4_Original.exe (may be data/code!)" % line)
        # inspect new code
        if s and s["name"] == ".text":
            last = None
            ilen_total = 0
            for ins in md.disasm(new, pe.base + rva):
                ilen_total += ins.size
                last = ins
                isbr = ins.group(cap.CS_GRP_JUMP) or ins.group(cap.CS_GRP_CALL)
                if isbr and ins.operands and ins.operands[0].type == cap.x86.X86_OP_IMM:
                    tva = ins.operands[0].imm & 0xFFFFFFFF
                    tfo = pe.rva2fo(tva - pe.base)
                    iof = fo + ins.address - (pe.base + rva)
                    if tfo is None or not (ta <= tfo < tb):
                        errs.append("line %d: %s at FO 0x%X targets VA 0x%X outside .text" % (line, ins.mnemonic, iof, tva))
                        continue
                    inside = [r for r in paste_ranges if r[0] <= tfo < r[1]]
                    if inside:
                        tag.append("%s->own cave 0x%X" % (ins.mnemonic, tfo))
                    else:
                        if orig[tfo] == 0xCC:
                            errs.append("line %d: %s at FO 0x%X jumps into empty CC padding at FO 0x%X" % (line, ins.mnemonic, iof, tfo))
                        else:
                            ok = orig_boundary(tfo)
                            f = cf.func_at(tva - pe.base) if cf else None
                            if ok is False:
                                warns.append("line %d: %s at FO 0x%X targets FO 0x%X (%s) which is NOT an instruction boundary in the original code -> likely wrong return address" % (line, ins.mnemonic, iof, tfo, (f[1] + "+0x%X" % (tva - pe.base - f[0])) if f else "?"))
                            else:
                                tag.append("%s->FO 0x%X %s" % (ins.mnemonic, tfo, ("(" + f[1] + ")") if f else ""))
            if ilen_total != n:
                errs.append("line %d: New bytes do not decode cleanly as x86 (decoded %d of %d bytes)" % (line, ilen_total, n))
            if kind == "paste" and last is not None and not (last.group(cap.CS_GRP_RET) or last.mnemonic == "jmp"):
                warns.append("line %d: cave ends with '%s %s' - it must end with jmp/ret, otherwise execution falls into CC (crash)" % (line, last.mnemonic, last.op_str))
            if kind == "swap" and n >= 5 and new[0] == 0xE9:
                tag.append("hook E9")
        print("%-6d %-6s %-9X %-9X %-5d %s" % (line, kind, fo, rva or 0, n, "; ".join(tag)))
    for w in warns:
        print("WARN :", w)
    for e in errs:
        print("ERROR:", e)
    print("\nRESULT:", "FAIL (%d errors)" % len(errs) if errs else "OK%s" % (" (%d warnings)" % len(warns) if warns else ""))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
