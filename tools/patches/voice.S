/* voice.S - hook for voice.c */
        .intel_syntax noprefix
        .text

/* scenario text, PCM play command (FUN_00404e90 at 0x405691, was: call 404880h with the
 * sound number and volume on the stack); esi = the text right after the command */
        .globl pcm_play_hook
pcm_play_hook:
        push    esi
        push    dword ptr [esp + 12]
        push    dword ptr [esp + 12]
        call    pcm_play
        add     esp, 12
        ret
