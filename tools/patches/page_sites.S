/* page_sites.S - page breaks inside a text block (page.c, page.S) */
        .intel_syntax noprefix

        .section .at_40d83f, "ax"       /* was: jmp 40BEA0h */
        jmp     PAGE_WAIT_HOOK
        .section .at_40d5f3, "ax"       /* was: cmp [41BDC4h],bx */
        call    PAGE_SKIP_HOOK
        nop
        nop
        .section .at_405a17, "ax"       /* was: mov [41AAE8h],cx */
        call    PAGE_INSTANT_HOOK
        nop
        nop
