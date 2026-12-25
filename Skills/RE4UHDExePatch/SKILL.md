---
name: re4uhd-exe-patch
description: Write standalone byte patches for bio4.exe (Resident Evil 4 Ultimate HD 2014) using the decompiled C file. Two modes - 1.0.6 (default, bio4-106.c) and 1.1.0 (bio4-110.c). Use this skill whenever the user asks for an exe patch, hex patch, "Find / Old / New / Paste" codes, a code cave, a hook/jmp, a File Offset, RVA/VA conversion, "باتش exe", "كود كيف", "Cave", or wants a new behavior in bio4.exe (AEV, enemies, items, camera, UI, Em/Ashley/Leon logic) without a DLL. It stops the model from treating zero bytes as a cave, from mixing RVA with File Offset, and from guessing instruction bytes. Use it even if the user only attaches bio4.exe plus the C file and says "make me a patch".
---

# RE4UHDExePatch (re4uhd-exe-patch)

Turns "I want X to happen in bio4.exe" (1.0.6 by default, or 1.1.0 on request) into verified, ready-to-apply exe patches
(File Offsets only) plus a delivery ZIP in the user's project layout (V1 / V2 / V3 ...).

The user (YEMENI) reads Arabic (Gulf dialect mixed with English technical words), works on a phone
and tests everything in-game himself. You do the reverse engineering and the bytes.

## 0. Reply rules (always)
- Reply in the user's language (Arabic by default), short and honest. English for file-format names and technical terms.
- Code comments in English only.
- Offsets: **File Offset (FO) only**. Never show RVA/VA unless he asks for RAM.
- Hex patch format (exact): `Find :` / `Old :` / `New :`. If no need to show old: `Find :` / `Paste :`. Details in `references/patch_format.md`.
- Targeted edits, not rewrites. Deliver a ZIP with the correct folder structure (section 7).
- Tag claims: [verified] (checked on the bytes with the tool), [inferred], [unknown]. Never say a patch "works": it is "not tested in-game" until he says so.
- Never invent a function, offset or byte. If the tools cannot confirm it, say so.

## 1. Modes, inputs and setup
**Two modes. 1.0.6 is the default.** Use 1.1.0 only if the user says so or his exe is 9135568 bytes.
| | 1.0.6 (default) | 1.1.0 |
|---|---|---|
| exe size / md5 | 9126456 / ac6abb25... | 9135568 / 27bb4414... |
| C file | `bio4-106.c` (Hex-Rays 9.x, headers = **RVA**) | `bio4-110.c` (Hex-Rays 7.7, headers = **VA**, subtract 0x400000) |
| C download | https://github.com/user-attachments/files/32160056/1.0.6.zip | https://github.com/BNLOS/re4-research/blob/master/bio4-110.c (raw: raw.githubusercontent.com/BNLOS/re4-research/master/bio4-110.c) |
| bundled plain exe | `assets/bio4_Original.exe` | `assets/bio4_Original_1.1.0.exe` |
| .text size | 0x704E06 | 0x706156 (+0x1350) |
Select with `--ver 106|110` (auto-detected from the exe size when omitted). Offsets, caves and patches of one mode are **never valid in the other**
(1.0.6 and 1.1.0 differ by a step-wise growing delta).
Ask which version he wants when it is not obvious; say which mode you used in the reply.

1. Run `python3 scripts/setup_env.py` (installs capstone + keystone). If pip is blocked, tell the user to allow pypi.org and files.pythonhosted.org.
2. Files needed:
   - **bio4.exe** - the user's exe (ask for it; his may already carry other patches).
   - **the C file of the same version** (`bio4-106.c` or `bio4-110.c`). Ask for it. If he has none, tell him to say so and run
     `python3 scripts/re4exe.py --ver 106 fetch-c` (or `--ver 110`), links in the table above.
     If the download is blocked, ask him to upload the file or allow github.com / raw.githubusercontent.com in the network settings.
   - The bundled `assets/bio4_Original*.exe` files are the **plain, unpatched** exes of each version. Use them only as the reference for
     comparison (what bytes were originally there, where CC padding was). Never hand them back as the user's exe.
3. Every script call: `python3 scripts/re4exe.py [--ver 106|110] [--exe BIO4] [--c C_FILE] <command>`. Files in `/mnt/user-data/uploads` are found automatically.
4. First command of every session: `re4exe.py info` then `re4exe.py diff`. `diff` shows what is ALREADY patched in his exe,
   which caves are taken, and proves it is really 1.0.6 (same size as the original). Different size => wrong mode or wrong exe: stop and ask.

## 2. Addresses (read before converting anything)
- `//----- (004FCF20) -----` headers: **RVA** in bio4-106.c, **VA** in bio4-110.c. Not FO. The tool normalises both to RVA.
- **.text: `FO = RVA - 0xC00` in BOTH versions.** Other sections differ per version: 1.0.6 PSFD00 -0xC00, .rdata/.data -0x1600;
  1.1.0 PSFD00 -0x1A00, .rdata -0x2400, .data -0x2A00. `VA = RVA + 0x400000`.
- **Never subtract by hand.** Use `re4exe.py conv fo:X | rva:X | va:X` (always give the prefix). It is section-aware and says
  "BSS" when the address exists only at runtime (no bytes in the file).
- 1.0.6 only: about 3% of C headers (629) point into the CC padding *before* the first real instruction. The tool snaps them to the real start
  and prints a NOTE. A function the user names may also have no header of its own (merged into the previous one): check the prologue bytes.
- Full tables and pitfalls: `references/address_math.md`.

## 3. What a cave is (the part models get wrong)
A **code cave = a run of `CC` bytes (int3 padding) inside .text** that the compiler left between functions. It is dead space.
- A cave is **never** `00 00 00 ...`. Zero bytes are data / file-alignment tail (e.g. FO 0x705206+ is NOT a cave) and are not executable-safe.
- A cave is never "offset 0", never the end of the file, never `.rdata`/`.data` (not executable).
- Find real caves with `re4exe.py caves --near fo:HOOK --need N` : it scans YOUR exe, so only still-free CC runs appear.
  Prefer `ADJACENT` (padding right after the same function), then `conf high`, then the nearest. `E9 rel32` reaches anywhere in .text.
- Others may patch the same offsets, so there is no list of taken places: `diff` on the user's exe is the truth. Write every cave you use into `Research.md`.
- A hook is a 5-byte `E9 rel32` that overwrites whole original instructions (pad the rest with `90`); the cave replays those instructions,
  does the new work, and jumps back to the instruction after the hook. Cave patterns and register rules: `references/asm_cookbook.md`.
- Variables (flags, counters) go to **BSS** (zero at load, no bytes in the file), not into code caves. Used BSS ranges: `references/caves.md`.
More: `references/caves.md`.

## 4. Workflow (follow in order, do not skip)
1. **Understand** the behavior to change; split into "where is it decided" and "what value/branch to change".
2. **Search the C**: `find REGEX` (function names), `grep REGEX --ctx 3` (fields, constants, strings; shows the enclosing function RVA/FO).
   Struct field names end with their **hex offset**: `hp_324` is `[reg+0x324]`, `r_no_2_FE` is `[reg+0xFE]`. This links C to assembly.
3. **Read the function**: `func NAME --lines 120 --dis` (C body + disassembly with call/global/import names). `__usercall name@<reg>`
   in a C signature tells you which register carries the argument. Globals map to VAs through the `// E224B0: using guessed type` comments.
   `call` targets that are `jmp` thunks are resolved to the real function. `xref NAME` lists callers.
4. **Match C lines to instructions** (fields, constants, calls). Do not trust a C line that you cannot see in the disassembly.
5. **Pick the hook**: whole instructions totalling >= 5 bytes, registers/flags that are dead or that you replay. Print bytes with `hex fo:X N`.
   `sig` only proves uniqueness of a pattern; the patch itself is anchored by FO + the Old bytes.
6. **Pick the cave**: `caves --near fo:HOOK --need SIZE`.
7. **Write the cave** with `asm fo:CAVE "...; ...; jmp @fo:RETURN"` (labels allowed, `@fo:X` inserts a VA). Hook bytes with `jmp fo:HOOK fo:CAVE --pad N`.
8. **Write the patch file** (codes only) and run `re4exe.py lint FILE`. Fix every ERROR. Read every WARN.
9. **Build and deliver** with `scripts/project.py` (section 7).
Worked example that reproduces a real, in-game-checked patch: `references/worked_example.md`.

## 5. Verification checklist (the lint automates most of it)
- Old bytes equal what is in his exe at that FO (otherwise the conversion is wrong or another patch is there).
- Hook cuts no instruction in half; every cave instruction decodes; each cave ends with `jmp`/`ret`.
- Every jump/call lands on an instruction boundary of the original code, never into CC padding or outside .text.
- Paste regions are CC in his exe AND in the original; no overlap with other blocks.
- Absolute addresses in new code assume ImageBase 0x400000 (the exe has the ASLR flag; the user's earlier patches assume the preferred base).
  Say so in the notes; use position-independent code only if asked.
- State plainly what is verified (bytes, decoding, jump targets) and what is not (behavior in-game).

## 6. Typical failures this skill prevents
| Symptom | Cause | Fix |
|---|---|---|
| Model says cave = `000000` or file offset 0 | no knowledge of CC padding | section 3, run `caves` |
| Patch bytes do not match the exe | RVA used as FO, or `-0xC00` applied to .data | `conv` |
| Game crashes / enemy vanishes after patch | return address in the middle of an instruction (lint WARN), clobbered register (v1 chapter-jump used edx while edx held the callee) | replay original instructions; check which registers are live (`references/asm_cookbook.md`) |
| Hook overwrote half an instruction | Old length not on an instruction boundary | lint ERROR, extend Old, pad with 90 |
| Two patches break each other | same cave or BSS used twice | `diff` on the combined exe, Research.md |

## 7. Delivery (user's README rule 1.5)
```
python3 scripts/project.py new   --name "RE4 Foo" --out /mnt/user-data/outputs [--game 110]   # 106 default
# write  "<Name>/V1/<Name> V1 1.0.6 Exe Patch.txt"   (1.1.0: "... V1 1.1.0 Exe Patch.txt")  (CODES ONLY: Find/Old/New/Paste, nothing else)
python3 scripts/project.py build --project "/mnt/user-data/outputs/RE4 Foo" --ver V1
python3 scripts/project.py zip   --project "/mnt/user-data/outputs/RE4 Foo"
```
`build` (add `--exe PATH` for his exe) refuses a patch that fails lint, makes `apply_<slug>.py` (`apply_<slug>_110.py` for 1.1.0) (drag & drop bio4.exe, checks bytes, makes `.bak`,
prints `تم تطبيق الكود بنجاح`), copies the newest patch to the project root and zips sources/tests.
The ZIP is named after the program and holds `V1/ V2/ V3/ ...`, `Research.md`, `CHANGELOG.md`. A new version is a new folder (V2);
never overwrite V1. Put the ZIP in `/mnt/user-data/outputs` and share it with `present_files`.
If the patch is tiny, also paste the Find/Old/New blocks in the reply.

## 8. References (read when needed)
- `references/address_math.md` - RVA / VA / FO, section table, BSS, examples.
- `references/caves.md` - cave theory, how to choose, used regions and BSS.
- `references/workflow_thinking.md` - how to search the C, map fields, read usercall, think about side effects.
- `references/asm_cookbook.md` - hook patterns, register/flag rules, calling game functions, flag-byte pattern.
- `references/patch_format.md` - Find/Old/New/Paste, apply script behavior, reply template.
- `references/pitfalls.md` - lessons learned on this exe.
- `references/worked_example.md` - full run of a real patch with the tool outputs.
- `references/addressing_from_user_readme.md` - the user's own address guide (original text).
