/* debug.c - "Debug" menu for SIZUKU.EXE: jump to any scene, edit the script variables and the
 * persistent flags. The game has no debug menu of its own (FUN_0040f100, whose result goes to
 * a global nobody reads, is an empty stub).
 *
 * Menu commands reach dbg_wndproc, which wraps the window procedure. A scene jump can't be
 * done from inside the window procedure: it is queued, and the next key wait or choice
 * (which call the right-click menu, FUN_0040c180) runs it instead of the menu, the same way
 * that menu restarts a game: stop the sound, load the scene, run its block 0, continue at
 * the entry block and unwind the interpreter with DAT_0041bb02 = 2.
 *
 * Game state (0x418980, 0x1054 bytes; the same layout in the save files):
 *   +0x48 script variables (ops 3D-48 index from here; the scripts use v0, v1, v64-v75)
 *   +0x53 read scenes, 1 bit per scene (fast-forward and "Jump to next choice" need it)
 *   +0x71 VIS*.LFG CG bits, +0x7B HVS*.LFG CG bits (gallery)
 *   +0x8E flag never set by the game: with it, an ending sets v0 = 3
 *   +0x9D endings seen, 1 bit per ending (op 7E)
 * At an ending (op 7C) the state is copied to the persistent copy (0x4199E0) and written to
 * MAX_<slot>.SAV; a new game takes the persistent fields back from the save (FUN_004081d0).
 */
#include "game.h"

/* DEBUG_MENU=0 (release builds, szexe.patch(debug=False)): no Debug menu, only the window
 * procedure wrapper and the right-click hook the other patches go through */
#ifndef DEBUG_MENU
#define DEBUG_MENU 1
#endif

#define WINAPI __attribute__((stdcall))
typedef void *HWND;

#define STATE           ((u8 *)0x418980)
#define PERSIST         ((u8 *)0x4199E0)
#define SNAPSHOT        ((u8 *)0x41AA40)
#define VARS            (STATE + 0x48)
#define O_READ          0x53
#define N_READ          30
#define O_CG            0x71
#define N_CG            20
#define O_FLAG8E        0x8E
#define O_ENDINGS       0x9D

#define MAIN_HWND       (*(HWND *)0x41BAE4)
#define HINST           (*(void **)0x4188C4)
#define GAME_MODE       (*(volatile u16 *)0x41BAF4)     /* 4 = story running */
#define INPUT           (*(volatile u8 *)0x41BA98)      /* 0x10 = right click */
#define UNWIND          (*(volatile u16 *)0x41BB02)
#define SKIPPING        (*(volatile u16 *)0x41BDC4)
#define CUR_SCENE       (*(volatile u8 *)0x4189AA)
#define SCRIPT_POS      (*(volatile u16 *)0x4189AC)
#define BACKLOG         (*(volatile u8 *)0x418A2E)
#define SCRIPT_HANDLE   (*(void **)0x41894C)
#define SAVE_SLOT       (*(volatile u8 *)0x41BC90)

typedef int (WINAPI *mbox_t)(HWND, const char *, const char *, unsigned);
typedef int (WINAPI *dlgbox_t)(void *, const char *, HWND, void *, long);
typedef int (WINAPI *enddlg_t)(HWND, int);
typedef long (WINAPI *sdim_t)(HWND, int, unsigned, unsigned, long);
typedef void *(WINAPI *gmh_t)(const char *);
typedef void *(WINAPI *gpa_t)(void *, const char *);
#define IAT(a, t)       (*(t *)(a))
#define MessageBoxA     IAT(0x41D328, mbox_t)
#define DialogBoxParamA IAT(0x41D364, dlgbox_t)
#define EndDialog       IAT(0x41D354, enddlg_t)
#define SendDlgItemMessageA IAT(0x41D350, sdim_t)
#define GetModuleHandleA IAT(0x41D2E8, gmh_t)
#define GetProcAddress  IAT(0x41D2F4, gpa_t)

#define game_wndproc    ((long (WINAPI *)(HWND, unsigned, unsigned, long))0x407470)
#define rclick_menu     ((void (*)(void))0x40C180)
#define load_scene      ((void (*)(int, int))0x404C80)  /* scene, run block 0 */
#define mem_lock        ((u8 *(*)(void *))0x40B180)
#define mem_unlock      ((void (*)(void *))0x40B1A0)
#define bgm_stop        ((void (*)(void))0x4047E0)
#define se_stop         ((void (*)(void))0x4049F0)
#define voice_stop      ((void (*)(void))0x404AC0)
#define write_save      ((void (*)(int))0x408080)

#define WM_COMMAND      0x111
#define WM_TIMER        0x113
#define WM_INITDIALOG   0x110
#define WM_SETTEXT      0x0C
#define BM_GETCHECK     0xF0
#define BM_SETCHECK     0xF1
#define CB_ADDSTRING    0x143
#define CB_GETCURSEL    0x147
#define CB_SETCURSEL    0x14E
#define CB_GETITEMDATA  0x150
#define CB_SETITEMDATA  0x151
#define IDOK            1
#define IDCANCEL        2

/* menu and dialog ids: keep in step with szexetext.debug_resources */
#define ID_JUMP         0x9D00
#define ID_VARS         0x9D01
#define IDC_SCENE       3000
#define IDC_ENTRY       3001
#define IDC_VAR0        2000            /* + index in var_index[] */
#define IDC_END0        2100            /* + ending bit */
#define IDC_FLAG8E      2200
#define IDC_READ_N      2201
#define IDC_READ_ALL    2202
#define IDC_READ_NONE   2203
#define IDC_CG_N        2204
#define IDC_CG_ALL      2205
#define IDC_CG_NONE     2206
#define IDC_PERSIST     2207
#define NVAR            14
#define NEND            13

#if DEBUG_MENU
/* scene list placed by szexe.py: u16 count, then per scene: u8 number, label, '\0' */
extern const u8 dbg_scene_table[];

static const u8 var_index[NVAR] = { 0, 1, 64, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75 };
static int pending_scene = -1, pending_entry;
static u8 work[0xA0];                   /* the vars dialog edits a copy of the state */

static void *user_fn(const char *name)
{
    return GetProcAddress(GetModuleHandleA("USER32.dll"), name);
}

static int story_running(void)
{
    if (GAME_MODE == 4)
        return 1;
    MessageBoxA(MAIN_HWND, "Start or load a game first.", "Debug", 0x40);
    return 0;
}

static void set_int(HWND dlg, int id, int v)
{
    void (WINAPI *f)(HWND, int, unsigned, int) = user_fn("SetDlgItemInt");
    if (f) f(dlg, id, (unsigned)v, 0);
}

static int get_int(HWND dlg, int id, int dflt)
{
    unsigned (WINAPI *f)(HWND, int, int *, int) = user_fn("GetDlgItemInt");
    int ok = 0;
    unsigned v = f ? f(dlg, id, &ok, 0) : 0;
    return ok ? (int)v : dflt;
}

static int checked(HWND dlg, int id)
{
    return SendDlgItemMessageA(dlg, id, BM_GETCHECK, 0, 0) == 1;
}

static void check(HWND dlg, int id, int on)
{
    SendDlgItemMessageA(dlg, id, BM_SETCHECK, on != 0, 0);
}

/* ------------------------------------------------------------------ scene jump */

#endif /* DEBUG_MENU */

/* called instead of the right-click menu (0x4067AF, 0x40C817) */
void dbg_rclick(void)
{
#if !DEBUG_MENU
    rclick_menu();
}
#else
    if (pending_scene < 0) {
        rclick_menu();
        return;
    }
    int scene = pending_scene, entry = pending_entry;
    pending_scene = -1;
    bgm_stop();
    se_stop();
    voice_stop();
    SKIPPING = 0;
    BACKLOG = 0;
    CUR_SCENE = 0xFF;
    load_scene(scene, 1);
    u8 *p = mem_lock(SCRIPT_HANDLE);
    if (entry >= *(u16 *)p)
        entry = 1;
    SCRIPT_POS = *(u16 *)(p + 2 + entry * 2);
    mem_unlock(SCRIPT_HANDLE);
    UNWIND = 2;
}
#endif

#if DEBUG_MENU
int WINAPI dbg_jump_proc(HWND dlg, unsigned msg, unsigned wp, long lp)
{
    (void)lp;
    if (msg == WM_INITDIALOG) {
        const u8 *t = dbg_scene_table + 2;
        int n = *(const u16 *)dbg_scene_table, sel = 0;
        for (int i = 0; i < n; i++) {
            int scene = *t++;
            int k = SendDlgItemMessageA(dlg, IDC_SCENE, CB_ADDSTRING, 0, (long)t);
            SendDlgItemMessageA(dlg, IDC_SCENE, CB_SETITEMDATA, k, scene);
            if (scene == CUR_SCENE)
                sel = k;
            while (*t++)
                ;
        }
        SendDlgItemMessageA(dlg, IDC_SCENE, CB_SETCURSEL, sel, 0);
        set_int(dlg, IDC_ENTRY, 1);
        return 1;
    }
    if (msg == WM_COMMAND) {
        int id = wp & 0xFFFF;
        if (id == IDOK) {
            int k = SendDlgItemMessageA(dlg, IDC_SCENE, CB_GETCURSEL, 0, 0);
            if (k >= 0) {
                pending_scene = SendDlgItemMessageA(dlg, IDC_SCENE, CB_GETITEMDATA, k, 0);
                pending_entry = get_int(dlg, IDC_ENTRY, 1);
            }
            EndDialog(dlg, 1);
            return 1;
        }
        if (id == IDCANCEL) {
            EndDialog(dlg, 0);
            return 1;
        }
    }
    return 0;
}

/* ------------------------------------------------------------------ variables and flags */

static int count_bits(const u8 *p, int n)
{
    int c = 0;
    for (int i = 0; i < n; i++)
        for (int b = p[i]; b; b >>= 1)
            c += b & 1;
    return c;
}

static void show_count(HWND dlg, int id, const char *what, int n, int of)
{
    char s[48], *q = s;
    while (*what)
        *q++ = *what++;
    char d[8];
    int k = 0, v = n;
    do { d[k++] = '0' + v % 10; v /= 10; } while (v);
    while (k) *q++ = d[--k];
    *q++ = ' '; *q++ = '/'; *q++ = ' ';
    v = of;
    do { d[k++] = '0' + v % 10; v /= 10; } while (v);
    while (k) *q++ = d[--k];
    *q = 0;
    SendDlgItemMessageA(dlg, id, WM_SETTEXT, 0, (long)s);
}

static void show_counts(HWND dlg)
{
    show_count(dlg, IDC_READ_N, "Read scenes: ", count_bits(work + O_READ, N_READ), N_READ * 8);
    show_count(dlg, IDC_CG_N, "CGs: ", count_bits(work + O_CG, N_CG), N_CG * 8);
}

static void fill(u8 *p, int n, int v)
{
    while (n--)
        *p++ = v;
}

static void copy_persistent(u8 *dst, const u8 *src)
{
    for (int i = O_READ; i < O_CG + N_CG; i++)
        dst[i] = src[i];
    dst[O_FLAG8E] = src[O_FLAG8E];
    dst[O_ENDINGS] = src[O_ENDINGS];
    dst[O_ENDINGS + 1] = src[O_ENDINGS + 1];
}

int WINAPI dbg_vars_proc(HWND dlg, unsigned msg, unsigned wp, long lp)
{
    (void)lp;
    if (msg == WM_INITDIALOG) {
        for (unsigned i = 0; i < sizeof work; i++)
            work[i] = STATE[i];
        for (int i = 0; i < NVAR; i++)
            set_int(dlg, IDC_VAR0 + i, VARS[var_index[i]]);
        int e = work[O_ENDINGS] | work[O_ENDINGS + 1] << 8;
        for (int i = 0; i < NEND; i++)
            check(dlg, IDC_END0 + i, e >> i & 1);
        check(dlg, IDC_FLAG8E, work[O_FLAG8E] == 1);
        show_counts(dlg);
        return 1;
    }
    if (msg != WM_COMMAND)
        return 0;
    switch (wp & 0xFFFF) {
    case IDC_READ_ALL:  fill(work + O_READ, N_READ, 0xFF); show_counts(dlg); return 1;
    case IDC_READ_NONE: fill(work + O_READ, N_READ, 0); show_counts(dlg); return 1;
    case IDC_CG_ALL:    fill(work + O_CG, N_CG, 0xFF); show_counts(dlg); return 1;
    case IDC_CG_NONE:   fill(work + O_CG, N_CG, 0); show_counts(dlg); return 1;
    case IDOK: {
        for (int i = 0; i < NVAR; i++)
            VARS[var_index[i]] = get_int(dlg, IDC_VAR0 + i, VARS[var_index[i]]);
        int e = 0;
        for (int i = 0; i < NEND; i++)
            e |= checked(dlg, IDC_END0 + i) << i;
        work[O_ENDINGS] = e;
        work[O_ENDINGS + 1] = e >> 8;
        work[O_FLAG8E] = checked(dlg, IDC_FLAG8E);
        copy_persistent(STATE, work);
        if (checked(dlg, IDC_PERSIST)) {
            copy_persistent(PERSIST, work);
            copy_persistent(SNAPSHOT, work);
            write_save(SAVE_SLOT);
        }
        EndDialog(dlg, 1);
        return 1;
    }
    case IDCANCEL:
        EndDialog(dlg, 0);
        return 1;
    }
    return 0;
}

#endif /* DEBUG_MENU */

/* ------------------------------------------------------------------ window procedure */

int lang_command(HWND w, unsigned id);   /* lang.c */
void win_after(HWND w, unsigned msg, unsigned wp);  /* window.c */
void skip_tick(void);                    /* skip.c */
void bl_input(unsigned msg, unsigned wp);   /* backlog.c */

long WINAPI dbg_wndproc(HWND w, unsigned msg, unsigned wp, long lp)
{
    if (msg == WM_COMMAND) {
        int id = wp & 0xFFFF;
        if (lang_command(w, id))
            return 0;
#if DEBUG_MENU
        if (id == ID_JUMP) {
            if (story_running() && DialogBoxParamA(HINST, "DBG_JUMP", w, dbg_jump_proc, 0) == 1)
                INPUT |= 0x10;
            return 0;
        }
        if (id == ID_VARS) {
            if (story_running())
                DialogBoxParamA(HINST, "DBG_VARS", w, dbg_vars_proc, 0);
            return 0;
        }
#endif
    } else if (msg == WM_TIMER) {
        skip_tick();
#if DEBUG_MENU
        if (pending_scene >= 0) {
            if (GAME_MODE == 4)
                INPUT |= 0x10;          /* keep asking until a key wait or choice takes it */
            else
                pending_scene = -1;
        }
#endif
    }
    bl_input(msg, wp);
    long r = game_wndproc(w, msg, wp, lp);
    win_after(w, msg, wp);
    return r;
}
