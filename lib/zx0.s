; =============================================================================
; (c) 2026 by Piotr Rozentreter (Rozsoft)
; zx0.s - HAS ABI wrapper around zx0_decompress (ZX0 format v2)
; =============================================================================
; Provides stack-frame (link a6) entry point Zx0Decompress(src, dst).
; Core depacker lives in unzx0_68000.s (Emmanuel Marty; zlib). Does not touch
; a5 — safe after TakeSystem() when a5 = CUSTOM ($DFF000).
;
; Dest buffer must hold the full uncompressed size. Overlapping source/dest
; is only valid when the host packer reports a sufficient margin.
;
; Link dependency: unzx0_68000.s
; =============================================================================

    SECTION zx0_code,CODE
    CNOP 0,4

    XDEF Zx0Decompress

    XREF zx0_decompress

; -----------------------------------------------------------------------------
; Function: Zx0Decompress
; Input:  8(a6)=src (u8* compressed), 12(a6)=dst (u8* output buffer)
; Output: none (d0 undefined)
; Description: Decompress ZX0 v2 stream from src into dst via zx0_decompress.
; Notes: Preserves a5. Does not validate sizes; caller supplies a large enough
;        destination. Pair with tools/zx0_packer.py for host compression.
; -----------------------------------------------------------------------------
Zx0Decompress:
    link a6,#0
    movem.l d0-d2/a0-a2,-(sp)
    move.l 8(a6),a0                 ; compressed source
    move.l 12(a6),a1                ; decompression destination
    jsr zx0_decompress
    movem.l (sp)+,d0-d2/a0-a2
    unlk a6
    rts
