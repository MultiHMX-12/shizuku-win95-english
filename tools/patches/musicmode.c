/* musicmode.c - music mode, English only (musicmode_sites.S). Each block was two lines:
 *   label  NO.xx  title(x 384)  /  "作曲・編曲"  composer(x 240)
 * English titles are too long for x 384, so a block gets a third line:
 *   label  NO.xx  /  title  /  "Composer"  composer
 * and the whole block moves 32 px left (labels x 96 -> 64, values x 240 -> 208): the drawer
 * drops a glyph that would end past ~616, and the longest title needs 379 px.
 * FUN_0040ee70 (the redraw of one block, y = its first line) calls these instead of the
 * text drawer for the title and the composer; the area it restores first is made to cover
 * the three lines and the whole width. */
typedef void (*text_t)(int, int, const char *, int, int, int, int);
#define draw_text       ((text_t)0x404E90)
#define X               208
#define LINE            30

void mm_title(int x, int y, const char *s, int c, int a, int b, int d)       /* y = line 1 */
{
    draw_text(X, y + LINE, s, c, a, b, d);
}

void mm_name(int x, int y, const char *s, int c, int a, int b, int d)        /* y = line 2 */
{
    draw_text(X, y + LINE, s, c, a, b, d);
}
