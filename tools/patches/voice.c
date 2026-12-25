/* voice.c - the Renewal's voices in SIZUKU.EXE (English text only).
 *
 * szinsert.py puts text code VOICE_CODE + clip (szvoice.py) at the start of each voiced
 * stretch of a line. The live drawers (vwf.S save1 / save4) hand every code to voice_code():
 * a voice code plays VOICE\NNNN.WAV (PlaySoundA, asynchronous: the next voice cuts it) and
 * becomes 0, which the drawers skip; glyph_width() gives it no width. The redraws (save2 /
 * save3: log, after effects) only skip it. Nothing plays while skipping.
 * "Play voices" in the settings dialog, kept in sizuku.ini as Voices=1 (default).
 * A PCM sound the script plays right before a voice code (Ohta's scream, szvoice.MOVES) is
 * left out while voices play: the voice stands in for it (pcm_play, voice.S).
 */
#include "game.h"

#define WINAPI __attribute__((stdcall))

#define INI_FILE        (*(const char **)0x413BB8)
#define INI_APP         (*(const char **)0x413BBC)
#define SKIPPING        (*(volatile u16 *)0x41BDC4)

typedef unsigned (WINAPI *gpps_t)(const char *, const char *, const char *, char *, unsigned, const char *);
typedef int (WINAPI *wpps_t)(const char *, const char *, const char *, const char *);
typedef void *(WINAPI *ll_t)(const char *);
typedef void *(WINAPI *gpa_t)(void *, const char *);
typedef int (WINAPI *ps_t)(const char *, void *, unsigned);
#define IAT(a, t)       (*(t *)(a))
#define GetPrivateProfileStringA   IAT(0x41D28C, gpps_t)
#define WritePrivateProfileStringA IAT(0x41D260, wpps_t)
#define LoadLibraryA               IAT(0x41D30C, ll_t)
#define GetProcAddress             IAT(0x41D2F4, gpa_t)

#define SND_ASYNC       0x0001
#define SND_NODEFAULT   0x0002
#define SND_FILENAME    0x00020000

static signed char opt = -1;
static ps_t play;
static char loaded;

int voice_get(void)
{
    if (opt < 0) {
        char b[4];
        GetPrivateProfileStringA(INI_APP, "Voices", "1", b, sizeof b, INI_FILE);
        opt = b[0] != '0';
    }
    return opt;
}

static ps_t player(void)
{
    if (!loaded) {
        void *lib = LoadLibraryA("winmm.dll");
        loaded = 1;
        play = lib ? (ps_t)GetProcAddress(lib, "PlaySoundA") : 0;
    }
    return play;
}

void voice_stop(void)
{
    if (player())
        play(0, 0, 0);
}

void voice_set(int on)
{
    if (on != voice_get()) {
        opt = on;
        WritePrivateProfileStringA(INI_APP, "Voices", on ? "1" : "0", INI_FILE);
        if (!on)
            voice_stop();
    }
}

/* live drawers: the code to draw (0 for a voice code, after playing it) */
unsigned voice_code(unsigned c)
{
    if (c < VOICE_CODE || c >= VOICE_END)
        return c;
    if (SKIPPING || !voice_get()) {
        voice_stop();
        return 0;
    }
    if (player()) {
        char name[] = "VOICE\\0000.WAV";
        unsigned n = c - VOICE_CODE;
        for (int i = 9; i >= 6; i--, n /= 10)
            name[i] = '0' + n % 10;
        play(name, 0, SND_ASYNC | SND_FILENAME | SND_NODEFAULT);
    }
    return 0;
}

/* the script's PCM play command (voice.S): the sound, unless a voice follows and will play */
void pcm_play(unsigned num, unsigned vol, const u8 *next)
{
    unsigned c = next[0] & 0x80 ? ((next[0] + 0x80) & 0xFF) << 8 | next[1] : 0;
    if (c >= VOICE_CODE && c < VOICE_END && !SKIPPING && voice_get())
        return;
    ((void (*)(unsigned, unsigned))0x404880)(num, vol);
}
