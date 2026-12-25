# RE4UHDExePatch

**English** | [العربية](README.ar.md)

**An AI Skill for Resident Evil 4 UHD exe patches.** Ask your AI assistant for *"make the enemy do X"* or *"hook this function and add Y"* and it produces verified `Find / Old / New / Paste` byte patches for **bio4.exe** (**1.0.6** by default, **1.1.0** optional), using the decompiled C file, with a ready-to-apply script and a `V1 / V2 / V3` project ZIP.

It is not tied to one assistant: it is a standard `SKILL.md` folder with plain Python scripts, so it works with **Claude, Codex and any other AI agent** that can read a skill folder and run Python.

> This Skill was written by **Claude Sonnet 5.5** (Anthropic), directed and tested by **YEMENI**. See [AI transparency](#ai-transparency).

## Why it exists

Given only `bio4.exe` and the C file, an AI usually fails in the same ways: it thinks a code cave is `000000`, it mixes RVA / VA / File Offset, it spends a long time converting addresses, or it hands back RVA patches. This Skill teaches the real rules and gives the AI tools that check the result.

## Features

- **Cave knowledge.** A cave is `CC` padding between functions inside `.text`, never zero bytes. `caves` lists the runs that are still free in **your** exe, nearest to the hook first, with a confidence level.
- **Two modes.** **1.0.6** (default, `bio4-106.c`) and **1.1.0** (`bio4-110.c`). Auto-detected from the exe size, or forced with `--ver 106|110`.
- **Address tools.** `conv` converts File Offset / RVA / VA per section and reports BSS (no bytes in the file). The C headers are normalised (RVA in the 1.0.6 file, VA in the 1.1.0 file; about 3% of the 1.0.6 headers point into padding and are snapped to the real function start).
- **Reading the C.** `find`, `grep`, `func`, `xref`. `dis` disassembles with names for calls, `jmp` thunks, globals and imports. Struct field names end with their hex offset (`hp_324` = `[reg+0x324]`).
- **Writing code.** `asm` (assembler with `@fo:` addresses), `jmp` (hook bytes), `sig` (wildcarded signature + uniqueness test).
- **Checking.** `lint` verifies a patch before delivery: Old bytes match the exe, no instruction is cut, every jump lands on an instruction boundary, caves are free CC, nothing overlaps, no jump targets the middle of a hook. `diff` shows what is already patched compared with the plain exe.
- **Delivery.** `project.py` builds `apply_<name>.py` (drag and drop `bio4.exe`, byte checks, `.bak` backup) and a ZIP named after the program with `V1 / V2 / V3` folders, `Research.md` and `CHANGELOG.md`.
- **Patch format.** `Find :` / `Old :` / `New :` or `Find :` / `Paste :`, File Offsets only.
- **Docs for the AI.** Address math, caves, how to search and think, an assembly cookbook, pitfalls, and a full worked example.

## Install

The Skill is the `re4uhd-exe-patch/` folder (it must contain `SKILL.md`).

| Assistant | How |
|---|---|
| **Claude.ai / Claude app** | Settings > Capabilities > Skills, upload the zip. |
| **Claude Code** | Copy the folder to `~/.claude/skills/`. |
| **Codex and other agents** | Copy the folder to your agent's skills folder, or tell the AI: *"Read re4uhd-exe-patch/SKILL.md and follow it."* |

Scripts need **Python 3**, `capstone` and `keystone-engine` (`python3 scripts/setup_env.py` installs them).

## What you give the AI

1. Your **bio4.exe** (the version you want to patch).
2. The matching C file: `bio4-106.c` or `bio4-110.c`. If you do not have it, the AI runs `fetch-c`:
   - 1.0.6: https://github.com/user-attachments/files/32160056/1.0.6.zip
   - 1.1.0: https://github.com/BNLOS/re4-research/blob/master/bio4-110.c

The Skill already contains the plain, unpatched exe of each version, used only for comparison.

## Examples

Just ask:

```text
Make a patch that ... in bio4.exe 1.0.6
Use 1.1.0 mode and hook em09_R1_Wait
Show me free caves near this function
Check this Find / Old / New patch file
```

Or use the command line (from `scripts/`):

```bash
python3 re4exe.py info
python3 re4exe.py conv rva:4FCF20 fo:2A058
python3 re4exe.py func em09_R1_Wait --dis
python3 re4exe.py caves --near fo:26041 --need 40
python3 re4exe.py --ver 110 diff
python3 re4exe.py lint "RE4 Foo V1 1.0.6 Exe Patch.txt"
python3 project.py new --name "RE4 Foo" [--game 110]
```

## Project layout

```
re4uhd-exe-patch/
  SKILL.md              instructions the AI reads
  README.md / README.ar.md / LICENSE
  scripts/              re4exe.py (tools), project.py (V1/V2/V3 ZIP), make_apply.py, setup_env.py
  references/           address math, caves, workflow, asm cookbook, patch format, pitfalls, worked example
  assets/               bio4_Original.exe (1.0.6), bio4_Original_1.1.0.exe (plain, for comparison)
```

## Testing status

- **Checked with the tools:** address conversion, C-file headers of both versions, cave scanning, disassembly, assembling, `lint`, and the full project build in both modes. A known patch (AEV chapter jump) was rebuilt byte for byte and passes `lint`.
- **Not tested in game:** every patch is "not tested in game" until you test it. The tools prove bytes, decoding and jump targets, not behavior.
- **Not tried with every AI model.** Report anything an assistant does wrong with the Skill.
- Offsets and caves of 1.0.6 and 1.1.0 are never interchangeable. There is no list of "taken" caves: other people patch the same offsets, so `diff` on the exe you give the AI is the only truth.

## Credits

- **YEMENI**: direction, the address and delivery rules, the real files, and all in-game testing.
- **BNLOS** and the `re4-research` repository for `bio4-110.c`.
- **Resident Evil 4** belongs to **Capcom**. `assets/bio4_Original*.exe` are Capcom's executables, bundled only so the tools can compare against the unpatched bytes. This is an unofficial fan modding tool, not affiliated with Capcom or Anthropic.

### AI transparency

This Skill, its scripts and its documentation were designed and written by **Claude Sonnet 5.5** (Anthropic's AI assistant). **YEMENI** directed the work with technical instructions, supplied the C files, the exe files and his project rules, made the design decisions, and tests the results.

If you are the owner of any bundled file and want a credit corrected or a file removed, please open an Issue on this repository.

## License

The code and documentation are released under the **MIT License** (see [LICENSE](LICENSE)), Copyright (c) 2026 YEMENI.
The files `assets/bio4_Original*.exe` are Capcom's and are **not** covered by the MIT license.
