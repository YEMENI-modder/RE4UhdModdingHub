# Assembly cookbook for bio4.exe patches (x86-32, MSVC code)

Use `re4exe.py asm fo:CAVE "...; ...; jmp @fo:RETURN"` (keystone). `@fo:X` / `@rva:X` / `@va:X` insert a VA. Labels work.

## 1. Smallest patches (no cave)
- Change an immediate / constant byte in place (same length).
- Flip a branch: `74 xx` je <-> `75 xx` jne, `7C/7D`, `7E/7F`, `72/73`, `76/77`; always branch: `EB xx`; never: `90 90`.
- NOP a call: `E8 rel32` -> `90 90 90 90 90` (check the `add esp,N` after it and the return value use).

## 2. Hook + cave (standard)
```
hook (at FO H, overwrites whole instructions, >= 5 bytes):   E9 <rel32 to cave>  [90 ...]
cave (CC padding):  <new logic>
                    <replay of the overwritten original instructions>
                    jmp <first instruction after the hook>
```
- Compute the hook: `re4exe.py jmp fo:H fo:CAVE --pad LEN`.
- The replayed instructions must be re-encoded for the new address if they are relative (call/jmp/jcc); `asm` handles it when you write them
  with `@fo:TARGET`. Instructions with absolute addresses need no change.
- Cave ends with `jmp`/`ret`. Never fall into the following CC.

## 3. Flag-byte pattern (used by the user's confirmed patches aev_ita / aev_chain / aev_osd)
```
movzx ecx, byte ptr [eax+0x60]    ; read a per-object flag/field (0 = feature off)
test  cl, cl
jz    normal                       ; 0 -> original behavior untouched
...custom work...                  ; nonzero -> new behavior
jmp   @fo:AFTER
normal:
<replay original>
jmp   @fo:AFTER_HOOK
```
Zero must always mean "original behavior" so existing data/maps keep working.

## 4. Registers, flags, stack
- Do not assume eax/ecx/edx are free. Read forward from the hook until each is written. (AEV chapter-jump v1 failed in-game because the
  cave used EDX, which still held the function pointer called right after the hook; v2 used ECX.)
- If the hook sits between `cmp`/`test` and its `jcc`, flags are live: replay the compare after your code, or `pushfd` ... `popfd`.
- Need many registers: `pushad` ... `popad` (and `pushfd/popfd`). Keep the stack balanced on every path.
- cdecl: caller pops args (`add esp, N`). thiscall: `ecx = this`. usercall: see `@<reg>` in the C signature.
- Calling a game function from the cave: push args, `call @fo:FUNC` (assembler makes the rel32), then clean the stack per its convention.

## 5. Floats (x87)
RE4 uses x87 (`fld`, `fstp`, `fcomp`, `fnstsw ax`, `test ah, 0x41`). Keep the FPU stack balanced; constants live in .rdata - find the existing
constant (`dis` shows it as a global) instead of inventing one, or store your own float bytes in BSS/cave data.

## 6. Data
- Variables: BSS addresses (VA), zero at load. Choose a free address (see caves.md), write it in Research.md.
- Constants/tables you need initialised: put them in the cave after the code (code jumps over them) and reference by VA.
- ImageBase: absolute addresses assume 0x400000 (same as all earlier patches). Mention it.

## 7. Size checks
Hook >= 5 bytes; cave size = new code + replay + 5. `lint` verifies decoding, targets, CC-ness and overlaps.
