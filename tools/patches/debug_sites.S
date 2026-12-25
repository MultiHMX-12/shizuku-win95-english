/* debug_sites.S - SIZUKU.EXE instructions replaced for the Debug menu (szexe.py checks the
 * original bytes first). */
        .intel_syntax noprefix

        .section .at_4067af, "ax"       /* was: call 40C180h (right-click menu, key wait) */
        call    DBG_RCLICK
        .section .at_40c817, "ax"       /* was: call 40C180h (right-click menu, choice) */
        call    DBG_RCLICK
        .section .at_4072d6, "ax"       /* was: mov [esp+28h],407470h (WNDCLASS.lpfnWndProc) */
        .byte   0xC7, 0x44, 0x24, 0x28
        .long   DBG_WNDPROC
