#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""project.py - create and deliver an exe-patch project in the user's README 1.5 layout.

  python3 project.py new   --name "RE4 Foo" [--out .] [--game 106|110]   (106 = 1.0.6 default)
  python3 project.py build --project "./RE4 Foo" --ver V1 [--game 110] [--exe PATH] [--accept-prefix HEX] [--force]
  python3 project.py zip   --project "./RE4 Foo"            -> "RE4 Foo.zip" (ONE zip: V1 / V2 / V3 ... inside)

Layout (one folder per version, old versions are NEVER overwritten):
  <Name>/
    Research.md                      shared log, every fact tagged [verified]/[inferred]/[unknown]
    CHANGELOG.md
    <Name> <latest> <1.0.6|1.1.0> Exe Patch.txt   copy of the newest patch (convenience)
    V1/
      apply_<slug>.py                drag&drop bio4.exe (made by make_apply.py)
      <Name> V1 <1.0.6|1.1.0> Exe Patch.txt  CODES ONLY: Find/Old/New/Paste, nothing else
      <Name> V1 Example.txt          example of the data file the patch reads (if any)
      <slug>_V1.md                   explanation + usage of this version
      <slug>_V1_source_and_tests.zip source + tests of this version
      _src/                          (work folder: tests, scripts; zipped by `build`, not shipped loose)
"""
import os
import re
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
GAMES = {"106": ("1.0.6", 9126456, ""), "110": ("1.1.0", 9135568, "_110")}  # key: (label, exe size, apply suffix)


def slug(name):
    return re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")


def game_of(a, root):
    g = arg(a, "--game")
    if not g and os.path.isfile(os.path.join(root, ".game")):
        g = open(os.path.join(root, ".game")).read().strip()
    g = (g or "106").replace(".", "")
    g = {"106": "106", "1060": "106", "110": "110", "1100": "110"}.get(g)
    if not g:
        sys.exit("--game must be 106 or 110")
    return g


def arg(a, k, d=None):
    return a[a.index(k) + 1] if k in a else d


RESEARCH = """# {name} - Research

Tags: [verified] = checked against the bytes of bio4.exe / the C file, [inferred] = reasoning only, [unknown] = not found yet.
All addresses are File Offsets (FO) unless a line says RVA/VA explicitly.

## Goal
-

## Findings
- [unknown]

## Caves used (FO .. FO, size, why) - keep this list updated so later versions avoid collisions
-

## Not tested in-game
-
"""

MD = """# {name} {ver}

## What it does
-

## How to use
1. Put `apply_{slug}.py` next to Python (or drag `bio4.exe` onto it).
2. Pick `bio4.exe` (version {label}). A backup `bio4.exe.bak` is created.
3. Message: `تم تطبيق الكود بنجاح`.

## Changes in this version
-

## Status
- [unknown] not tested in-game
"""


def cmd_new(a):
    name = arg(a, "--name")
    if not name:
        sys.exit("--name required")
    root = os.path.join(arg(a, "--out", "."), name)
    os.makedirs(os.path.join(root, "V1", "_src"), exist_ok=True)
    g = game_of(a, root)
    open(os.path.join(root, ".game"), "w").write(g)
    for fn, txt in (("Research.md", RESEARCH.format(name=name)), ("CHANGELOG.md", "# CHANGELOG\n\n## V1\n- first version\n")):
        p = os.path.join(root, fn)
        if not os.path.exists(p):
            open(p, "w", encoding="utf8").write(txt)
    v = os.path.join(root, "V1")
    open(os.path.join(v, "%s V1 Example.txt" % name), "w", encoding="utf8").write("")
    open(os.path.join(v, "%s_V1.md" % slug(name)), "w", encoding="utf8").write(MD.format(name=name, ver="V1", slug=slug(name), label=GAMES[game_of(a, root)][0]))
    print("created", root)
    print("next: write  %s  (codes only), then: project.py build --project \"%s\" --ver V1" % (os.path.join(v, "%s V1 %s Exe Patch.txt" % (name, GAMES[g][0])), root))


def strict_codes_only(path):
    for n, raw in enumerate(open(path, encoding="utf8"), 1):
        ln = raw.strip()
        if ln and not re.match(r"^(Find|Old|New|Paste)\s*:\s*[0-9A-Fa-f ]+$", ln):
            sys.exit("Patch.txt must contain codes ONLY (Find/Old/New/Paste). Line %d: %r" % (n, ln[:50]))


def cmd_build(a):
    root = arg(a, "--project")
    ver = arg(a, "--ver", "V1").upper()
    name = os.path.basename(os.path.normpath(root))
    sl = slug(name)
    v = os.path.join(root, ver)
    game = game_of(a, root)
    label, size, suf = GAMES[game]
    patch = os.path.join(v, "%s %s %s Exe Patch.txt" % (name, ver, label))
    if not os.path.isfile(patch):
        sys.exit("missing " + patch)
    strict_codes_only(patch)
    lcmd = [sys.executable, os.path.join(HERE, "re4exe.py"), "--ver", game]
    if arg(a, "--exe"):
        lcmd += ["--exe", arg(a, "--exe")]
    lint = subprocess.run(lcmd + ["lint", patch], capture_output=True, text=True)
    print(lint.stdout[-1500:])
    if lint.returncode != 0 and "--force" not in a:
        sys.exit("lint FAILED - fix the patch first (or --force if you really know why).")
    out = os.path.join(v, "apply_%s%s.py" % (sl, suf))
    cmd = [sys.executable, os.path.join(HERE, "make_apply.py"), patch, out, "--title", "%s %s" % (name, ver), "--size", str(size), "--label", label]
    for i, x in enumerate(a):
        if x == "--accept-prefix":
            cmd += ["--accept-prefix", a[i + 1]]
    r = subprocess.run(cmd, capture_output=True, text=True)
    print(r.stdout or r.stderr)
    if r.returncode:
        sys.exit(1)
    # newest-patch copy in the project root (remove stale copies)
    for f in os.listdir(root):
        if f.endswith("%s Exe Patch.txt" % label):
            os.remove(os.path.join(root, f))
    shutil.copyfile(patch, os.path.join(root, os.path.basename(patch)))
    # source_and_tests.zip
    src = os.path.join(v, "_src")
    zp = os.path.join(v, "%s_%s%s_source_and_tests.zip" % (sl, ver, suf))
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(patch, os.path.basename(patch))
        z.writestr("lint_report.txt", lint.stdout)
        if os.path.isdir(src):
            for dp, _, fs in os.walk(src):
                for f in fs:
                    full = os.path.join(dp, f)
                    z.write(full, os.path.relpath(full, src))
    print("built", ver, "->", out)


def cmd_zip(a):
    root = os.path.normpath(arg(a, "--project"))
    name = os.path.basename(root)
    zp = os.path.join(os.path.dirname(root) or ".", name + ".zip")
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, dn, fs in os.walk(root):
            dn[:] = [d for d in dn if d != "_src"]
            for f in fs:
                full = os.path.join(dp, f)
                z.write(full, os.path.join(name, os.path.relpath(full, root)))
    print("zip:", zp)
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            print("  ", n)


def main():
    a = sys.argv[1:]
    if not a or a[0] not in ("new", "build", "zip"):
        print(__doc__)
        return 1
    {"new": cmd_new, "build": cmd_build, "zip": cmd_zip}[a[0]](a[1:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
