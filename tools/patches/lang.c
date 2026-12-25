/* lang.c - English or Japanese for SIZUKU.EXE, picked in the "Language" menu (as in the
 * To Heart PSE PC port). The English build reads its own max_en.pak; max_data.pak stays the
 * original Japanese one.
 *
 * Japanese = the original game: lang_init runs first (the PE entry point, lang.S) and writes
 * back the original bytes of everything the English build changed (lang_table, made by
 * szexe.py: text hooks, moved strings, the pak name) and points the resource directory at
 * the Japanese resources (the original menu and settings dialog plus the soundtrack list
 * and the Debug and Language menus). The soundtracks and the Debug menu stay in both.
 *
 * Switching saves Language=0/1 in sizuku.ini, starts SIZUKU.EXE again with "/lang" (it
 * waits a moment for this one to go) and quits the way the Quit menu does. Without
 * max_en.pak next to the EXE it is always Japanese.
 */
#include "game.h"

#define WINAPI __attribute__((stdcall))
typedef void *HWND;
typedef unsigned u32;

#define INI_FILE        (*(const char **)0x413BB8)
#define INI_APP         (*(const char **)0x413BBC)
#define GAME_MODE       (*(volatile u16 *)0x41BAF4)     /* 4 = story running */
#define game_quit       ((void (*)(const char *))0x40B500)

typedef int (WINAPI *wpps_t)(const char *, const char *, const char *, const char *);
typedef int (WINAPI *mbox_t)(HWND, const char *, const char *, unsigned);
typedef void *(WINAPI *gmh_t)(const char *);
typedef void *(WINAPI *gpa_t)(void *, const char *);
#define IAT(a, t)       (*(t *)(a))
#define WritePrivateProfileStringA IAT(0x41D260, wpps_t)
#define MessageBoxA     IAT(0x41D328, mbox_t)
#define GetModuleHandleA IAT(0x41D2E8, gmh_t)
#define GetProcAddress  IAT(0x41D2F4, gpa_t)

#define ID_LANG         0x9D02          /* +0 English, +1 Japanese (szexetext.py) */

struct lang_range { u32 va, len, off; };
extern const u32 lang_table[];          /* n, n ranges, then the original bytes */

int lang_jp;
static char exe_path[264];

static void *k32(const char *f)
{
    return GetProcAddress(GetModuleHandleA("kernel32.dll"), f);
}

static int has_arg(const char *cmd, const char *a)
{
    for (; *cmd; cmd++) {
        int i = 0;
        while (a[i] && cmd[i] == a[i])
            i++;
        if (!a[i])
            return 1;
    }
    return 0;
}

void lang_init(void)
{
    u32 (WINAPI *modname)(void *, char *, u32) = k32("GetModuleFileNameA");
    u32 (WINAPI *attr)(const char *) = k32("GetFileAttributesA");
    unsigned (WINAPI *ini_int)(const char *, const char *, int, const char *) = k32("GetPrivateProfileIntA");
    int (WINAPI *protect)(void *, u32, u32, u32 *) = k32("VirtualProtect");
    const char *(WINAPI *cmdline)(void) = k32("GetCommandLineA");
    void (WINAPI *sleep)(u32) = k32("Sleep");
    char path[264];

    if (cmdline && sleep && has_arg(cmdline(), "/lang"))
        sleep(1500);                    /* the previous instance is still closing */
    u32 n = modname ? modname(0, exe_path, 260) : 0;
    int english = 0;
    if (n && attr) {
        u32 k = n;
        while (k && exe_path[k - 1] != '\\')
            k--;
        for (u32 i = 0; i < k; i++)
            path[i] = exe_path[i];
        const char *f = "max_en.pak";
        for (u32 i = 0; ; i++)
            if (!(path[k + i] = f[i]))
                break;
        english = attr(path) != 0xFFFFFFFF;
    }
    lang_jp = !english || (ini_int && ini_int(INI_APP, "Language", 0, INI_FILE) == 1);
    if (!lang_jp || !protect)
        return;
    const struct lang_range *r = (const struct lang_range *)(lang_table + 1);
    const u8 *orig = (const u8 *)(r + lang_table[0]);
    for (u32 i = 0; i < lang_table[0]; i++) {
        u32 old;
        u8 *d = (u8 *)r[i].va;
        protect(d, r[i].len, 0x40 /* PAGE_EXECUTE_READWRITE */, &old);
        for (u32 j = 0; j < r[i].len; j++)
            d[j] = orig[r[i].off + j];
        protect(d, r[i].len, old, &old);
    }
}

/* WM_COMMAND (dbg_wndproc passes it on): 1 when it was one of ours */
int lang_command(HWND w, unsigned id)
{
    if (id != ID_LANG && id != ID_LANG + 1)
        return 0;
    int jp = id - ID_LANG;
    if (jp == lang_jp)
        return 1;
    if (GAME_MODE == 4) {
        if (lang_jp)    /* 言語の切り替えはタイトル画面で行えます。 */
            MessageBoxA(w, "\x8c\xbe\x8c\xea\x82\xcc\x90\xd8\x82\xe8\x91\xd6\x82\xa6\x82\xcd"
                        "\x83\x5e\x83\x43\x83\x67\x83\x8b\x89\xe6\x96\xca\x82\xc5\x8d\x73\x82\xa6"
                        "\x82\xdc\x82\xb7\x81\x42", "Shizuku", 0x40);
        else
            MessageBoxA(w, "The language can be changed on the title screen.", "Shizuku", 0x40);
        return 1;
    }
    WritePrivateProfileStringA(INI_APP, "Language", jp ? "1" : "0", INI_FILE);

    int (WINAPI *create)(const char *, char *, void *, void *, int, u32, void *, const char *, void *, void *)
        = k32("CreateProcessA");
    int (WINAPI *close)(void *) = k32("CloseHandle");
    u32 si[17] = { sizeof si };         /* STARTUPINFOA */
    void *pi[4];                        /* PROCESS_INFORMATION */
    char cmd[300];
    u32 k = 0;
    cmd[k++] = '"';
    for (u32 i = 0; exe_path[i] && k < 280; i++)
        cmd[k++] = exe_path[i];
    const char *a = "\" /lang";
    for (u32 i = 0; ; i++)
        if (!(cmd[k++] = a[i]))
            break;
    if (create && create(exe_path, cmd, 0, 0, 0, 0, 0, 0, si, pi)) {
        close(pi[0]);
        close(pi[1]);
    }
    game_quit(0);
    return 1;
}
