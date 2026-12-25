/* page.S - register glue for page.c (page_sites.S) */
        .intel_syntax noprefix
        .text

/* 0x40D83F in FUN_0040d790, was: jmp 40BEA0h (the wait is over) */
        .globl page_wait_hook
page_wait_hook:
        pushad
        call    page_after_wait
        popad
        push    0x40BEA0
        ret

/* 0x40D5F3, timed drawer "p", was: cmp [41BDC4h],bx  (esi: just after the "p") */
        .globl page_skip_hook
page_skip_hook:
        pushad
        push    esi
        call    page_skip
        add     esp, 4
        popad
        cmp     word ptr [0x41BDC4], bx
        ret

/* 0x405A17, instant drawer "p", was: mov [41AAE8h],cx */
        .globl page_instant_hook
page_instant_hook:
        mov     word ptr [0x41AAE8], cx
        pushad
        push    esi
        call    page_instant
        add     esp, 4
        popad
        ret
