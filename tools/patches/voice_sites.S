/* voice_sites.S - the script's PCM play command goes through pcm_play (voice.c) */
        .intel_syntax noprefix

        .section .at_405691, "ax"
        call    PCM_PLAY_HOOK
