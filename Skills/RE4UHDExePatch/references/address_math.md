# Address math for bio4.exe (1.0.6 default, 1.1.0 optional; verified on the plain exes)

ImageBase = 0x400000. `VA = RVA + 0x400000`. The C file headers `//----- (RVA) -----` are RVA.

| Section | RVA start | FO start | Raw size | FO = |
|---|---|---|---|---|
| .text | 0x1000 | 0x400 | 0x705000 (VirtualSize 0x704E06) | RVA - 0xC00 |
| PSFD00 | 0x706000 | 0x705400 | 0x3600 | RVA - 0xC00 |
| .rdata | 0x70A000 | 0x708A00 | 0xE8000 | RVA - 0x1600 |
| .data | 0x7F2000 | 0x7F0A00 | 0x56200 | RVA - 0x1600 (only the first 0x56200 bytes) |
| .idata | 0x130C000 | 0x846C00 | 0x2000 | RVA - 0xAC5400 |
| .rsrc | 0x130E000 | 0x848C00 | 0x2800 | RVA - 0xAC5400 |
| .reloc | 0x1311000 | 0x84B400 | 0x67400 | RVA - 0xAC5C00 |

Direct: `FO = VA - 0x400C00` and `VA = FO + 0x400C00`, **only for .text and PSFD00**.

## 1.1.0 section table (verified on bio4_1_1_0_.exe, md5 27bb4414d2f9903a7b61ef08019310b0)
| Section | RVA start | FO start | Raw size | FO = |
|---|---|---|---|---|
| .text | 0x1000 | 0x400 | 0x706200 (VirtualSize 0x706156) | RVA - 0xC00 (**same as 1.0.6**) |
| PSFD00 | 0x708000 | 0x706600 | 0x3600 | RVA - 0x1A00 |
| .rdata | 0x70C000 | 0x709C00 | 0xE6A00 | RVA - 0x2400 |
| .data | 0x7F3000 | 0x7F0600 | 0x58A00 | RVA - 0x2A00 |
| .idata / .rsrc | 0x1310000 / 0x1312000 | 0x849000 / 0x84B000 | 0x2000 / 0x2800 | RVA - 0xAC7000 |
| .reloc | 0x1315000 | 0x84D800 | 0x67600 | RVA - 0xAC7800 |
So the "-0xC00" rule is right for .text in both versions and wrong for everything after it. BSS in 1.1.0: RVA 0x84BA00 .. 0x130F084.
C headers: bio4-110.c headers are VAs (`//----- (0041D7E0)` = RVA 0x1D7E0). All 18,639 were checked: 0 point into padding (no snapping needed).
Convert 1.0.6 -> 1.1.0 functions never by arithmetic: the delta is not constant (finally +0x1350 in .text size). Re-find by name in the other C file.

## BSS (runtime-only memory, 1.0.6 numbers)
`.data` VirtualSize is 0xB197E4 but only 0x56200 bytes exist in the file. Everything from RVA 0x848200 up to 0x130B7E4
(VA 0xC48200 .. 0x170B7E4) is zero-filled at load: **no File Offset exists**. `conv` prints "BSS". Use it for variables
(flags, counters, pointers); you cannot "paste" initial values there, they start as 0.

## Examples (all checked with `conv`)
- RVA 004FCF20 -> FO 4FC320 -> VA 8FCF20.
- FO 2A058 -> RVA 2AC58 -> VA 42AC58.
- VA C64311 -> RVA 864311 -> BSS (m_chapter_end_1 flag, a runtime variable).
- RVA 1000100 -> VA 1400100 -> BSS.
- MercMin: VA C12BD0 -> RVA 812BD0 (.data) -> FO 8115D0. Applying `-0xC00` here is wrong (gives 8125D0).

## How to recognise what kind of number you were given
- 8 hex digits, 0x4xxxxx..0x17xxxxx: a VA (e.g. in a DLL or IDA comment).
- 6 digits or less than 0x1379000 plus "base added" in code: RVA.
- The user's own offsets are FO. If unsure: `hex fo:X 16` and see whether the bytes look like the instruction you expect.
- Never trust a number from another exe version (1.1.0 / other md5): re-find it with a signature (`sig`).

## Header quirk
About 3% of the C headers point into the `CC` bytes before the real function start (+0x10/+0x20/+0x30). `re4exe.py` snaps
them to the first non-CC byte and prints a NOTE. If you work by hand, always read the bytes at the FO first.
