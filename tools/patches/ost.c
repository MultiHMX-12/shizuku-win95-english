/* ost.c - soundtrack choice (W95 CD audio / PC-98 FM / Renewal OST) for SIZUKU.EXE.
 *
 * _inmm.ini lists the three soundtracks one after the other: CD tracks 2-26 and Awakening
 * Moon (27), then the same 26 slots again for each other set. The game plays CD track
 * BGM_TABLE[bgm]+2 (FUN_004046a0), so ost_track() adds 26 per set. The choice is a drop-down list in the
 * settings dialog (settings_proc wraps the game's dialog procedure), greyed out while
 * "Play music" is unticked, and is kept in sizuku.ini as Soundtrack=N.
 *
 * The dialog also gets "Skip unread text" (Ctrl skip, skip.c) and "Play voices" (voice.c).
 */
#include "game.h"

#define WINAPI __attribute__((stdcall))
typedef void *HWND;

#define MUSIC_ON        (*(volatile u16 *)0x4188CC)
#define BGM_PLAYING     (*(volatile int *)0x418968)
#define BGM_CUR         (*(volatile u8 *)0x4189AE)
#define BGM_TABLE       ((const u8 *)0x413B28)
#define INI_FILE        (*(const char **)0x413BB8)
#define INI_APP         (*(const char **)0x413BBC)

typedef unsigned (WINAPI *gpps_t)(const char *, const char *, const char *, char *, unsigned, const char *);
typedef int (WINAPI *wpps_t)(const char *, const char *, const char *, const char *);
typedef void *(WINAPI *gmh_t)(const char *);
typedef void *(WINAPI *gpa_t)(void *, const char *);
typedef long (WINAPI *sdim_t)(HWND, int, unsigned, unsigned, long);
#define IAT(a, t)       (*(t *)(a))
#define GetPrivateProfileStringA   IAT(0x41D28C, gpps_t)
#define WritePrivateProfileStringA IAT(0x41D260, wpps_t)
#define GetModuleHandleA           IAT(0x41D2E8, gmh_t)
#define GetProcAddress             IAT(0x41D2F4, gpa_t)
#define SendDlgItemMessageA        IAT(0x41D350, sdim_t)

#define game_dlgproc    ((int (WINAPI *)(HWND, unsigned, unsigned, long))0x40ADE0)
#define bgm_stop        ((void (*)(void))0x4047E0)
#define bgm_play        ((void (*)(int))0x4046A0)

#define WM_INITDIALOG   0x110
#define WM_COMMAND      0x111
#define BM_GETCHECK     0xF0
#define CB_ADDSTRING    0x143
#define CB_GETCURSEL    0x147
#define CB_SETCURSEL    0x14E
#define IDOK            1
#define IDC_MUSIC       1003
#define IDC_OST         1005            /* added to MAX_DIALOG by szexetext.build_rsrc */
#define IDC_SKIP_UNREAD 1007            /* added by szexetext.build_rsrc */
#define IDC_VOICES      1009            /* added by szexetext.build_rsrc */
#define BM_SETCHECK     0xF1

#define NSLOT           26              /* CD audio tracks 2-26, then Awakening Moon (27) */
#define BGM_KIZUATO     0xFE            /* not a game BGM number: ost_track gives track 27 */
#define KIZUATO_SLOT    25
#define NOST            3

static const char *const ost_names[NOST] = { "Windows 95 (CD)", "PC-98 (FM)", "Renewal" };
static const char key[] = "Soundtrack";
static u8 ost = 0xFF;                   /* 0xFF: not read from sizuku.ini yet */

int skip_get(void);
void skip_set(int on);
int voice_get(void);
void voice_set(int on);

static int ost_get(void)
{
    if (ost == 0xFF) {
        char b[4];
        GetPrivateProfileStringA(INI_APP, key, "0", b, sizeof b, INI_FILE);
        ost = b[0] >= '0' && b[0] < '0' + NOST ? b[0] - '0' : 0;
    }
    return ost;
}

/* BGM_TABLE[bgm] for the chosen soundtrack (ost.S calls it from 0x404741) */
int ost_track(int bgm)
{
    return (bgm == BGM_KIZUATO ? KIZUATO_SLOT : BGM_TABLE[bgm]) + NSLOT * ost_get();
}

/* Title menu > Coming soon (0x4029F4, was: call 404B60h, the Kizuato teaser, silent in the
 * original): Kizuato's "Awakening Moon" in the chosen soundtrack's version, looped, for the
 * length of the teaser. bgm_play leaves it alone when "Play music" is off. */
void ost_teaser(void)
{
    ((void (*)(void))0x404B60)();
}

void ost_teaser_music(void)
{
    bgm_play(BGM_KIZUATO);
    ost_teaser();
    bgm_stop();
}

static void ost_enable(HWND dlg)
{
    void *u = GetModuleHandleA("USER32.dll");
    HWND (WINAPI *get_item)(HWND, int) = GetProcAddress(u, "GetDlgItem");
    int (WINAPI *enable)(HWND, int) = GetProcAddress(u, "EnableWindow");
    if (get_item && enable)
        enable(get_item(dlg, IDC_OST), SendDlgItemMessageA(dlg, IDC_MUSIC, BM_GETCHECK, 0, 0) == 1);
}

int WINAPI settings_proc(HWND dlg, unsigned msg, unsigned wp, long lp)
{
    int r;
    if (msg == WM_COMMAND && (wp & 0xFFFF) == IDOK) {
        int sel = SendDlgItemMessageA(dlg, IDC_OST, CB_GETCURSEL, 0, 0);
        int was_on = MUSIC_ON, old = ost_get();
        skip_set(SendDlgItemMessageA(dlg, IDC_SKIP_UNREAD, BM_GETCHECK, 0, 0) == 1);
        voice_set(SendDlgItemMessageA(dlg, IDC_VOICES, BM_GETCHECK, 0, 0) == 1);
        r = game_dlgproc(dlg, msg, wp, lp);     /* stores the check boxes, ends the dialog */
        if (sel >= 0 && sel < NOST && sel != old) {
            char v[2] = { '0' + sel, 0 };
            ost = sel;
            WritePrivateProfileStringA(INI_APP, key, v, INI_FILE);
            if (was_on && MUSIC_ON && BGM_PLAYING == 1) {   /* switch the piece now playing */
                int b = BGM_CUR;
                bgm_stop();
                bgm_play(b);
            }
        }
        return r;
    }
    r = game_dlgproc(dlg, msg, wp, lp);
    if (msg == WM_INITDIALOG) {
        for (int i = 0; i < NOST; i++)
            SendDlgItemMessageA(dlg, IDC_OST, CB_ADDSTRING, 0, (long)ost_names[i]);
        SendDlgItemMessageA(dlg, IDC_OST, CB_SETCURSEL, ost_get(), 0);
        SendDlgItemMessageA(dlg, IDC_SKIP_UNREAD, BM_SETCHECK, skip_get(), 0);
        SendDlgItemMessageA(dlg, IDC_VOICES, BM_SETCHECK, voice_get(), 0);
        ost_enable(dlg);
    } else if (msg == WM_COMMAND && (wp & 0xFFFF) == IDC_MUSIC) {
        ost_enable(dlg);
    }
    return r;
}
