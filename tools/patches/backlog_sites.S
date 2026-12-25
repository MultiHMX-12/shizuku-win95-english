/* backlog_sites.S - the log from the wheel and keys (backlog.c, backlog.S) */
        .intel_syntax noprefix

        .section .at_40671b, "ax"       /* key wait, was: test cl,40h / je 406781 */
        jmp     BL_WAIT_HOOK
        .section .at_403b89, "ax"       /* log, was: test byte [41BA98h],4 / je 403BC9 */
        jmp     BL_DOWN_HOOK
        nop
        nop
        nop
        nop
