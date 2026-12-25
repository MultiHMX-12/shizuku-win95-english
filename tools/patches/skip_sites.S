/* skip_sites.S - menus opened in the story go through menu_wrap (skip.c): the choice
 * command, the yes/no prompt and the right-click menu. was: call 0x40C470 */
        .intel_syntax noprefix

        .section .at_4040e4, "ax"
        call    MENU_WRAP
        .section .at_404446, "ax"
        call    MENU_WRAP
        .section .at_40c1e9, "ax"
        call    MENU_WRAP
