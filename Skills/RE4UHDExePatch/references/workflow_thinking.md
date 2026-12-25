# How to search and think (bio4-106.c + disassembly)

## Reading the C
- Check which mode you are in (`info`): bio4-106.c headers are RVA, bio4-110.c headers are VA; the tool normalises both. Never carry an FO from one version to the other: find the same function by NAME in the other mode and re-derive the bytes.
- Header: `//----- (RVA) -----` then the signature. `__usercall name@<eax>(cEm10 *a1@<esi>)` = argument `a1` arrives in ESI, result in EAX.
  `__thiscall` = `this` in ECX; `__cdecl` = stack args, caller cleans (`add esp, N`).
- Field names carry the **hex** offset: `hp_324` = +0x324 (int16), `hp_max_326` = +0x326, `r_no_2_FE` = +0xFE, `Motion_1D8` = +0x1D8,
  `pFile_380` = +0x380. Search the disassembly for `[reg + 0x324]`. (Verified on em09_R0_Init: `mov word ptr [esi+0x324], ax`.)
- Pointer arithmetic in the C is often in DWORD units: `*((_DWORD *)a1->pFile_380 + 7)` is `[eax + 0x1C]`. `(char *)p + n` is bytes.
- Globals: `// E224B0: using guessed type int WPadMode;` gives VA 0xE224B0 for `WPadMode`. `dis` already annotates these.
- Function pointer tables (`wep02_r2_move_tbl[idx](pEm)`) compile to `call edx` / `call dword ptr [reg*4+table]`: no `E8` to find, use `grep`
  on the table name, and remember a table entry can be patched in memory instead of the code.
- `j_Name` calls are `jmp` thunks; `dis` shows `thunk->Name`.
- Hex-Rays may reorder code, invert conditions (`if(!x)` vs `jne`), merge inlined helpers, use `LOBYTE/HIWORD`. Trust the bytes over the C.
- The C is a decompile: not every function has a header of its own; some are merged (check the prologue `55 8B EC`, `83 EC`).

## Routine
1. Write down the exact behavior change as a before/after sentence.
2. `grep` for the field / constant / string / state name; list the candidate functions (RVA, FO).
3. For each candidate: `func NAME --lines 150 --dis`. Decide which function actually decides the behavior (Init, Move, Hit, Exit...).
4. Prefer the smallest patch: change an immediate, flip a `jcc` (74<->75, 7C<->7D...), NOP a call, or redirect a table entry, before writing a cave.
5. For each C line you rely on, find its instructions. Write the mapping in Research.md ([verified] only if you saw both).
6. Ask: who else calls this function (`xref`)? what other state depends on it (flags, counters, timers, save data)? what happens on the
   `else`/error path? Do not silently break the other callers.
7. Check registers: from the hook site read forward until each of eax/ecx/edx/esi/edi/ebx is overwritten or the function returns.
   Only registers that are written before being read are free.
8. Build, lint, `diff`, describe what is verified and what is not.

## When something does not fit
- Old bytes differ: wrong exe, wrong conversion, or someone patched it. Run `diff`.
- Function not found by name: search a field or string used inside it, or `xref` from a known caller.
- The user knows an offset from another tool (DLL, IDA): convert with `conv`, then `hex` and compare to the C.
- Anything still unclear: tag it [unknown] and say what test the user can do in-game.
