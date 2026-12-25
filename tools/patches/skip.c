/* skip.c - Ctrl skip (as in To Heart): while Ctrl is held in the story, the game's own skip
 * mode (DAT_0041bdc4, the one "Jump to next choice" starts) is switched on: text is drawn at
 * once, every wait passes, effects are shortened. Released, it goes off again (if it was
 * ours). Always on once a route is finished (an ending bit at 0x418A1D, Saori's tip in
 * scn195), for read scenes only (LoadScene sets DAT_0041bda8 for them). "Skip unread text"
 * in the settings lets it skip anything, finished route or not. Checked on every WM_TIMER
 * (dbg_wndproc).
 * Choices: the choice command clears skip mode before and after its menu (FUN_0040c470);
 * menu_wrap (skip_sites.S: the choice command, the yes/no prompt, the right-click menu)
 * keeps Ctrl skip off while one of those menus is open, so a held Ctrl never picks for you.
 * sizuku.ini: CtrlSkipUnread=0 (default). */
#include "game.h"

#define WINAPI __attribute__((stdcall))
typedef void *HWND;

#define INI_FILE        (*(const char **)0x413BB8)
#define INI_APP         (*(const char **)0x413BBC)
#define MAIN_HWND       (*(HWND *)0x41BAE4)
#define GAME_MODE       (*(volatile u16 *)0x41BAF4)     /* 4 = story running */
#define SKIPPING        (*(volatile u16 *)0x41BDC4)
#define SCENE_READ      (*(volatile u16 *)0x41BDA8)
#define ENDINGS         (*(volatile u16 *)0x418A1D)     /* endings seen (op 7E) */

typedef unsigned (WINAPI *gpps_t)(const char *, const char *, const char *, char *, unsigned, const char *);
typedef int (WINAPI *wpps_t)(const char *, const char *, const char *, const char *);
typedef short (WINAPI *gaks_t)(int);
typedef HWND (WINAPI *gfw_t)(void);
#define IAT(a, t)       (*(t *)(a))
#define GetPrivateProfileStringA   IAT(0x41D28C, gpps_t)
#define WritePrivateProfileStringA IAT(0x41D260, wpps_t)
#define GetAsyncKeyState           IAT(0x41D344, gaks_t)
#define GetFocus                   IAT(0x41D3AC, gfw_t)     /* FUN_0040b650: keys only count with the focus */
#define VK_CONTROL      0x11

static signed char opt = -1;
static int ours, in_menu;
#define game_menu       ((int (*)(int, int, int, int, int, int))0x40C470)

int skip_get(void)
{
    if (opt < 0) {
        char b[4];
        GetPrivateProfileStringA(INI_APP, "CtrlSkipUnread", "0", b, sizeof b, INI_FILE);
        opt = b[0] == '1';
    }
    return opt;
}

void skip_set(int on)
{
    if (on != skip_get()) {
        opt = on;
        WritePrivateProfileStringA(INI_APP, "CtrlSkipUnread", on ? "1" : "0", INI_FILE);
    }
}

void skip_tick(void)
{
    int want = !in_menu && GAME_MODE == 4 && GetFocus() == MAIN_HWND &&
               (GetAsyncKeyState(VK_CONTROL) & 0x8000) &&
               (skip_get() || (ENDINGS && SCENE_READ == 1));
    if (want) {
        if (!SKIPPING) {
            SKIPPING = 1;
            ours = 1;
        }
    } else if (ours) {
        SKIPPING = 0;
        ours = 0;
    }
}

int menu_wrap(int a, int b, int c, int d, int e, int f)
{
    if (ours) {
        SKIPPING = 0;
        ours = 0;
    }
    in_menu++;
    int r = game_menu(a, b, c, d, e, f);
    in_menu--;
    return r;
}
