/* ost_sites.S - SIZUKU.EXE instructions replaced for the soundtrack choice (szexe.py checks
 * the original bytes first). */
        .intel_syntax noprefix

        .section .at_404741, "ax"       /* was: mov dl,[eax+413B28h] */
        call    OST_HOOK
        nop
        .section .at_407bce, "ax"       /* was: push 40ADE0h (settings dialog procedure) */
        .byte   0x68
        .long   SETTINGS_PROC
        .section .at_4029f4, "ax"       /* was: call 404B60h (Coming soon teaser) */
        call    OST_TEASER_MUSIC
