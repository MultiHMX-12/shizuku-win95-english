/* vwf_sites.S - SIZUKU.EXE instructions replaced by calls into vwf.S (szexe.py checks the
 * original bytes first). Routine addresses come in as -D defines from the code build. */
        .intel_syntax noprefix

        .section .at_405ae4, "ax"       /* was: cmp [esp+1Eh],bx */
        call    SAVE1
        .section .at_40618b, "ax"       /* was: test cx,cx / je 4061C1 */
        call    SAVE2
        .section .at_40647e, "ax"       /* was: test ax,ax / je 40649D */
        call    SAVE3

        .section .at_405b24, "ax"       /* was: add word [418A24h],18h */
        call    ADV_X
        .fill   3, 1, 0x90
        .section .at_4061c1, "ax"       /* was: add word [418A24h],18h */
        call    ADV_X
        .fill   3, 1, 0x90
        .section .at_40649d, "ax"       /* was: add word [esp+12h],18h */
        call    ADV_LOCAL
        nop

        .section .at_40d6c2, "ax"       /* timed drawer, was: test cx,cx / je 40D6F9 */
        call    SAVE4
        .section .at_40d6f9, "ax"       /* was: add word [416CB6h],18h */
        call    ADV_T
        .fill   3, 1, 0x90
