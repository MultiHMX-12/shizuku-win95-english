/* vwf.c - variable-width text for SIZUKU.EXE.
 *
 * The four scenario text drawers (FUN_00404e90 live text, FUN_0040d470 timed live text,
 * FUN_00405f30 redraw after an effect, FUN_004062a0 redraw) test the 15-bit text code before drawing (0 = nothing to
 * draw) and then add a fixed 24 px to x. vwf.S hooks both: the test remembers the code in
 * last_glyph, the advance adds glyph_width() instead of 24.
 */
#include "game.h"

extern const u8 width_table[NCODE];     /* placed by szexe.py after the code */
u16 last_glyph;

int glyph_width(void)
{
    u16 c = last_glyph;
    if (c >= VOICE_CODE && c < VOICE_END)
        return 0;                       /* voice codes (voice.c) take no room */
    return c < NCODE ? width_table[c] : 24;
}
