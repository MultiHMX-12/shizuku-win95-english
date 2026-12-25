/* vwf.S - register glue for vwf.c, reached by the calls vwf_sites.S writes over the game's
 * instructions. Each routine does what the replaced instructions did (flags included) and
 * preserves every register they did not set. */
#include "game.h"
        .intel_syntax noprefix
        .text

/* live text 0x405AE4: cmp [esp+1Eh],bx  (code in the caller's frame; bx = 0).
 * voice_code plays a voice code and turns it into 0 (not drawn). */
        .globl save1
save1:
        push    eax
        push    ecx
        push    edx
        movzx   eax, word ptr [esp + 16 + 0x1E]
        mov     word ptr [last_glyph], ax
        push    eax
        call    voice_code
        add     esp, 4
        mov     word ptr [esp + 16 + 0x1E], ax
        pop     edx
        pop     ecx
        pop     eax
        cmp     word ptr [esp + 4 + 0x1E], bx
        ret

/* redraws 0x40618B / 0x40647E: test reg,reg / je skip.  A call can't branch, so for code 0
 * the return address becomes the skip target. A voice code is skipped like 0. */
        .globl save2, save3
save2:
        mov     word ptr [last_glyph], cx
        cmp     cx, VOICE_CODE
        jb      2f
        cmp     cx, VOICE_END
        jae     2f
        xor     cx, cx
2:      test    cx, cx
        jnz     1f
        mov     dword ptr [esp], 0x4061C1
1:      ret

save3:
        mov     word ptr [last_glyph], ax
        cmp     ax, VOICE_CODE
        jb      2f
        cmp     ax, VOICE_END
        jae     2f
        xor     ax, ax
2:      test    ax, ax
        jnz     1f
        mov     dword ptr [esp], 0x40649D
1:      ret

/* timed (one glyph per tick) drawer 0x40D6C2: test cx,cx / je 40D6F9 */
        .globl save4
save4:
        mov     word ptr [last_glyph], cx
        push    eax
        push    edx
        push    ecx
        movzx   eax, cx
        push    eax
        call    voice_code
        add     esp, 4
        pop     ecx
        mov     cx, ax
        pop     edx
        pop     eax
        test    cx, cx
        jnz     1f
        mov     dword ptr [esp], 0x40D6F9
1:      ret

/* 0x40D6F9: add word [416CB6h], 18h  (pen x of the timed drawer) */
        .globl adv_t
adv_t:
        push    eax
        push    ecx
        push    edx
        call    glyph_width
        add     word ptr [A_TEXT_X_TIMED], ax
        pop     edx
        pop     ecx
        pop     eax
        ret

/* 0x405B24 / 0x4061C1: add word [text_x], 18h */
        .globl adv_x
adv_x:
        push    eax
        push    ecx
        push    edx
        call    glyph_width
        add     word ptr [A_TEXT_X], ax
        pop     edx
        pop     ecx
        pop     eax
        ret

/* 0x40649D: add word [esp+12h], 18h  (pen x is a local of FUN_004062a0) */
        .globl adv_local
adv_local:
        push    eax
        push    ecx
        push    edx
        call    glyph_width
        add     word ptr [esp + 16 + 0x12], ax
        pop     edx
        pop     ecx
        pop     eax
        ret
