/* musicmode_sites.S - music mode (FUN_0040ef60, block redraw FUN_0040ee70), English only:
 * a third line per block for the track title, see musicmode.c. */
        .intel_syntax noprefix

/* FUN_0040ee70: restored area (left 240, top y, right 554, bottom y+54)
 * -> left 208, right 639, bottom y+83; NO.xx x 240 -> 208 */
        .section .at_40ee9f, "ax"
        lea     ecx, [eax+0x53]
        .section .at_40eea9, "ax"
        push    639
        .section .at_40eeaf, "ax"
        push    208
        .section .at_40eeed, "ax"
        push    208

/* title and composer draw calls */
        .section .at_40ef10, "ax"
        call    MM_TITLE
        .section .at_40ef3a, "ax"
        call    MM_NAME

/* FUN_0040ef60: labels x 96 -> 64 ("Now playing", "Selected", both "Composer"); the
 * "Composer" labels also move down a line with the names (y 0x82 / 0xE6) */
        .section .at_40efce, "ax"
        push    64
        .section .at_40efea, "ax"
        push    64
        .section .at_40f01f, "ax"
        push    64
        .section .at_40f03b, "ax"
        push    64
        .section .at_40efe5, "ax"
        push    0x82 + 30
        .section .at_40f036, "ax"
        push    0xE6 + 30
