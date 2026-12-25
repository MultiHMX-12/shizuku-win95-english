/* ost.S - register glue for ost.c */
        .intel_syntax noprefix
        .text

/* 0x404741: mov dl,[eax+413B28h]  (eax = BGM number, zero-extended; ecx = 0) */
        .globl ost_hook
ost_hook:
        push    eax
        push    ecx
        push    eax
        call    ost_track
        add     esp, 4
        mov     dl, al
        pop     ecx
        pop     eax
        ret
