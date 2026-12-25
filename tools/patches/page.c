/* page.c - a page break inside a text block (szinsert.py: English that runs past the 13th
 * row gets a page-clear code "p" mid-block).
 *
 * The original scripts only end a page at the end of a block, where the next text command
 * starts on a fresh screen; mid-block "p" just waits. After that wait, when the block goes
 * on (the next code is not the block end "$"), the screen gets the picture without text
 * back (0x41BDA4, as the right-click menu does to hide the text), the pen goes back to the block's start and the redraw anchor (log / after effects) moves
 * to the new page.
 *   timed drawer FUN_0040d470: after the click that ends the wait (page_sites.S, in
 *     FUN_0040d790), or at once while skipping (no wait then)
 *   instant drawer FUN_00404e90: right after its own page handling (pen already reset)
 */
#include "game.h"

#define H_SCREEN        (*(void **)0x41BAF8)     /* the screen: picture + text */
#define H_PICTURE       (*(void **)0x41BDA4)     /* the picture without text */
#define H_TEXT          (*(void **)0x418964)
#define SKIPPING        (*(volatile u16 *)0x41BDC4)
#define T_OFF           (*(volatile u16 *)0x416CA4)     /* timed drawer: text offset */
#define T_CURSOR        (*(volatile u16 *)0x416CAE)     /* wait cursor, 0x67 = page */
#define T_X0            (*(volatile u16 *)0x416CB2)
#define T_Y0            (*(volatile u16 *)0x416CB4)
#define T_X             (*(volatile u16 *)0x416CB6)
#define T_Y             (*(volatile u16 *)0x416CB8)
#define PAGE_OFF        (*(volatile u16 *)0x418A22)
#define ANCHOR_OFF      (*(volatile u16 *)0x41AAE2)
#define ANCHOR_X        (*(volatile u16 *)0x41AAE4)
#define ANCHOR_Y        (*(volatile u16 *)0x41AAE6)

#define lock            ((u8 *(*)(void *))0x40B180)         /* GlobalLock */
#define unlock          ((void (*)(void *))0x40B1A0)        /* GlobalUnlock */
#define copy_surface    ((void (*)(void *, void *))0x40B9E0)    /* (dst, src) */
#define repaint         ((void (*)(void *))0x40BEB0)            /* 0: the whole window */

#define END_CODE        '$'
#define PAGE_WAIT       0x67

void page_clear(void)
{
    copy_surface(H_SCREEN, H_PICTURE);
    repaint(0);
}

static void timed_reset(unsigned off)
{
    page_clear();
    T_X = T_X0;
    T_Y = T_Y0;
    PAGE_OFF = ANCHOR_OFF = off;
    ANCHOR_X = T_X0;
    ANCHOR_Y = T_Y0;
}

/* FUN_0040d790, the click that ends a timed-drawer wait */
void page_after_wait(void)
{
    if (T_CURSOR != PAGE_WAIT)
        return;
    u8 *base = lock(H_TEXT);
    unsigned off = T_OFF;
    int more = base[off] != END_CODE;
    unlock(H_TEXT);
    if (more)
        timed_reset(off);
}

/* timed drawer at "p" (p: just after it): no wait while skipping, so the page turns now */
void page_skip(const u8 *p)
{
    if (!SKIPPING || *p == END_CODE)
        return;
    u8 *base = lock(H_TEXT);
    unsigned off = p - base;
    unlock(H_TEXT);
    timed_reset(off);
}

/* instant drawer at "p", after its wait and pen reset */
void page_instant(const u8 *p)
{
    if (*p != END_CODE)
        page_clear();
}
