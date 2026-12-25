#!/usr/bin/env python3
"""setup_env.py - install/check the libraries RE4UHDExePatch needs.

usage: python3 setup_env.py
Installs: capstone (disassembler), keystone-engine (assembler).
Falls back to objdump for `dis` if capstone cannot be installed.
"""
import importlib, shutil, subprocess, sys

NEED = [("capstone", "capstone"), ("keystone", "keystone-engine")]


def has(mod):
    try:
        importlib.import_module(mod)
        return True
    except Exception:
        return False


def pip(pkg):
    for extra in (["--break-system-packages"], []):
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", pkg] + extra,
                           capture_output=True, text=True)
        if r.returncode == 0:
            return True
    print(r.stderr.strip()[-300:])
    return False


def main():
    ok = True
    for mod, pkg in NEED:
        if has(mod):
            print("[ok]      %s" % mod)
            continue
        print("[install] %s ..." % pkg)
        if pip(pkg) and has(mod):
            print("[ok]      %s" % mod)
        else:
            ok = False
            print("[FAILED]  %s  (network blocked? tell the user to allow pypi.org / files.pythonhosted.org)" % mod)
    print("objdump:", shutil.which("objdump") or "not found (only needed if capstone is missing)")
    print("python :", sys.version.split()[0])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
