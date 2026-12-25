/* window.c - keep the window size between sessions.
 *
 * The window size menu (ids 40000-40007, sizes at 0x413E00) sets DAT_00418948; the game
 * always starts at 40002 (WM_CREATE, and again on WM_DISPLAYCHANGE). win_after runs after
 * the game's window procedure (dbg_wndproc): a size picked in the menu is saved as
 * WindowSize=N in sizuku.ini, and at window creation / display change the saved size is
 * asked for again if it still fits the screen.
 */
#include "game.h"

#define WINAPI __attribute__((stdcall))
typedef void *HWND;

#define INI_FILE        (*(const char **)0x413BB8)
#define INI_APP         (*(const char **)0x413BBC)
#define WIN_SIZE        (*(volatile u16 *)0x418948)
#define SCREEN_W        (*(volatile u16 *)0x41BDBC)
#define SCREEN_H        (*(volatile u16 *)0x41BDBE)
#define SIZES           ((const short *)0x413E00)   /* w, h per menu id */
#define ID_FIRST        40000
#define ID_LAST         40007
#define ID_DEFAULT      40002

typedef int (WINAPI *wpps_t)(const char *, const char *, const char *, const char *);
typedef void *(WINAPI *gmh_t)(const char *);
typedef void *(WINAPI *gpa_t)(void *, const char *);
#define IAT(a, t)       (*(t *)(a))
#define WritePrivateProfileStringA IAT(0x41D260, wpps_t)
#define GetModuleHandleA IAT(0x41D2E8, gmh_t)
#define GetProcAddress  IAT(0x41D2F4, gpa_t)

#define WM_CREATE       0x01
#define WM_DISPLAYCHANGE 0x7E
#define WM_COMMAND      0x111

static int saved_size(void)
{
    unsigned (WINAPI *ini_int)(const char *, const char *, int, const char *) =
        GetProcAddress(GetModuleHandleA("kernel32.dll"), "GetPrivateProfileIntA");
    int id = ini_int ? (int)ini_int(INI_APP, "WindowSize", ID_DEFAULT, INI_FILE) : ID_DEFAULT;
    if (id < ID_FIRST || id > ID_LAST)
        return ID_DEFAULT;
    const short *s = SIZES + 2 * (id - ID_FIRST);
    if (s[0] > SCREEN_W || s[1] > SCREEN_H)
        return ID_DEFAULT;              /* the screen got smaller: keep the game's default */
    return id;
}

void win_after(HWND w, unsigned msg, unsigned wp)
{
    if (msg == WM_COMMAND) {
        unsigned id = wp & 0xFFFF;
        if (id >= ID_FIRST && id <= ID_LAST && WIN_SIZE == id) {
            char v[8] = "4000";
            v[4] = '0' + id - ID_FIRST;
            v[5] = 0;
            WritePrivateProfileStringA(INI_APP, "WindowSize", v, INI_FILE);
        }
    } else if (msg == WM_CREATE || msg == WM_DISPLAYCHANGE) {
        int id = saved_size();
        int (WINAPI *post)(HWND, unsigned, unsigned, long) =
            GetProcAddress(GetModuleHandleA("user32.dll"), "PostMessageA");
        if (id != WIN_SIZE && post)
            post(w, WM_COMMAND, id, 0);
    }
}
