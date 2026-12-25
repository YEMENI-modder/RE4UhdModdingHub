#!/usr/bin/env python3
"""make_apply.py  -  يولّد سكربت تطبيق (apply .py) من ملف "<Name> vX 1.0.6 Exe Patch.txt"

usage:
  python3 make_apply.py "RE4 AVL Standalone V8 1.0.6 Exe Patch.txt" apply_v8.py --title "RE4 AVL Standalone V8" \
        [--accept-prefix 60E8000000005D81ED06BC6C00] [--size 9126456] [--label 1.1.0 with --size 9135568]

صيغة ملف الأكواد (الأكواد فقط، بدون أي كلام):
  Find : <FO hex>          Find : <FO hex>
  Old  : <bytes hex>       Paste : <bytes hex>
  New  : <bytes hex>
  (سطر فارغ بين الكتل. الأسطر التي تبدأ بـ ; تُتجاهل)

السكربت المولَّد (قاعدة المشروع):
  - يُرمى عليه bio4.exe (drag & drop) أو يُشغَّل بدون معاملات فيفتح متصفح الملفات لاختيار bio4.exe.
  - يتحقق من كل البايتات قبل أي كتابة، وينشئ نسخة احتياطية <exe>.bak، ثم يعدّل الملف نفسه.
  - عند النجاح تظهر رسالة: "تم تطبيق الكود بنجاح". كل العناوين File Offset.
  - --accept-prefix: بادئة بايتات لكود قديم مسموح بالكتابة فوقه (مثلاً نسخة AVL أقدم).
"""
import re
import sys


def parse(path):
    blocks, cur = [], {}
    for raw in open(path, encoding="utf8"):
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
            raise SystemExit("سطر غير مفهوم: " + line[:60])
        cur[m.group(1).lower()] = re.sub(r"\s+", "", m.group(2)).upper()
    if cur:
        blocks.append(cur)
    for b in blocks:
        if "find" not in b or not ("paste" in b or ("old" in b and "new" in b)):
            raise SystemExit("كتلة ناقصة: %r" % list(b))
    return blocks


TEMPLATE = r'''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""__TITLE__  -  تطبيق الباتش على bio4.exe 1.0.6   (File Offsets)

الاستخدام:
  1) اسحب bio4.exe وارمِه على هذا الملف، أو
  2) شغّل الملف بدون معاملات فيُفتح متصفح الملفات: اختر bio4.exe.
يتحقق من البايتات قبل الكتابة، ويحفظ نسخة احتياطية bio4.exe.bak، ثم يعدّل الملف نفسه.
خيارات: --force يتجاوز فحوص الحجم والبايتات، --check فحص فقط بدون كتابة.
"""
import os
import shutil
import sys

TITLE = __TITLE_REPR__
EXPECTED_SIZE = __SIZE__
ACCEPT_PREFIXES = [bytes.fromhex(h) for h in __PREFIXES__]
BLOCKS = __BLOCKS__   # (kind, FO, old, new)   kind = "swap" | "paste"


def plan(d, force):
    """يرجع (قائمة كتابات، قائمة رسائل). يرمي ValueError عند أي بايتات غير متوقعة."""
    writes, notes = [], []
    for kind, fo, old, new in BLOCKS:
        n = len(new)
        if fo + n > len(d):
            raise ValueError("العنوان %X خارج الملف" % fo)
        cur = bytes(d[fo:fo + n])
        if cur == new:
            notes.append("%X: مطبّق سابقاً" % fo)
            continue
        if kind == "swap":
            ok = cur == old[:n]
            why = "بايتات غير متوقعة (الأصل %s، الموجود %s)" % (old.hex().upper(), cur.hex().upper())
        else:
            ok = set(cur) == {0xCC} or any(cur.startswith(p) for p in ACCEPT_PREFIXES)
            why = "المنطقة ليست فارغة (CC) وليست كوداً قديماً معروفاً"
        if not ok and not force:
            raise ValueError("%X: %s" % (fo, why))
        writes.append((fo, new))
        notes.append("%X: %d بايت" % (fo, n))
    return writes, notes


def apply(path, force=False, check=False):
    d = bytearray(open(path, "rb").read())
    if d[:2] != b"MZ":
        raise ValueError("الملف ليس exe")
    if EXPECTED_SIZE and len(d) != EXPECTED_SIZE and not force:
        raise ValueError("حجم الملف %d وليس %d (bio4.exe 1.0.6). استخدم --force لتجاوز هذا الفحص" % (len(d), EXPECTED_SIZE))
    writes, notes = plan(d, force)
    if check:
        return "فحص فقط، لم يُكتب شيء.\n" + "\n".join(notes)
    if not writes:
        return "كل الأكواد مطبّقة سابقاً، لم يتغير شيء."
    bak = path + ".bak"
    if not os.path.exists(bak):
        shutil.copyfile(path, bak)
    for fo, new in writes:
        d[fo:fo + len(new)] = new
    open(path, "wb").write(d)
    return "تم تطبيق الكود بنجاح\n%s\nنسخة احتياطية: %s\n%s" % (TITLE, os.path.basename(bak), "\n".join(notes))


def ask_path():
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        p = filedialog.askopenfilename(title="اختر bio4.exe", filetypes=[("bio4.exe", "*.exe"), ("All", "*.*")])
        root.destroy()
        return p
    except Exception:
        return input("bio4.exe path: ").strip().strip('"')


def show(ok, text):
    print(text)
    try:
        import tkinter
        from tkinter import messagebox
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        (messagebox.showinfo if ok else messagebox.showerror)(TITLE, text)
        root.destroy()
    except Exception:
        pass


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force, check = "--force" in sys.argv, "--check" in sys.argv
    path = args[0] if args else ask_path()
    if not path:
        return 1
    try:
        msg = apply(path, force, check)
    except Exception as e:
        show(False, "فشل التطبيق، لم يُكتب شيء:\n%s" % e)
        return 2
    show(True, msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


def main():
    a = [x for x in sys.argv[1:]]
    if len(a) < 2:
        print(__doc__)
        return 1
    src, out = a[0], a[1]
    title = "patch"
    size = 0
    prefixes = []
    label = "1.0.6"
    i = 2
    while i < len(a):
        if a[i] == "--title":
            title = a[i + 1]
            i += 2
        elif a[i] == "--accept-prefix":
            prefixes.append(a[i + 1].replace(" ", ""))
            i += 2
        elif a[i] == "--size":
            size = int(a[i + 1])
            i += 2
        elif a[i] == "--label":
            label = a[i + 1]
            i += 2
        else:
            raise SystemExit("خيار غير معروف: " + a[i])
    blocks = []
    for b in parse(src):
        fo = int(b["find"], 16)
        if "paste" in b:
            blocks.append(("paste", fo, b"", bytes.fromhex(b["paste"])))
        else:
            blocks.append(("swap", fo, bytes.fromhex(b["old"]), bytes.fromhex(b["new"])))
    body = ",\n    ".join("(%r, 0x%X, bytes.fromhex(%r), bytes.fromhex(%r))" % (k, fo, o.hex().upper(), n.hex().upper())
                          for k, fo, o, n in blocks)
    code = (TEMPLATE.replace("__TITLE__", title).replace("__TITLE_REPR__", repr(title))
            .replace("__SIZE__", str(size)).replace("__PREFIXES__", repr(prefixes))
            .replace("__BLOCKS__", "[\n    " + body + ",\n]")).replace("bio4.exe 1.0.6", "bio4.exe " + label)
    open(out, "w", encoding="utf8").write(code)
    print("written", out, len(blocks), "blocks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
