/* backlog.S - hooks for backlog.c */
        .intel_syntax noprefix
        .text

/* key wait FUN_00406580 at 0x40671B (was: test cl,40h / je 406781), cx = input bits.
 * Up (bit 1) opens the log where a right click may open the menu: menu allowed
 * ([esp+34h]), story running, at least two pages logged (the log's own condition). */
        .globl bl_wait_hook
bl_wait_hook:
        test    cl, 1
        jz      1f
        and     word ptr ds:0x41BA98, 0xFFFA
        cmp     dword ptr [esp + 0x34], 0
        je      1f
        cmp     word ptr ds:0x41BAF4, 4
        jne     1f
        cmp     word ptr ds:0x418A2E, 2
        jb      1f
        call    bl_open
        mov     dword ptr [esp + 0x18], 1       /* as after the menu (0x4067B4) */
        jmp     0x4067BC
1:      test    cl, 0x40
        jz      0x406781
        jmp     0x406720

/* log FUN_00403a10 at 0x403B89 (was: test byte [41BA98h],4 / je 403BC9), di = page shown.
 * Down on the newest page closes the log, like a right click. */
        .globl bl_down_hook
bl_down_hook:
        test    byte ptr ds:0x41BA98, 4
        jz      0x403BC9
        movzx   eax, word ptr ds:0x418A2E
        sub     eax, 2
        movzx   ecx, di
        cmp     eax, ecx
        jg      0x403B92
        and     word ptr ds:0x41BA98, 0xFFFB
        jmp     0x403C02
