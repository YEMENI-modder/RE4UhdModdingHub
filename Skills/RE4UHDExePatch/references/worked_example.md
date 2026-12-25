# Worked example: AEV chapter-jump (reproduces a patch the user already built) - 1.0.6 mode, 1.0.6 offsets

Goal: an AEV event with a non-zero byte at +0x60 ends the chapter and jumps to chapter N (0 = original behavior).
All outputs below were produced by the bundled tools on bio4_Original.exe.

## 1. Find the hook site
```
$ re4exe.py dis fo:2B3BB6 44
 2B3BC4   2B47C4  0FB64835     movzx ecx, byte ptr [eax + 0x35]
 2B3BC8   2B47C8  8B14CDF00CC100  mov edx, dword ptr [ecx*8 + 0xc10cf0]
 2B3BCF   2B47CF  6A00         push 0
 2B3BD1   2B47D1  50           push eax
 2B3BD2   2B47D2  FFD2         call edx          <- dispatcher: eax = AEV data, edx = handler
 2B3BD4   2B47D4  83C408       add esp, 8
 2B3BD7   2B47D7  5D           pop ebp
 2B3BD8   2B47D8  C3           ret
```
Hook = the 5 bytes `6A 00 50 FF D2` (3 whole instructions) at FO 2B3BCF. `sig` of these 5 bytes matches 185 places, so the patch is anchored by
FO + the Old bytes (the apply script checks them), not by a signature. EDX is live (handler), ECX is free -> use ECX.

## 2. Find the cave
```
$ re4exe.py caves --near fo:2B3BCF --need 36 --top 3
2B3A87  41  high  SceAtDataSet_exec 
2B3992  46  high  sceAtPullAtNo
2B3E70  64  high  SceAtNearDoorSearch
```
(The user's v2 used FO 2B1C44, a 348-byte run; any of these also fits 36 bytes. Pick one that is free in the user's exe.)

## 3. Write and encode
```
$ re4exe.py jmp fo:2B3BCF fo:2B1C44
E9 rel32 : E970E0FFFF
```
Cave at FO 2B1C44 (36 bytes), as the tool decodes it:
```
movzx ecx, byte ptr [eax+0x60]    0F B6 48 60
test  cl, cl                      84 C9
jz    +0x12  -> replay            74 12
mov   [0xC64380], cl              88 0D 80 43 C6 00     ; chapter number variable
mov   byte ptr [0xC64311], 1      C6 05 11 43 C6 00 01  ; chapter-end flag
jmp   2B3BD7 (pop ebp / ret)      E9 79 1F 00 00
replay: push 0 / push eax / call edx   6A 00 50 FF D2
jmp   2B3BD4                      E9 6C 1F 00 00
```

## 4. Patch file (codes only)
```
Find : 2B3BCF
Old : 6A 00 50 FF D2
New : E9 70 E0 FF FF

Find : 2B1C44
Paste : 0F B6 48 60 84 C9 74 12 88 0D 80 43 C6 00 C6 05 11 43 C6 00 01 E9 79 1F 00 00 6A 00 50 FF D2 E9 6C 1F 00 00
```

## 5. Lint
```
1  swap   2B3BCF  5   jmp->own cave 0x2B1C44; hook E9
5  paste  2B1C44  36  je->own cave 0x2B1C5E; jmp->FO 0x2B3BD7 (SceAtExecute); jmp->FO 0x2B3BD4 (SceAtExecute)
RESULT: OK
```

## 6. Deliver
`project.py new --name "RE4 AEV Chapter Jump"`, put the patch in `V1/`, `build`, `zip`, share the ZIP.
Status to report: bytes/jumps verified; behavior [unknown] until tested in-game (v2 was not yet confirmed by the user).
