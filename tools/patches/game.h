/* game.h - SIZUKU.EXE (W95, 1996) addresses used by the patches */
#ifndef GAME_H
#define GAME_H

#define A_TEXT_X        0x418A24        /* u16 pen x of the scenario text drawer */
#define A_TEXT_X_TIMED  0x416CB6        /* u16 pen x of the timed text drawer FUN_0040d470 */
#define NCODE           0xA00           /* text codes covered by the width table */
#define VOICE_CODE      0x6000          /* text codes VOICE_CODE + clip: voices (voice.c) */
#define VOICE_END       0x7FFF

#ifndef __ASSEMBLER__
typedef unsigned char u8;
typedef unsigned short u16;
#endif
#endif
