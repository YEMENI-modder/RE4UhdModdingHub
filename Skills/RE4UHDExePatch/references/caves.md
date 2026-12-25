# Code caves in bio4.exe 1.0.6

## Definition
Cave = a run of `CC` (int3) bytes between functions inside .text (FO 0x400 .. 0x705206). Dead space; safe to overwrite.
Statistics of the plain exe: 22,591 runs of >= 4 CC bytes (1.67 MB). Biggest: FO 0x6C370E, 223,894 bytes.

NOT caves: `00` runs (data, alignment tail after FO 0x705206), anything in .rdata/.data/.idata, the end of the file, "offset 0".
A CC run is only trustworthy when a `ret` (C3 / C2 xx xx) is right before it and a function starts right after it
(`conf high`); `low` runs usually sit after data/jump tables - do not use them.

## Choosing one
1. `re4exe.py caves --near fo:HOOK --need N [--top 10]`
2. Order of preference: ADJACENT (padding of the same function) > high confidence nearby > big block.
3. The cave must be free in the USER's exe (the tool scans his exe, so used spots no longer show).
4. Plan size first: bytes of new code + replayed instructions + jmp back (5). Add a little slack; do not fill a run to the last byte.
5. Several scattered caves are fine: a cave may end with `E9` to another cave.
6. Record `FO start..end` in Research.md.

## Other people use the same offsets
Many people write patches for this exe and they often use the same caves. There is no list of "taken" places: the only truth is the exe the
user gives you. Run `diff` first; a cave is free only if it is still CC there. If the user says other patches will be applied together,
ask for that exe (or the patch files) and run `diff` again after merging.

## BSS variables
Pick an address in BSS (see address_math.md), then byte-search the user's exe for its 4-byte little-endian VA: if it appears, something already
uses it - choose another. Keep the chosen addresses in Research.md.

## Hook site rules
- Overwrite whole instructions only; length >= 5 for `E9`. Pad leftovers with `90`.
- No other jump in the function may target the middle of the overwritten bytes (the lint checks this).
- A 2-byte `EB rel8` hook can only reach +/-127 bytes: use it when a cave is that close; otherwise find a >=5 byte site.
