/* backlog.c - the log ("シナリオ回想", FUN_00403a10, otherwise only in the right-click menu)
 * from the wheel and the keys, as in later Leaf games:
 *   wheel up, Page Up, Up arrow      at a key wait in the story: open the log;
 *                                    in the log: the page before
 *   wheel down, Page Down, Down      in the log: the next page; past the newest one: close
 * The wheel and Page Up/Down become the game's own Up/Down input bits (1 and 4 of
 * DAT_0041ba98, which FUN_0040b650 sets for the arrows), so the log and the menus take them
 * like the arrows. backlog.S has the two hooks (backlog_sites.S). */
#include "game.h"

#define INPUT           (*(volatile u16 *)0x41BA98)     /* 1 up, 4 down, 0x10 right click */
#define TEXT_Y          (*(volatile u16 *)0x418A26)
#define TEXT_X          (*(volatile u16 *)A_TEXT_X)
#define game_log        ((void (*)(void))0x403A10)

#define WM_KEYDOWN      0x100
#define WM_MOUSEWHEEL   0x20A
#define VK_PRIOR        0x21
#define VK_NEXT         0x22

/* dbg_wndproc, before the game's window procedure */
void bl_input(unsigned msg, unsigned wp)
{
    if (msg == WM_MOUSEWHEEL)
        INPUT |= (short)(wp >> 16) > 0 ? 1 : 4;
    else if (msg == WM_KEYDOWN && (wp == VK_PRIOR || wp == VK_NEXT))
        INPUT |= wp == VK_PRIOR ? 1 : 4;
}

/* key wait (backlog.S): open the log as the right-click menu does; the key wait then
 * returns 1 and the page is drawn again */
void bl_open(void)
{
    INPUT = 0;
    game_log();
    TEXT_X = 0x10;                      /* as the menu leaves them (0x40C43E) */
    TEXT_Y = 0x0A;
}
