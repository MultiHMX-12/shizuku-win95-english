/* nocd_sites.S - no disc check. FUN_004026a0 scans drives A-Z for a CD-ROM holding the game's
 * id file and loops on "insert the CD" otherwise; the drive it finds (0x41895C) is not used
 * elsewhere. was: cmp si,1 / je 4027D9 (found?) -> always found */
        .intel_syntax noprefix

        .section .at_402797, "ax"
        jmp     0x4027D9
        nop
