# Lessons learned on this exe (from the user's projects)

1. **Cave is not 000000.** Padding is CC. `00` areas and the file tail are not usable. Always run `caves`.
2. **RVA vs VA vs FO.** C headers are RVA. `-0xC00` is only for .text/PSFD00; .data/.rdata use `-0x1600`. BSS has no FO.
3. **Verify old bytes after every conversion.** Expected: original code or CC. Otherwise the conversion is wrong.
4. **Do not reuse offsets between 1.0.6 and 1.1.0 (the skill has two modes).** Example: em09_R1_Wait is FO 0x26030 in 1.0.6 and FO 0x26100 in 1.1.0.
   **Do not reuse offsets from other builds.** 1.1.0 differs from 1.0.6 by a step-wise growing delta (up to 4944 bytes in .text);
   IDA comment VAs in the 1.1.0 dump were off by 0x600/0xD0. Some "1.0.6" exes have other md5 values: check `info`/`diff`.
5. **A VA estimate that is off by 0xD0 made a cave call the middle of a function** (em09 Attack Range). Lint warns when a jump target is
   not an instruction boundary. Treat that warning as an error.
6. **Registers in caves**: the first AEV chapter-jump cave used EDX while EDX still held the call target; it failed in-game. Read forward.
7. **DLL addresses**: in Qingsheng-style DLLs an 8-digit address is a VA, a 6-digit address with `base +` is an RVA. Convert, then compare
   the old bytes with the exe.
8. **Patches collide.** Other people (and older patches) use the same caves and BSS addresses. Never assume a place is free: `diff` the exe you were given and search it for the BSS address you want.
9. **Function tables**: changing the table entries at runtime (em09 move table) can replace a patch of the code.
10. **Test a tool on a known case before trusting it** (a disassembly window of 0x400 bytes once cut big functions). Use the worked example.
11. **Do not attribute a purpose to a patch or function without evidence.** Tag [inferred]/[unknown].
12. **ASLR flag is set (0x8140)** but all earlier patches assume ImageBase 0x400000. Say so; do not silently change that assumption.
13. **Not tested in-game** is the default status of anything you deliver.
14. The user edits the Editor (.cs) himself: never touch it.
