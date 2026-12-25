/* lang.S - new PE entry point: lang_init (lang.c), then the game's own entry */
        .intel_syntax noprefix
        .text

        .globl lang_entry
lang_entry:
        call    lang_init
        jmp     orig_entry
