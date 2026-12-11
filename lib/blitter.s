; =============================================================================
; (c) 2026 by Piotr Rozentreter (Rozsoft)
; blitter.s - synchronous, opaque rectangular chip-RAM copy
; =============================================================================

    include "hardware.i"

    SECTION blitter_code,CODE
    CNOP 0,4

    XDEF BlitCopyRect

; BlitCopyRect(src, dst, widthBytes, heightRows, srcStrideBytes, dstStrideBytes)
; All six stack arguments are longs, at 8(a6)..28(a6).
; Returns d0 = 0 success, -1 invalid arguments/address overflow, -2 DMA disabled.
; Preserves all other registers, including a5. Uses its own CUSTOM base.
; Caller owns the blitter and supplies valid, non-overlapping chip-RAM buffers.
; Positive strides must be even and >= width; pointers/width must be even.
; Zero width or height succeeds without checking pointers/strides or hardware;
; negative dimensions are always invalid. No clipping or pixel shifting.
BlitCopyRect:
    link a6,#-12
    movem.l d1-d7/a0-a4,-(sp)

    move.l 16(a6),d3
    bmi .invalid
    move.l 20(a6),d1
    bmi .invalid
    tst.l d3
    beq .success
    tst.l d1
    beq .success

    move.l 8(a6),d2
    beq .invalid
    move.l 12(a6),d0
    beq .invalid
    or.l d2,d0
    or.l d3,d0
    or.l 24(a6),d0
    or.l 28(a6),d0
    btst #0,d0
    bne .invalid

    move.l 24(a6),d0
    cmp.l d3,d0
    blt .invalid
    subq.l #1,d1
    bsr .check_span
    tst.l d0
    bne .invalid

    move.l 28(a6),d0
    cmp.l d3,d0
    blt .invalid
    move.l 20(a6),d1
    subq.l #1,d1
    move.l 12(a6),d2
    bsr .check_span
    tst.l d0
    bne .invalid

    lea CUSTOM,a4
    move.w DMACONR(a4),d0
    and.w #$0240,d0
    cmp.w #$0240,d0
    bne .dma_disabled

    move.l 8(a6),a2
    move.l 12(a6),a3
    move.l 24(a6),d4
    move.l 28(a6),d5
    move.l 16(a6),d6

.columns:
    move.l #128,d0
    cmp.l d0,d6
    bhs.s .chunk_ready
    move.l d6,d0
.chunk_ready:
    move.l d0,-4(a6)            ; bytes in this horizontal strip
    move.l d4,d2
    move.l d5,d3
    sub.l d0,d2
    sub.l d0,d3
    move.l #1024,-8(a6)
    cmp.l #32767,d2
    bhi.s .single_row
    cmp.l #32767,d3
    bls.s .modulos_ready
.single_row:
    ; A one-row blit needs no modulo, even for a 32-bit row stride.
    move.l #1,-8(a6)
    moveq #0,d2
    moveq #0,d3
.modulos_ready:
    move.w d2,-10(a6)
    move.w d3,-12(a6)
    move.l a2,a0
    move.l a3,a1
    move.l 20(a6),d7

.rows:
    move.l -8(a6),d1
    cmp.l d1,d7
    bhs.s .rows_ready
    move.l d7,d1
.rows_ready:
    bsr .wait_blit
    move.l a0,BLTAPT(a4)
    move.l a1,BLTDPT(a4)
    move.w #$FFFF,BLTAFWM(a4)
    move.w #$FFFF,BLTALWM(a4)
    move.w #$09F0,BLTCON0(a4)
    move.w #0,BLTCON1(a4)
    move.w -10(a6),BLTAMOD(a4)
    move.w -12(a6),BLTDMOD(a4)
    move.w d1,d0
    lsl.w #6,d0
    move.w -2(a6),d2           ; low word of strip width
    lsr.w #1,d2
    and.w #63,d2               ; 64 words / 1024 rows encode as zero
    or.w d2,d0
    move.w d0,BLTSIZE(a4)

    move.l d4,d2
    move.l d5,d3
    cmp.w #1,d1
    beq.s .advance_rows
    ; Multi-row transfers imply strides <= 32767 + 128, fitting MULU.W.
    mulu.w d1,d2
    mulu.w d1,d3
.advance_rows:
    adda.l d2,a0
    adda.l d3,a1
    sub.l d1,d7
    bne .rows

    move.l -4(a6),d0
    adda.l d0,a2
    adda.l d0,a3
    sub.l d0,d6
    bne .columns
    bsr .wait_blit

.success:
    moveq #0,d0
    bra.s .done
.invalid:
    moveq #-1,d0
    bra.s .done
.dma_disabled:
    moveq #-2,d0
.done:
    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts

.wait_blit:
    tst.w DMACONR(a4)           ; OCS busy-bit read workaround
.busy:
    btst #6,DMACONR(a4)
    bne.s .busy
    rts

; Check exclusive end = pointer + (height-1)*stride + width, without truncating
; a 32x32 product on the 68000. In: d0=stride d1=height-1 d2=pointer d3=width.
; Out: d0=0/-1; scratches d1,d4. No memory or hardware access.
.check_span:
    moveq #0,d4
.multiply:
    lsr.l #1,d1
    bcc.s .no_add
    add.l d0,d4
    bcs.s .span_invalid
.no_add:
    tst.l d1
    beq.s .span_end
    add.l d0,d0
    bcs.s .span_invalid
    bra.s .multiply
.span_end:
    add.l d2,d4
    bcs.s .span_invalid
    add.l d3,d4
    bcs.s .span_invalid
    moveq #0,d0
    rts
.span_invalid:
    moveq #-1,d0
    rts
