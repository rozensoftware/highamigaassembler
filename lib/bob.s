; =============================================================================
; (c) 2026 by Piotr Rozentreter (Rozsoft)
; bob.s
; BOB runtime helpers (Create, Paste, Save/Restore background)
; Calling convention: link a6,#0 ; args at 8(a6), 12(a6), ...
; =============================================================================
    
    include "hardware.i"

    XREF HeapAlloc
    XREF HeapFree
    XREF gfx_current_mode
    XREF gfx_current_screen_ptr
    XREF gfx_active_playfield
    XREF gfx_pf_bpr
    XREF gfx_pf_row_bytes
    XREF gfx_pf_planes


WAITBLIT:MACRO
	tst DMACONR(a5)			;for compatibility
	btst #6,DMACONR(a5)
	bne.s *-6
	ENDM

    SECTION bob_code,CODE
    CNOP 0,4

; =============================================================================
; Public API
; =============================================================================

; CreateBob(descriptor_ptr, b) -> returns handle in d0 (pointer to runtime struct)
; descriptor layout (word-aligned):
;   DC.L data_ptr
;   DC.L mask_ptr
;   DC.L palette_ptr
;   DC.W width
;   DC.W height
;   DC.W color_count
; b parameter: 0 = don't allocate background, 1 = allocate background
; runtime struct layout (24 bytes):
;   +0:  dc.l data_ptr
;   +4:  dc.l mask_ptr
;   +8:  dc.l bg_ptr (or 0 if no background)
;   +12: dc.l palette_ptr
;   +16: dc.w flags
;          bit0  = has_background (HeapAlloc'd bg at +8)
;          bit15 = owns data/mask (HeapAlloc'd planar buffers at +0/+4)
;                  Set by MirrorBob* and PrintToBob; DestroyBob frees them.
;   +18: dc.w width
;   +20: dc.w height
;   +22: dc.w color_count
;
; -----------------------------------------------------------------------------
; Function: CreateBob
; Input: 8(a6)=descriptor_ptr, 12(a6)=b
; Output: d0=handle or -1 on error
; Description: Allocates a BOB runtime object from a sprite descriptor.
; Notes: Optional background allocation is controlled by the b flag.
; -----------------------------------------------------------------------------
    XDEF CreateBob
CreateBob:
    link a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    ; BOB storage supports lores/hires/dual-playfield plane layouts; HAM6 has
    ; no BOB plane-count mapping and must be rejected explicitly (not treated
    ; as hires). Same mode order as _SetPixel/_gfx_can_plot in lib/graphics.s:
    ; lores -> hires -> dual playfield -> else reject.
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .cb_mode_ok
    cmp.w #1,d0
    beq.s .cb_mode_ok
    cmp.w #3,d0
    beq.s .cb_mode_ok
    bra .cb_fail
.cb_mode_ok:
    move.l 8(a6),a1        ; a1 = descriptor_ptr
    move.l 12(a6),d3       ; d3 = b parameter (0 or 1)
    ; read width/height/color_count from descriptor and save to non-clobbered registers
    move.w 12(a1),d6       ; d6 = width (d4-d7 not clobbered by heap_malloc)
    move.w 14(a1),d7       ; d7 = height
    ; allocate runtime struct (24 bytes)
    move.l #24/2,d0
    move.l d0,-(sp)         ; push size (words) on stack
    jsr HeapAlloc
    addq.l #4,sp            ; clean up stack
    tst.l d0
    beq .cb_fail
    ; Need to reload descriptor_ptr (a1 was clobbered)
    move.l 8(a6),a1        ; a1 = descriptor_ptr (reload from stack frame)
    move.l d0,a2           ; a2 = runtime struct pointer
    ; store data_ptr
    move.l (a1),d4
    move.l d4,(a2)
    ; store mask_ptr
    move.l 4(a1),d4
    move.l d4,4(a2)
    ; initialize bg_ptr to 0
    move.l #0,8(a2)
    ; store palette_ptr from descriptor at offset 8
    move.l 8(a1),d4
    move.l d4,12(a2)
    move.w d3,16(a2)        ; store has_background_flag
    move.w d6,18(a2)
    move.w d7,20(a2)
    ; store color_count from descriptor at offset 16
    move.w 16(a1),d4
    move.w d4,22(a2)

    ; Check if we should allocate background
    tst.w d3
    beq.s .cb_no_background  ; b=0, skip background allocation

    ; --- allocate per-instance background buffer ---
    ; Determine planes/bytes per plane from current gfx mode. Entry already
    ; guarantees mode is 0, 1, or 3 (see .cb_mode_ok above).
    move.w gfx_current_mode,d4
    tst.w d4
    beq.s .cb_lores
    cmp.w #1,d4
    beq.s .cb_hires
    moveq #3,d4                 ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .cb_pl_common
.cb_hires:
    moveq #80,d5          ; bytes_per_plane
    moveq #4,d4           ; planes (reuse d4 for planes)
    bra.s .cb_pl_common
.cb_lores:
    moveq #40,d5
    moveq #5,d4           ; planes (reuse d4 for planes)

.cb_pl_common:
    ; compute chunks = (width + 15) >> 4
    move.w d6,d1          ; width from saved d6
    addi.w #15,d1         ; round up for proper chunk count
    lsr.w #4,d1           ; chunks
    ; words_per_line = chunks * planes
    mulu d4,d1
    ; bytes_per_line = words_per_line * 2
    lsl.l #1,d1
    ; total bytes = bytes_per_line * height
    mulu d7,d1            ; d1 = total bytes for all rows (d7 = height)
    ; add 4 bytes for header (width/height)
    addq.l #4,d1
    ; round up to even before converting to words
    addq.l #1,d1            ; add 1 to round up when dividing
    lsr.l #1,d1             ; convert bytes to words for HeapAlloc (now rounded up)
    move.l d1,-(sp)         ; push size (words) on stack
    jsr HeapAlloc           ; allocates, returns pointer in d0
    addq.l #4,sp            ; clean up stack
    tst.l d0
    beq.s .cb_alloc_fail
    ; write 4-byte header (width/height) at start of buffer and store bg_ptr
    move.l d0,a4              ; a4 = bg_ptr (temporary)
    move.w d6,(a4)            ; store width from d6
    move.w d7,2(a4)           ; store height from d7
    ; store bg_ptr into runtime struct at offset 8 (a2 still valid)
    move.l a4,8(a2)

.cb_no_background:
    ; Return success with handle in d0
    move.l a2,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts
.cb_fail:
    movem.l (sp)+,d1-d7/a0-a4
    moveq #-1,d0
    unlk a6
    rts
.cb_alloc_fail:
    ; allocation of background failed - free runtime struct and return error
    move.l a2,d0
    move.l d0,-(sp)           ; push pointer to free
    jsr HeapFree
    addq.l #4,sp              ; clean up stack
    movem.l (sp)+,d1-d7/a0-a4
    moveq #-1,d0
    unlk a6
    rts

; MirrorBobHorizontally(handle) -> returns new handle in d0
; Creates a new BOB with mirrored data/mask and preserves save_background policy.
; -----------------------------------------------------------------------------
; Function: MirrorBobHorizontally
; Input: 8(a6)=handle
; Output: d0=new handle or -1 on error
; Description: Creates a horizontally mirrored copy of an existing BOB.
; Notes: Preserves the source BOB's background allocation policy.
; -----------------------------------------------------------------------------
    XDEF MirrorBobHorizontally
MirrorBobHorizontally:
    link a6,#0
    ; a5 = CUSTOM after TakeSystem; HeapAlloc/CreateBob scratch it — save/restore.
    movem.l d1-d7/a0-a5,-(sp)

    moveq #0,d0
    move.l d0,a4                   ; a4 = dst_data_ptr (for cleanup)
    move.l d0,a2                   ; a2 = dst_mask_ptr (for cleanup)

    ; BOB storage supports lores/hires/dual-playfield plane layouts; HAM6 is
    ; rejected explicitly (same mode order as CreateBob/_gfx_can_plot).
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_mode_ok
    cmp.w #1,d0
    beq.s .mbh_mode_ok
    cmp.w #3,d0
    beq.s .mbh_mode_ok
    bra .mbh_fail
.mbh_mode_ok:
    move.l 8(a6),a0                ; a0 = source handle
    cmpa.l #0,a0
    beq .mbh_fail

    move.l (a0),a1                 ; source data_ptr
    move.l 4(a0),a3                ; source mask_ptr
    cmpa.l #0,a1
    beq .mbh_fail
    cmpa.l #0,a3
    beq .mbh_fail

    move.w 18(a0),d6               ; blit width (chunk-aligned, optional add_word)
    move.w 20(a0),d7               ; height
    move.w d6,d3                   ; storage chunks follow the blit width
    addi.w #15,d3
    lsr.w #4,d3                    ; d3 = total storage chunks per row
    tst.w d3
    beq .mbh_fail

    move.w d3,d2
    add.w d2,d2                    ; d2 = row_bytes

    ; Allocate mirrored data block: header + row_bytes * (height * planes)
    ; Plane count must match display mode because BOBs are stored interleaved
    ; according to SetGraphicsMode, not according to source color_count.
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_data_5planes
    cmpi.w #1,d0
    beq.s .mbh_data_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbh_have_planes_data
.mbh_data_4planes:
    moveq #4,d0
    bra.s .mbh_have_planes_data
.mbh_data_5planes:
    moveq #5,d0
.mbh_have_planes_data:
    move.w d7,d1
    mulu d0,d1                     ; d1 = pixel lines (height * planes)
    moveq #0,d0
    move.w d2,d0
    mulu d1,d0                     ; d0 = payload bytes
    addq.l #4,d0                   ; + header
    addq.l #1,d0
    lsr.l #1,d0                    ; bytes -> words for HeapAlloc
    move.l d0,-(sp)
    jsr HeapAlloc
    addq.l #4,sp
    tst.l d0
    beq .mbh_fail
    move.l d0,a4                   ; destination data block

    ; Allocate mirrored mask block: header + row_bytes * (height * planes)
    ; Mask payload is row-interleaved like object data in this project.
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_mask_alloc_5planes
    cmpi.w #1,d0
    beq.s .mbh_mask_alloc_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbh_mask_alloc_have_planes
.mbh_mask_alloc_4planes:
    moveq #4,d0
    bra.s .mbh_mask_alloc_have_planes
.mbh_mask_alloc_5planes:
    moveq #5,d0
.mbh_mask_alloc_have_planes:
    move.w d7,d1
    mulu d0,d1                     ; d1 = mask lines (height * planes)
    moveq #0,d0
    move.w d2,d0
    mulu d1,d0                     ; payload bytes for mask
    addq.l #4,d0                   ; + header
    addq.l #1,d0
    lsr.l #1,d0                    ; bytes -> words for HeapAlloc
    move.l d0,-(sp)
    jsr HeapAlloc
    addq.l #4,sp
    tst.l d0
    beq .mbh_fail
    move.l d0,a2                   ; destination mask block

    ; Build temporary descriptor and call CreateBob so background allocation
    ; follows exactly the same behavior as normal BOB creation.
    suba.l #20,sp
    move.l a4,(sp)                 ; data_ptr
    move.l a2,4(sp)                ; mask_ptr
    move.l 12(a0),8(sp)            ; palette_ptr
    move.w d6,12(sp)               ; width
    move.w d7,14(sp)               ; height
    move.w 22(a0),16(sp)           ; color_count

    moveq #0,d0
    move.w 16(a0),d0               ; save_background flag
    andi.w #1,d0
    move.l d0,-(sp)
    lea 4(sp),a0                   ; descriptor pointer
    move.l a0,-(sp)
    jsr CreateBob
    addq.l #8,sp
    adda.l #20,sp

    tst.l d0
    beq .mbh_fail
    cmpi.l #-1,d0
    beq .mbh_fail
    move.l d0,a3                   ; a3 = destination handle

    ; Read stored_width from source data buffer header (offset 0 of data_ptr).
    ; PasteBob blits ceil(handle_width/16) chunks from the start of each
    ; plane-row. Importer add_word puts a trailing zero scroll chunk after the
    ; visible art; a naive full-row bit-reverse would move that pad to the
    ; *leading* word so PasteBob would show pad/garbage instead of the fish.
    ; Detect a trailing all-zero chunk and mirror only the content span, then
    ; clear the trailing dest word(s) so layout stays content|pad.
    move.l 8(a6),a0
    move.l (a0),a1                 ; a1 = source data_ptr
    move.w (a1),d5                 ; d5 = visible width from source header
    move.w d5,(a4)
    move.w d7,2(a4)
    move.w d5,(a2)
    move.w d7,2(a2)

    move.l 8(a6),a0
    move.w 18(a0),d3               ; blit width, including add_word pad
    addi.w #15,d3
    lsr.w #4,d3                    ; d3 = total storage chunks
    move.w d3,d2
    add.w d2,d2                    ; d2 = total row_bytes

    ; Default: mirror every chunk (plain BOBs with no trailing scroll pad).
    move.w d3,d4                   ; d4 = chunks to mirror
    moveq #0,d1                    ; d1 = logical pad bits (none)

    ; Trailing add_word pad heuristic: if every plane-row's last word is 0 in
    ; both data and mask, treat that chunk as scroll padding and exclude it.
    cmp.w #1,d3
    bls.s .mbh_pad_done
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_pad_5planes
    cmpi.w #1,d0
    beq.s .mbh_pad_4planes
    moveq #3,d0
    bra.s .mbh_pad_have_planes
.mbh_pad_4planes:
    moveq #4,d0
    bra.s .mbh_pad_have_planes
.mbh_pad_5planes:
    moveq #5,d0
.mbh_pad_have_planes:
    move.w d7,d5
    mulu d0,d5                     ; d5 = plane-rows to scan
    tst.w d5
    beq.s .mbh_pad_done
    move.w d2,d6
    subq.w #2,d6                   ; d6 = byte offset of last word in row
    move.l 8(a6),a0
    move.l (a0),a1                 ; data payload
    addq.l #4,a1
    move.l 4(a0),a0                ; mask payload
    addq.l #4,a0
    move.w d5,d0
    subq.w #1,d0
.mbh_pad_scan:
    tst.w 0(a1,d6.w)
    bne.s .mbh_pad_done            ; content in last chunk → not add_word pad
    tst.w 0(a0,d6.w)
    bne.s .mbh_pad_done
    adda.w d2,a1
    adda.w d2,a0
    dbra d0,.mbh_pad_scan
    subq.w #1,d4                   ; strip one trailing zero chunk
.mbh_pad_done:

    ; Mirror object data payload (height * planes lines)
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_copy_5planes
    cmpi.w #1,d0
    beq.s .mbh_copy_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbh_have_planes_copy
.mbh_copy_4planes:
    moveq #4,d0
    bra.s .mbh_have_planes_copy
.mbh_copy_5planes:
    moveq #5,d0
.mbh_have_planes_copy:
    move.w d7,d5
    mulu d0,d5                     ; d5 = total pixel lines

    move.l 8(a6),a0                ; source handle
    move.l (a0),a0                 ; source data payload
    addq.l #4,a0
    lea 4(a4),a1                   ; destination data payload
    subq.w #1,d5
    bmi.s .mbh_copy_mask
.mbh_data_loop:
    move.w d4,d0
    move.l a2,-(sp)
    movem.w d1-d4,-(sp)
    bsr MirrorBobLine
    movem.w (sp)+,d1-d4
    move.l (sp)+,a2
    move.w d3,d0
    sub.w d4,d0
    ble.s .mbh_data_advance
    move.l a0,-(sp)
    movea.l a1,a0
    move.w d4,d6
    add.w d6,d6
    adda.w d6,a0
    subq.w #1,d0
.mbh_data_pad_clear:
    clr.w (a0)+
    dbra d0,.mbh_data_pad_clear
    move.l (sp)+,a0
.mbh_data_advance:
    adda.w d2,a0
    adda.w d2,a1
    dbra d5,.mbh_data_loop

.mbh_copy_mask:
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbh_mask_copy_5planes
    cmpi.w #1,d0
    beq.s .mbh_mask_copy_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbh_mask_copy_have_planes
.mbh_mask_copy_4planes:
    moveq #4,d0
    bra.s .mbh_mask_copy_have_planes
.mbh_mask_copy_5planes:
    moveq #5,d0
.mbh_mask_copy_have_planes:
    move.l 8(a6),a0                ; reload source handle after data copy advanced a0
    move.l 4(a0),a0                ; source mask payload
    addq.l #4,a0
    lea 4(a2),a1                   ; destination mask payload
    ; Reload height: MirrorBobLine historically clobbered d7 (chunk counter).
    ; Even with MirrorBobLine preserving d7, prefer the dest handle height.
    move.w 20(a3),d7
    move.w d7,d5
    mulu d0,d5                     ; d5 = mask lines (height * planes)
    subq.w #1,d5
    bmi.s .mbh_success
.mbh_mask_loop:
    move.w d4,d0
    move.l a2,-(sp)
    movem.w d1-d4,-(sp)
    bsr MirrorBobLine
    movem.w (sp)+,d1-d4
    move.l (sp)+,a2
    move.w d3,d0
    sub.w d4,d0
    ble.s .mbh_mask_advance
    move.l a0,-(sp)
    movea.l a1,a0
    move.w d4,d6
    add.w d6,d6
    adda.w d6,a0
    subq.w #1,d0
.mbh_mask_pad_clear:
    clr.w (a0)+
    dbra d0,.mbh_mask_pad_clear
    move.l (sp)+,a0
.mbh_mask_advance:
    adda.w d2,a0
    adda.w d2,a1
    dbra d5,.mbh_mask_loop

.mbh_success:
    ; Mark this handle as owning data/mask blocks so DestroyBob can free them.
    ori.w #$8000,16(a3)
    move.l a3,d0
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

.mbh_fail:
    cmpa.l #0,a2
    beq.s .mbh_skip_free_mask
    move.l a2,-(sp)
    jsr HeapFree
    addq.l #4,sp
.mbh_skip_free_mask:
    cmpa.l #0,a4
    beq.s .mbh_fail_return
    move.l a4,-(sp)
    jsr HeapFree
    addq.l #4,sp
.mbh_fail_return:
    movem.l (sp)+,d1-d7/a0-a5
    moveq #-1,d0
    unlk a6
    rts

; MirrorBobVertically(handle) -> returns new handle in d0
; Creates a new BOB with vertically mirrored data/mask and preserves save_background policy.
; -----------------------------------------------------------------------------
; Function: MirrorBobVertically
; Input: 8(a6)=handle
; Output: d0=new handle or -1 on error
; Description: Creates a vertically mirrored copy of an existing BOB.
; Notes: Preserves the source BOB's background allocation policy.
; -----------------------------------------------------------------------------
    XDEF MirrorBobVertically
MirrorBobVertically:
    link a6,#0
    ; a5 = CUSTOM after TakeSystem; HeapAlloc/CreateBob scratch it — save/restore.
    movem.l d1-d7/a0-a5,-(sp)

    moveq #0,d0
    move.l d0,a4                   ; a4 = dst_data_ptr (for cleanup)
    move.l d0,a2                   ; a2 = dst_mask_ptr (for cleanup)

    ; BOB storage supports lores/hires/dual-playfield plane layouts; HAM6 is
    ; rejected explicitly (same mode order as CreateBob/_gfx_can_plot).
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbv_mode_ok
    cmp.w #1,d0
    beq.s .mbv_mode_ok
    cmp.w #3,d0
    beq.s .mbv_mode_ok
    bra .mbv_fail
.mbv_mode_ok:
    move.l 8(a6),a0                ; a0 = source handle
    cmpa.l #0,a0
    beq .mbv_fail

    move.l (a0),a1                 ; source data_ptr
    move.l 4(a0),a3                ; source mask_ptr
    cmpa.l #0,a1
    beq .mbv_fail
    cmpa.l #0,a3
    beq .mbv_fail

    move.w 18(a0),d6               ; blit width (chunk-aligned, optional add_word)
    move.w 20(a0),d7               ; height
    move.w d6,d3
    addi.w #15,d3
    lsr.w #4,d3                    ; d3 = storage chunks
    tst.w d3
    beq .mbv_fail

    move.w d3,d2
    add.w d2,d2                    ; d2 = row_bytes

    ; Allocate mirrored data block: header + row_bytes * (height * planes)
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbv_data_5planes
    cmpi.w #1,d0
    beq.s .mbv_data_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbv_have_planes_data
.mbv_data_4planes:
    moveq #4,d0
    bra.s .mbv_have_planes_data
.mbv_data_5planes:
    moveq #5,d0
.mbv_have_planes_data:
    move.w d7,d1
    mulu d0,d1                     ; d1 = pixel lines (height * planes)
    moveq #0,d0
    move.w d2,d0
    mulu d1,d0                     ; d0 = payload bytes
    addq.l #4,d0                   ; + header
    addq.l #1,d0
    lsr.l #1,d0                    ; bytes -> words for HeapAlloc
    move.l d0,-(sp)
    jsr HeapAlloc
    addq.l #4,sp
    tst.l d0
    beq .mbv_fail
    move.l d0,a4                   ; destination data block

    ; Allocate mirrored mask block: header + row_bytes * (height * planes)
    move.w gfx_current_mode,d0
    tst.w d0
    beq.s .mbv_mask_5planes
    cmpi.w #1,d0
    beq.s .mbv_mask_4planes
    moveq #3,d0                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbv_have_mask_planes
.mbv_mask_4planes:
    moveq #4,d0
    bra.s .mbv_have_mask_planes
.mbv_mask_5planes:
    moveq #5,d0
.mbv_have_mask_planes:
    move.w d7,d1
    mulu d0,d1                     ; d1 = mask lines (height * planes)
    moveq #0,d0
    move.w d2,d0
    mulu d1,d0                     ; payload bytes for mask
    addq.l #4,d0                   ; + header
    addq.l #1,d0
    lsr.l #1,d0                    ; bytes -> words for HeapAlloc
    move.l d0,-(sp)
    jsr HeapAlloc
    addq.l #4,sp
    tst.l d0
    beq .mbv_fail
    move.l d0,a2                   ; destination mask block

    ; Build temporary descriptor and call CreateBob so background allocation
    ; follows exactly the same behavior as normal BOB creation.
    suba.l #20,sp
    move.l a4,(sp)                 ; data_ptr
    move.l a2,4(sp)                ; mask_ptr
    move.l 12(a0),8(sp)            ; palette_ptr
    move.w d6,12(sp)               ; width
    move.w d7,14(sp)               ; height
    move.w 22(a0),16(sp)           ; color_count

    moveq #0,d0
    move.w 16(a0),d0               ; save_background flag
    andi.w #1,d0
    move.l d0,-(sp)
    lea 4(sp),a0                   ; descriptor pointer
    move.l a0,-(sp)
    jsr CreateBob
    addq.l #8,sp
    adda.l #20,sp

    tst.l d0
    beq .mbv_fail
    cmpi.l #-1,d0
    beq .mbv_fail
    move.l d0,a3                   ; a3 = destination handle

    ; Ensure headers are present in mirrored source blocks
    move.l 8(a6),a0
    move.l (a0),a1
    move.w (a1),d5                 ; visible width from source header
    move.w d5,(a4)
    move.w d7,2(a4)
    move.w d5,(a2)
    move.w d7,2(a2)

    ; Recompute row geometry for row-group copy loops.
    ; Data/mask are row-interleaved: for each image row, plane0 comes first,
    ; then plane1, and so on. Vertical mirroring must reverse image rows while
    ; preserving plane order inside each row group.
    move.l 8(a6),a0
    move.w 18(a0),d3               ; blit width, including add_word pad
    addi.w #15,d3
    lsr.w #4,d3                    ; d3 = storage chunks per plane-row
    move.w d3,d2
    add.w d2,d2                    ; d2 = bytes per plane-row

    move.w gfx_current_mode,d4
    tst.w d4
    beq.s .mbv_copy_5planes
    cmpi.w #1,d4
    beq.s .mbv_copy_4planes
    moveq #3,d4                    ; dual playfield: 3 owned planes (only remaining possibility)
    bra.s .mbv_have_planes
.mbv_copy_4planes:
    moveq #4,d4
    bra.s .mbv_have_planes
.mbv_copy_5planes:
    moveq #5,d4
.mbv_have_planes:
    moveq #0,d1
    move.w d2,d1
    mulu d4,d1                     ; d1 = bytes per image row group

    ; Vertical mirror object data payload by whole image rows.
    move.w d7,d5
    subq.w #1,d5
    bmi.s .mbv_copy_mask

    move.l 8(a6),a0                ; source handle
    move.l (a0),a0                 ; source data payload base
    addq.l #4,a0
    moveq #0,d0
    move.w d5,d0
    mulu d1,d0
    adda.l d0,a0                   ; a0 = last image row group in source
    lea 4(a4),a1                   ; destination data payload

.mbv_data_loop:
    move.w d4,d6
    subq.w #1,d6
.mbv_data_plane_loop:
    move.w d3,d0
    subq.w #1,d0
    bmi.s .mbv_data_plane_done
.mbv_data_word_loop:
    move.w (a0)+,(a1)+
    dbra d0,.mbv_data_word_loop
.mbv_data_plane_done:
    dbra d6,.mbv_data_plane_loop
    suba.l d1,a0
    suba.l d1,a0
    dbra d5,.mbv_data_loop

.mbv_copy_mask:
    move.w d7,d5
    subq.w #1,d5
    bmi.s .mbv_success

    move.l 8(a6),a0                ; source handle
    move.l 4(a0),a0                ; source mask payload base
    addq.l #4,a0
    moveq #0,d0
    move.w d5,d0
    mulu d1,d0
    adda.l d0,a0                   ; a0 = last image row group in source mask
    lea 4(a2),a1                   ; destination mask payload

.mbv_mask_loop:
    move.w d4,d6
    subq.w #1,d6
.mbv_mask_plane_loop:
    move.w d3,d0
    subq.w #1,d0
    bmi.s .mbv_mask_plane_done
.mbv_mask_word_loop:
    move.w (a0)+,(a1)+
    dbra d0,.mbv_mask_word_loop
.mbv_mask_plane_done:
    dbra d6,.mbv_mask_plane_loop
    suba.l d1,a0
    suba.l d1,a0
    dbra d5,.mbv_mask_loop

.mbv_success:
    ; Mark this handle as owning data/mask blocks so DestroyBob can free them.
    ori.w #$8000,16(a3)
    move.l a3,d0
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

.mbv_fail:
    cmpa.l #0,a2
    beq.s .mbv_skip_free_mask
    move.l a2,-(sp)
    jsr HeapFree
    addq.l #4,sp
.mbv_skip_free_mask:
    cmpa.l #0,a4
    beq.s .mbv_fail_return
    move.l a4,-(sp)
    jsr HeapFree
    addq.l #4,sp
.mbv_fail_return:
    movem.l (sp)+,d1-d7/a0-a5
    moveq #-1,d0
    unlk a6
    rts

; MirrorBobLine
; Input:
;   A0 = source line start (word-aligned)
;   A1 = destination line start
;   D0.W = visible chunks (16-pixel words in logical image span)
;   D1.W = logical pad bits (visible_chunks*16 - logical_width)
; Preserves A0/A1 and D5-D7 so MirrorBobHorizontally can keep height (D7)
; and the plane-row counter (D5) across calls. Clobbers D0/D2-D4 and A2.
MirrorBobLine:
    movem.l d5-d7,-(sp)
    move.l a1,-(sp)
    move.w d0,d7
    subq.w #1,d7
    bmi.s .mbl_restore

    move.w d7,d6
    add.w d6,d6
    lea 0(a0,d6.w),a2              ; a2 = source line last word

    move.w (a2),d0
    bsr BitReverse16
    move.w d0,d4                   ; d4 = reversed current word

    tst.w d1
    beq.s .mbl_no_shift

    moveq #16,d6
    sub.w d1,d6                    ; d6 = right-shift amount
    tst.w d7
    beq.s .mbl_last_shifted

.mbl_shift_loop:
    subq.l #2,a2
    move.w (a2),d0
    bsr BitReverse16

    move.w d4,d2
    lsl.w d1,d2
    move.w d0,d3
    lsr.w d6,d3
    or.w d3,d2
    move.w d2,(a1)+
    move.w d0,d4

    subq.w #1,d7
    bne.s .mbl_shift_loop

.mbl_last_shifted:
    move.w d4,d2
    lsl.w d1,d2
    move.w d2,(a1)+
    bra.s .mbl_restore

.mbl_no_shift:
    move.w d4,(a1)+
    tst.w d7
    beq.s .mbl_restore
.mbl_copy_loop:
    subq.l #2,a2
    move.w (a2),d0
    bsr BitReverse16
    move.w d0,(a1)+
    subq.w #1,d7
    bne.s .mbl_copy_loop

.mbl_restore:
    move.l (sp)+,a1
    movem.l (sp)+,d5-d7
.mbl_done:
    rts

; BitReverse16
; Input: D0.W
; Output: D0.W with reversed bit order
BitReverse16:
    move.w d0,d2
    andi.w #$5555,d0
    lsl.w #1,d0
    lsr.w #1,d2
    andi.w #$5555,d2
    or.w d2,d0

    move.w d0,d2
    andi.w #$3333,d0
    lsl.w #2,d0
    lsr.w #2,d2
    andi.w #$3333,d2
    or.w d2,d0

    move.w d0,d2
    andi.w #$0F0F,d0
    lsl.w #4,d0
    lsr.w #4,d2
    andi.w #$0F0F,d2
    or.w d2,d0

    rol.w #8,d0
    rts

; DestroyBob(handle)
; Frees the per-instance background buffer (if allocated) and the runtime struct
; -----------------------------------------------------------------------------
; Function: DestroyBob
; Input: 8(a6)=handle
; Output: none
; Description: Releases a BOB handle and any owned buffers.
; Notes: Frees background, mirrored data, and mirrored mask blocks when present.
; -----------------------------------------------------------------------------
    XDEF DestroyBob
DestroyBob:
    link a6,#0
    movem.l d0-d1/a0,-(sp)
    
    move.l 8(a6),a0        ; a0 = handle (runtime struct)
    cmpa.l #0,a0
    beq.s .db_done         ; null handle, nothing to free

    ; bit0: has background buffer, bit15: owns data/mask blocks
    move.w 16(a0),d1

    move.w d1,d0
    andi.w #1,d0
    beq.s .db_skip_bg      ; flag=0, no background was allocated
    
    ; free background buffer (at offset 8)
    move.l 8(a0),d0
    tst.l d0
    beq.s .db_skip_bg      ; sanity check: bg_ptr is null
    move.l d0,a0
    move.l a0,-(sp)        ; push bg_ptr
    jsr HeapFree          ; a0 already contains bg_ptr
    addq.l #4,sp           ; clean up stack
    move.l 8(a6),a0        ; restore handle pointer
    
.db_skip_bg:
    move.w d1,d0
    andi.w #$8000,d0
    beq.s .db_skip_owned_data

    ; free data block owned by mirrored BOB
    move.l (a0),d0
    tst.l d0
    beq.s .db_skip_owned_mask
    move.l d0,-(sp)
    jsr HeapFree
    addq.l #4,sp

.db_skip_owned_mask:
    ; free mask block owned by mirrored BOB
    move.l 4(a0),d0
    tst.l d0
    beq.s .db_skip_owned_data
    move.l d0,-(sp)
    jsr HeapFree
    addq.l #4,sp

.db_skip_owned_data:
    ; free runtime struct itself (a0 = handle)
    move.l 8(a6),d0
    move.l d0,-(sp)
    jsr HeapFree
    addq.l #4,sp
    
.db_done:
    movem.l (sp)+,d0-d1/a0
    unlk a6
    rts

; =============================================================================
; BobBindFromBuffer(buf, buf_size, desc_out) -> int
; Parses an ABOB binary blob in CHIP RAM into a CreateBob-compatible
; 18-byte descriptor (DC.L data, DC.L mask, DC.L palette, DC.W w, DC.W h,
; DC.W colors). No allocations — pointers aim into the buffer itself.
;
; Returns 0 on success, negative error on failure:
;   -1  bad magic (not 'ABOB')
;   -2  bad version (not 1)
;   -3  truncated / buf_size too small
;   -4  bad geometry (zero width/height/planes or planes > 5)
;
; Stack frame: 8(a6)=buf, 12(a6)=buf_size, 16(a6)=desc_out
; =============================================================================
    XDEF BobBindFromBuffer
BobBindFromBuffer:
    link a6,#0
    movem.l d1-d4/a0-a2,-(sp)

    move.l 8(a6),a0             ; a0 = buf
    move.l 12(a6),d1            ; d1 = buf_size
    move.l 16(a6),a2            ; a2 = desc_out

    ; --- Check minimum header size (16 bytes) ---
    cmp.l #16,d1
    blt .bbfb_err_trunc

    ; --- Check magic 'ABOB' ($41424F42) ---
    cmp.l #$41424F42,(a0)
    bne .bbfb_err_magic

    ; --- Check version == 1 ---
    cmp.w #1,4(a0)
    bne .bbfb_err_version

    ; --- Read geometry from header ---
    move.w 6(a0),d2             ; d2 = width (conv_w)
    move.w 8(a0),d3             ; d3 = height
    move.w 10(a0),d4            ; d4 = planes

    ; Validate geometry
    tst.w d2
    beq .bbfb_err_geom
    tst.w d3
    beq .bbfb_err_geom
    tst.w d4
    beq .bbfb_err_geom
    cmp.w #5,d4
    bhi .bbfb_err_geom

    ; --- Compute expected sizes ---
    ; max_colors at offset 12; must be non-zero and <= 32
    moveq #0,d0
    move.w 12(a0),d0           ; d0 = max_colors
    tst.w d0
    beq .bbfb_err_geom
    cmp.w #32,d0
    bhi .bbfb_err_geom

    ; palette_size = max_colors * 2
    move.l d0,d1
    add.l d1,d1                ; d1 = palette bytes

    ; header = 16, then palette, then data block, then mask block
    ; data block payload: chunks_per_row * planes * height words + 4 (header)
    ; mask block same size
    ; chunks = (stored_w + 15) / 16  — but stored_w is first word of data block
    ; For size validation use conv_w from header (which is >= stored_w)
    move.w d2,d0
    addi.w #15,d0
    lsr.w #4,d0                ; d0 = chunks (from conv_w)
    moveq #0,d1
    move.w d0,d1               ; d1 = chunks (long)

    ; words_per_row = chunks * planes
    moveq #0,d0
    move.w d4,d0               ; d0 = planes (long)
    mulu d1,d0                 ; d0 = words per image row (chunks * planes)

    ; total_data_words = words_per_row * height
    moveq #0,d1
    move.w d3,d1               ; d1 = height (long)
    mulu d1,d0                 ; d0 = total planar words per block

    ; block_bytes = total_data_words * 2 + 4 (header)
    add.l d0,d0                ; d0 = payload bytes
    addq.l #4,d0               ; + 4 for stored_w/h header

    ; total_min = 16 (hdr) + palette_bytes + data_block + mask_block
    moveq #0,d1
    move.w 12(a0),d1           ; max_colors
    add.l d1,d1                ; palette bytes

    move.l d0,d4               ; d4 = one block size (data or mask)
    add.l d0,d1                ; + data block
    add.l d0,d1                ; + mask block
    addi.l #16,d1              ; + header

    ; Compare with buf_size
    cmp.l 12(a6),d1
    bgt .bbfb_err_trunc

    ; --- Fill descriptor at (a2) ---
    ; palette starts at buf + 16
    lea 16(a0),a1              ; a1 = palette ptr

    ; data block starts at buf + 16 + palette_bytes
    moveq #0,d0
    move.w 12(a0),d0           ; max_colors
    add.l d0,d0                ; palette bytes
    lea 16(a0,d0.l),a0        ; a0 = data block start (we consumed buf base)

    ; desc_out +0: data_ptr (points to data block in buffer, including u16 w,h header)
    move.l a0,(a2)

    ; desc_out +4: mask_ptr = data_ptr + block_size
    move.l a0,d0
    add.l d4,d0                ; d0 = mask block start
    move.l d0,4(a2)

    ; desc_out +8: palette_ptr
    move.l a1,8(a2)

    ; desc_out +12: width (conv_w from header)
    move.l 8(a6),a0            ; reload buf base for header reads
    move.w 6(a0),12(a2)

    ; desc_out +14: height
    move.w 8(a0),14(a2)

    ; desc_out +16: color_count (max_colors)
    move.w 12(a0),16(a2)

    moveq #0,d0
    movem.l (sp)+,d1-d4/a0-a2
    unlk a6
    rts

.bbfb_err_magic:
    moveq #-1,d0
    movem.l (sp)+,d1-d4/a0-a2
    unlk a6
    rts

.bbfb_err_version:
    moveq #-2,d0
    movem.l (sp)+,d1-d4/a0-a2
    unlk a6
    rts

.bbfb_err_trunc:
    moveq #-3,d0
    movem.l (sp)+,d1-d4/a0-a2
    unlk a6
    rts

.bbfb_err_geom:
    moveq #-4,d0
    movem.l (sp)+,d1-d4/a0-a2
    unlk a6
    rts

; =============================================================================
; CreateBobFromBuffer(buf, buf_size, save_background) -> int
; Convenience: BobBindFromBuffer into a stack-local descriptor, then CreateBob.
; Returns handle (>0) on success, or negative error from BobBindFromBuffer,
; or -1 (CreateBob failure).
;
; Stack frame: 8(a6)=buf, 12(a6)=buf_size, 16(a6)=save_background
; =============================================================================
    XDEF CreateBobFromBuffer
CreateBobFromBuffer:
    link a6,#-20                ; 18 bytes for descriptor, padded to 20
    movem.l d1-d2/a0-a1,-(sp)

    ; BobBindFromBuffer(buf, buf_size, &local_desc)
    lea -20(a6),a0              ; a0 = descriptor on stack
    move.l a0,-(sp)             ; push desc_out
    move.l 12(a6),-(sp)        ; push buf_size
    move.l 8(a6),-(sp)         ; push buf
    jsr BobBindFromBuffer
    lea 12(sp),sp               ; clean 3 longs

    tst.l d0
    bmi.s .cbfb_fail            ; negative = parse error, propagate

    ; CreateBob(&local_desc, save_background)
    move.l 16(a6),-(sp)        ; push save_background
    lea -20(a6),a0
    move.l a0,-(sp)             ; push descriptor_ptr
    jsr CreateBob
    addq.l #8,sp               ; clean 2 longs
    ; d0 = handle or -1

.cbfb_fail:
    movem.l (sp)+,d1-d2/a0-a1
    unlk a6
    rts

SCREEN_WIDTH320      = 320
SCREEN_WIDTH640      = 640
SCREEN_HEIGHT        = 256
BITPLANES320         = 5
BITPLANES640         = 4
BITPLANESDUALPF      = 3            ; dual playfield: 3 owned planes per playfield

; Registers used: a0,a1,a2,a5(CUSTOM-preserved),d0,d1,d2
DrawBobWithMask:
    move.w gfx_current_mode,d6
    tst.w d6
    beq.s .dbm_lores_body
    cmp.w #1,d6
    beq DrawBobWithMaskHires
    cmp.w #3,d6
    beq DrawBobWithMaskDualpf
    rts
.dbm_lores_body:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1		        ; Convert Y pos into offset
    add.l	d1,a2			                ; Add offset to destination
    ext.l	d0			                    ; Clear top bits of D0
    ror.l	#4,d0			                ; Roll shift bits to top word
    add.w	d0,d0			                ; Bottom word: convert to byte offset
    adda.w	d0,a2			                ; Add byte offset to destination
    swap	d0			                    ; Move shift value to top word

    ; Wait for blitter
    WAITBLIT

    move.l	a1,BLTAPT(a5)		        ; Source A = Mask
    move.l	a0,BLTBPT(a5)		        ; Source B = Object
    move.l	a2,BLTCPT(a5)		        ; Source C = Background
    move.l	a2,BLTDPT(a5)		        ; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)	        ; No first word masking
    move.w	#$FFFF,BLTALWM(a5)	        ; No last word masking
    move.w	d0,BLTCON1(a5)		        ; Use shift for source B
    or.w	#$0FCA,d0		            ; USEA,B, C and D. Minterm $CA, D=AB+/AC
    move.w	d0,BLTCON0(a5)		 	
    move.w	#0,BLTAMOD(a5)		        ; No modulo - data is contiguous per plane
    move.w	#0,BLTBMOD(a5)		        ; No modulo - data is contiguous per plane

    ; chunks = ceil(width/16); modulo = 40 - chunks*2 (320px stride = 40 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 40 - chunks*2
    move.w  d2,BLTDMOD(a5)
    move.w  d2,BLTCMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES320,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

DrawBobWithMaskHires:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1		        ; Convert Y pos into offset
    add.l	d1,a2			                ; Add offset to destination
    ext.l	d0			                    ; Clear top bits of D0
    ror.l	#4,d0			                ; Roll shift bits to top word
    add.w	d0,d0			                ; Bottom word: convert to byte offset
    adda.w	d0,a2			                ; Add byte offset to destination
    swap	d0			                    ; Move shift value to top word

    ; Wait for blitter
    WAITBLIT

    move.l	a1,BLTAPT(a5)		        ; Source A = Mask
    move.l	a0,BLTBPT(a5)		        ; Source B = Object
    move.l	a2,BLTCPT(a5)		        ; Source C = Background
    move.l	a2,BLTDPT(a5)		        ; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)	        ; No first word masking
    move.w	#$FFFF,BLTALWM(a5)	        ; No last word masking
    move.w	d0,BLTCON1(a5)		        ; Use shift for source B
    or.w	#$0FCA,d0		            ; USEA,B, C and D. Minterm $CA, D=AB+/AC
    move.w	d0,BLTCON0(a5)		 	
    move.w	#0,BLTAMOD(a5)		        ; No modulo - data is contiguous per plane
    move.w	#0,BLTBMOD(a5)		        ; No modulo - data is contiguous per plane

    ; chunks = ceil(width/16); modulo = 80 - chunks*2 (640px stride = 80 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 80 - chunks*2
    move.w  d2,BLTDMOD(a5)
    move.w  d2,BLTCMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES640,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

; DrawBobWithMaskDualpf: dual-playfield sibling of DrawBobWithMaskHires - masks
; the paste into only the active playfield's 3 owned planes.
DrawBobWithMaskDualpf:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    mulu	#240,d1		        ; Convert Y pos into offset (240 = one 6-plane scanline)
    add.l	d1,a2			                ; Add offset to destination
    ext.l	d0			                    ; Clear top bits of D0
    ror.l	#4,d0			                ; Roll shift bits to top word
    add.w	d0,d0			                ; Bottom word: convert to byte offset
    adda.w	d0,a2			                ; Add byte offset to destination
    ; d1 free here - only held the Y offset consumed by add.l above, never
    ; read again in this routine - safe to reuse for the playfield byte
    ; offset (0=PF1, 40=PF2).
    moveq #0,d1
    cmp.w #2,gfx_active_playfield
    bne.s .dbmd_pf_ready
    moveq #40,d1
.dbmd_pf_ready:
    adda.w	d1,a2
    swap	d0			                    ; Move shift value to top word

    ; BOB data now has exactly BITPLANESDUALPF (3) real bitplanes/row,
    ; matching dual playfield's 3 owned planes 1:1 (both data and mask are
    ; fully contiguous, row-interleaved, no padding between planes/rows),
    ; so a single BLTSIZE run of height*3 units advances source and dest in
    ; lockstep with zero source modulo - no per-plane skip loop needed.
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 = bytes per plane-row

    move.w  #80,d2
    sub.w   d3,d2                   ; d2 = dest modulo (80 = 3 owned planes/scanline)

    WAITBLIT

    move.l	a1,BLTAPT(a5)		        ; Source A = Mask
    move.l	a0,BLTBPT(a5)		        ; Source B = Object
    move.l	a2,BLTCPT(a5)		        ; Source C = Background
    move.l	a2,BLTDPT(a5)		        ; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)	        ; No first word masking
    move.w	#$FFFF,BLTALWM(a5)	        ; No last word masking
    move.w	d0,BLTCON1(a5)		        ; Use shift for source B
    move.w  d0,d4
    or.w	#$0FCA,d4		            ; USEA,B, C and D. Minterm $CA, D=AB+/AC
    move.w	d4,BLTCON0(a5)
    move.w  #0,BLTAMOD(a5)          ; mask data contiguous, no gap
    move.w  #0,BLTBMOD(a5)          ; object data contiguous, no gap
    move.w  d2,BLTDMOD(a5)
    move.w  d2,BLTCMOD(a5)

    move.w  d5,d4                   ; d4 = height
    mulu    #BITPLANESDUALPF,d4     ; d4 = height * 3 owned planes
    lsl.w   #6,d4                   ; shift into bits 15-6
    or.w    d7,d4
    move.w  d4,BLTSIZE(a5)
    rts

; DrawBob: paste bob without mask (opaque copy)
; Expects same register convention as DrawBobWithMask320:
; A0 = object pixel data (skip header already done by caller)
; D0.W = X pos, D1.W = Y pos, D4.W = bob width, D5.W = bob height
; Uses A2 = playfield base (computed here)
DrawBob:
    move.w gfx_current_mode,d6
    tst.w d6
    beq.s .db_lores_body
    cmp.w #1,d6
    beq DrawBobHires
    cmp.w #3,d6
    beq DrawBobDualpf
    rts
.db_lores_body:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1		        ; Convert Y pos into offset
    add.l	d1,a2			    ; Add offset to destination
    ext.l	d0					; Clear top bits of D0
    ror.l	#4,d0				; Roll shift bits to top word
    add.w	d0,d0				; Bottom word: convert to byte offset
    adda.w	d0,a2				; Add byte offset to destination
    swap	d0					; Move shift value to top word

    ; Wait for blitter
    WAITBLIT

    move.l	a0,BLTAPT(a5)		; Source A = Object (opaque source)
    move.l	a2,BLTDPT(a5)		; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)		; No first word masking
    move.w	#$FFFF,BLTALWM(a5)		; No last word masking
    or.w #$09F0,d0		        ; Minterm for D = A (opaque copy)
    move.w	d0,BLTCON0(a5) 		; Use shift value in BLTCON0
    move.w #0,BLTCON1(a5) 		; No shift in BLTCON1
    move.w	#0,BLTAMOD(a5) 		; No modulo - data is contiguous per plane

    ; BLTSIZE = ((height*planes) << 6) | (chunks)
    ; chunks = ceil(width/16); modulo = 40 - chunks*2 (320px stride = 40 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 40 - chunks*2
    move.w  d2,BLTDMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES320,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

DrawBobHires:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1		        ; Convert Y pos into offset
    add.l	d1,a2			    ; Add offset to destination
    ext.l	d0					; Clear top bits of D0
    ror.l	#4,d0				; Roll shift bits to top word
    add.w	d0,d0				; Bottom word: convert to byte offset
    adda.w	d0,a2				; Add byte offset to destination
    swap	d0					; Move shift value to top word

    ; Wait for blitter
    WAITBLIT

    move.l	a0,BLTAPT(a5)		; Source A = Object (opaque source)
    move.l	a2,BLTDPT(a5)		; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)		; No first word masking
    move.w	#$FFFF,BLTALWM(a5)		; No last word masking
    or.w #$09F0,d0		        ; Minterm for D = A (opaque copy)
    move.w	d0,BLTCON0(a5) 		; Use shift value in BLTCON0
    move.w #0,BLTCON1(a5) 		; No shift in BLTCON1
    move.w	#0,BLTAMOD(a5) 		; No modulo - data is contiguous per plane

    ; BLTSIZE = ((height*planes) << 6) | (chunks)
    ; chunks = ceil(width/16); modulo = 80 - chunks*2 (640px stride = 80 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 80 - chunks*2
    move.w  d2,BLTDMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES640,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)

    ;move.w	#(64*BITPLANES640)<<6|(80/16),BLTSIZE(a5)
    rts

; DrawBobDualpf: dual-playfield sibling of DrawBobHires - opaque paste into
; only the active playfield's 3 owned planes.
DrawBobDualpf:
    move.l gfx_current_screen_ptr,a2        ; APTR interleaved playfield
    mulu	#240,d1		    ; Convert Y pos into offset (240 = one 6-plane scanline)
    add.l	d1,a2			    ; Add offset to destination
    ext.l	d0					; Clear top bits of D0
    ror.l	#4,d0				; Roll shift bits to top word
    add.w	d0,d0				; Bottom word: convert to byte offset
    adda.w	d0,a2				; Add byte offset to destination
    ; d1 free here - only held the Y offset consumed by add.l above, never
    ; read again in this routine - safe to reuse for the playfield byte
    ; offset (0=PF1, 40=PF2).
    moveq #0,d1
    cmp.w #2,gfx_active_playfield
    bne.s .dbd_pf_ready
    moveq #40,d1
.dbd_pf_ready:
    adda.w	d1,a2
    swap	d0					; Move shift value to top word

    ; BOB data now has exactly BITPLANESDUALPF (3) real bitplanes/row,
    ; matching dual playfield's 3 owned planes 1:1 (contiguous, no padding
    ; between planes/rows), so a single BLTSIZE run of height*3 units
    ; advances source and dest in lockstep with zero source modulo.
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 = bytes per plane-row

    move.w  #80,d2
    sub.w   d3,d2                   ; d2 = dest modulo (80 = 3 owned planes/scanline)

    WAITBLIT

    move.l	a0,BLTAPT(a5)		; Source A = Object (opaque source)
    move.l	a2,BLTDPT(a5)		; Destination = Background
    move.w	#$FFFF,BLTAFWM(a5)		; No first word masking
    move.w	#$FFFF,BLTALWM(a5)		; No last word masking
    move.w  d0,d4
    or.w #$09F0,d4		        ; Minterm for D = A (opaque copy)
    move.w	d4,BLTCON0(a5) 		; Use shift value in BLTCON0
    move.w #0,BLTCON1(a5) 		; No shift in BLTCON1
    move.w  #0,BLTAMOD(a5)          ; source data contiguous, no gap
    move.w  d2,BLTDMOD(a5)

    move.w  d5,d4                   ; d4 = height
    mulu    #BITPLANESDUALPF,d4     ; d4 = height * 3 owned planes
    lsl.w   #6,d4                   ; shift into bits 15-6
    or.w    d7,d4
    move.w  d4,BLTSIZE(a5)
    rts

; PasteBob(handle, x, y, mode)
; mode: 0 = opaque draw (copy), 1 = use mask (transparent)
; Uses blitter with shift to support arbitrary X positions
; -----------------------------------------------------------------------------
; Function: PasteBob
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y, 20(a6)=mode
; Output: d0=0
; Description: Pastes a BOB onto the current screen.
; Notes: Mode 0 draws opaque; mode 1 uses the mask for transparency.
; -----------------------------------------------------------------------------
    XDEF PasteBob
PasteBob:
    link a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    ; Blitter ops require a5=CUSTOM; repair if a caller/library scratched it.
    lea CUSTOM,a5
    
    move.l 8(a6),a1        ; a1 = handle (runtime struct pointer)
    move.l 12(a6),d0       ; d0 = x
    move.l 16(a6),d1       ; d1 = y
    move.l 20(a6),d2       ; d2 = mode
    
    ; Load runtime struct fields directly from handle
    move.l (a1),a0         ; a0 = data_ptr
    move.l 4(a1),a3        ; a3 = mask_ptr
    move.w 18(a1),d4       ; d4 = width
    move.w 20(a1),d5       ; d5 = height
    
    ; Check mode: 0=opaque, 1=masked
    tst.l d2
    bne.s .pb_masked

.pb_opaque:
    ; Opaque (no mask): delegate to DrawBob which handles
    ; blit setup for 320x256 (5 bitplanes)
    ; Prepare A0 = object data ptr (skip header)
    ; D0 = x, D1 = y, D4 = width, D5 = height already set
    
    ;skip header (each block starts with DC.W width, DC.W height)
    addq.l  #4,a0           ; a0 -> object pixel data

    jsr DrawBob

    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts

.pb_masked:
    ; Masked (transparent): delegate to DrawBob which handles
    ; mask/object/background blit setup for 320x256 (5 bitplanes)
    ; Prepare A0 = object data ptr (skip header), A1 = mask ptr (skip header)
    ; D0 = x, D1 = y, D4 = width, D5 = height already set
    
    ;skip headers (each block starts with DC.W width, DC.W height)
    addq.l  #4,a0           ; a0 -> object pixel data
    addq.l  #4,a3           ; a3 -> mask pixel data
    move.l a3,a1           ; place mask pointer into A1 (DrawBob320 expects A1=mask)

    jsr DrawBobWithMask

    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts

PrepBOBHires:	
    move.l gfx_current_screen_ptr,a1        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1			; Convert Y pos into offset
    ADD.L	d1,a1			; Add offset to destination
    AND.W	#$FFF0,d0		; Position without shift
    LSR.W	#3,d0			; Convert to byte offset
    ADDA.W	d0,a1			; Add ofset to destination

    ; Wait for blitter
    WAITBLIT

    MOVE.L	a1,BLTAPT(a5)		; Source A = playfield
    MOVE.L	a0,BLTDPT(a5)		; Destination = storage
    MOVE.W	#$FFFF,BLTAFWM(a5)	; No first word masking
    MOVE.W	#$FFFF,BLTALWM(a5)	; No last word masking
    MOVE.W	#$09F0,BLTCON0(a5)	; USEA, USED. Minterm $F0, D=A
    MOVE.W	#0,BLTCON1(a5)		; Data transfer, no fills
    MOVE.W	#0,BLTDMOD(a5)		; Skip 0 bytes of the storage

    ; BLTSIZE = ((height*planes) << 6) | (chunks)
    ; chunks = ceil(width/16); modulo = 80 - chunks*2 (640px stride = 80 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 80 - chunks*2
    move.w  d2,BLTAMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES640,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

; PrepBOBDualpf: dual-playfield sibling of PrepBOBHires - reads the
; background from only the active playfield's 3 owned planes.
PrepBOBDualpf:
    move.l gfx_current_screen_ptr,a1        ; APTR interleaved playfield
    MULU	#240,d1			; Convert Y pos into offset (240 = one 6-plane scanline)
    ADD.L	d1,a1			; Add offset to destination
    AND.W	#$FFF0,d0		; Position without shift
    LSR.W	#3,d0			; Convert to byte offset
    ADDA.W	d0,a1			; Add ofset to destination
    ; d1 free here - only held the Y offset consumed by ADD.L above, never
    ; read again in this routine - safe to reuse for the playfield byte
    ; offset (0=PF1, 40=PF2).
    moveq #0,d1
    cmp.w #2,gfx_active_playfield
    bne.s .pbd_pf_ready
    moveq #40,d1
.pbd_pf_ready:
    ADDA.W	d1,a1

    ; Wait for blitter
    WAITBLIT

    MOVE.L	a1,BLTAPT(a5)		; Source A = playfield
    MOVE.L	a0,BLTDPT(a5)		; Destination = storage
    MOVE.W	#$FFFF,BLTAFWM(a5)	; No first word masking
    MOVE.W	#$FFFF,BLTALWM(a5)	; No last word masking
    MOVE.W	#$09F0,BLTCON0(a5)	; USEA, USED. Minterm $F0, D=A
    MOVE.W	#0,BLTCON1(a5)		; Data transfer, no fills
    MOVE.W	#0,BLTDMOD(a5)		; Skip 0 bytes of the storage

    ; BLTSIZE = ((height*planes) << 6) | (chunks)
    ; chunks = ceil(width/16); modulo = 80 - chunks*2 (dual playfield per-row
    ; modulo base is 80: 3 owned planes * 80 = 240 = one full 6-plane scanline)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 80 - chunks*2
    move.w  d2,BLTAMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANESDUALPF,d6     ; d6 = height * planes (3 owned planes)
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

;-----------------------------------------------------------
; INPUT:	A0   - APTR Storage space
; 		D0.W - X pos (hor) 
; 		D1.W - Y pos (vert) 
;       D4.W - bob width (pixels)
;       D5.W - bob height (pixels)

PrepBOB:	
    move.w gfx_current_mode,d6
    tst.w d6
    beq.s .pb_lores_body
    cmp.w #1,d6
    beq PrepBOBHires
    cmp.w #3,d6
    beq PrepBOBDualpf
    rts
.pb_lores_body:
    move.l gfx_current_screen_ptr,a1        ; APTR interleaved playfield
    move.w gfx_pf_row_bytes,d2
    mulu.w d2,d1			; Convert Y pos into offset
    ADD.L	d1,a1			; Add offset to destination
    AND.W	#$FFF0,d0		; Position without shift
    LSR.W	#3,d0			; Convert to byte offset
    ADDA.W	d0,a1			; Add ofset to destination

    ; Wait for blitter
    WAITBLIT

    MOVE.L	a1,BLTAPT(a5)		; Source A = playfield
    MOVE.L	a0,BLTDPT(a5)		; Destination = storage
    MOVE.W	#$FFFF,BLTAFWM(a5)	; No first word masking
    MOVE.W	#$FFFF,BLTALWM(a5)	; No last word masking
    MOVE.W	#$09F0,BLTCON0(a5)	; USEA, USED. Minterm $F0, D=A
    MOVE.W	#0,BLTCON1(a5)		; Data transfer, no fills
    MOVE.W	#0,BLTDMOD(a5)		; Skip 0 bytes of the storage

    ; BLTSIZE = ((height*planes) << 6) | (chunks)
    ; chunks = ceil(width/16); modulo = 40 - chunks*2 (320px stride = 40 bytes)
    move.w  d4,d7                   ; d7 = width
    addi.w  #15,d7
    lsr.w   #4,d7                   ; d7 = chunks
    move.w  d7,d3
    add.w   d3,d3                   ; d3 = chunks*2 bytes
    move.w  gfx_pf_bpr,d2
    sub.w   d3,d2                   ; d2 = 40 - chunks*2
    move.w  d2,BLTAMOD(a5)

    move.w  d5,d6                   ; d6 = height
    mulu    #BITPLANES320,d6        ; d6 = height * planes
    lsl.w   #6,d6                   ; shift into bits 15-6

    or.w    d7,d6
    move.w  d6,BLTSIZE(a5)
    rts

; GetBobBackground(handle, x, y)
; Saves the screen area under the bob into the background buffer
; Uses blitter to copy screen rectangle to background buffer
; -----------------------------------------------------------------------------
; Function: GetBobBackground
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y
; Output: d0=0
; Description: Saves the screen area under the BOB into its background buffer.
; Notes: Returns early when the handle has no allocated background buffer.
; -----------------------------------------------------------------------------
    XDEF GetBobBackground
GetBobBackground:
    link a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    ; Blitter ops require a5=CUSTOM; repair if a caller/library scratched it.
    lea CUSTOM,a5

    move.l 8(a6),a1        ; a1 = handle (runtime struct pointer)

    ; Check if background was allocated (bit0 in flag word at offset 16)
    move.w 16(a1),d0
    andi.w #1,d0
    beq .gb_no_background  ; flag=0, no background - return early
    
    move.l 12(a6),d0       ; d0 = x
    move.l 16(a6),d1       ; d1 = y
    
    ; Load descriptor fields
    move.l 8(a1),a0        ; a0 = bg_ptr (destination)
    move.w 18(a1),d4       ; d4 = width
    move.w 20(a1),d5       ; d5 = height
    
    addq.l #4,a0           ; skip 4-byte header (width/height) in buffer
    jsr PrepBOB            ; prepares blitter to copy from screen to bg_ptr
    
.gb_no_background:
    moveq #0,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts

; PasteBackground(handle, x, y)
; Restores previously saved background from buffer to screen
; Uses blitter to copy background buffer back to screen
; -----------------------------------------------------------------------------
; Function: PasteBackground
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y
; Output: d0=0
; Description: Restores the previously saved background for a BOB.
; Notes: Returns early when the handle has no allocated background buffer.
; -----------------------------------------------------------------------------
    XDEF PasteBackground
PasteBackground:
    link a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    ; Blitter ops require a5=CUSTOM; repair if a caller/library scratched it.
    lea CUSTOM,a5

    move.l 8(a6),a1        ; a1 = handle (runtime struct pointer)

    ; Check if background was allocated (bit0 in flag word at offset 16)
    move.w 16(a1),d0
    andi.w #1,d0
    beq .pb_no_background  ; flag=0, no background - return early
    
    move.l 12(a6),d0       ; d0 = x
    move.l 16(a6),d1       ; d1 = y
    and.w  #$FFF0,d0       ; word-align X: bg saved without shift, restore must use shift=0
    
    ; Load descriptor fields
    move.l 8(a1),a0        ; a0 = bg_ptr (source)
    move.w 18(a1),d4       ; d4 = width
    move.w 20(a1),d5       ; d5 = height
    
    addq.l #4,a0           ; skip 4-byte header (width/height) in buffer
    jsr DrawBob            ; copy from bg_ptr to screen (shift=0: direct word restore)
        
.pb_no_background:
    moveq #0,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk a6
    rts

; =============================================================================
; Clipped BOB paste / background (mode 0 and mode 1)
; =============================================================================
;
; Clip window (shared):
;   screen width = gfx_pf_bpr * 8 (320/640, or the wide scrolling buffer)
;   screen height = 256
;   fully off when x+bob_w <= 0 or x >= width, or y+bob_h <= 0 or y >= 256
;   draw_x = max(x, 0); src_px = draw_x - x; vis ends at min(x+bob_w, width)
;   draw_y = max(y, 0); skip the rows above the top; stop at row 256
;
; PasteBobClipped: word-chunk source window with AMOD/BMOD skip. Fractional
; left crops use a descending left shift; right crops mask the outgoing
; A shifter carry so it cannot wrap into the next plane row.
;
; Get/PasteBackgroundClipped: word-aligned dense bg window covering the
; visible words (+ one shift spill word if draw_x&15 and still on-screen),
; packed at bg_ptr+4. CreateBob buffer size unchanged (bg_chunks clamped to
; ceil(bob_w/16)). Identical (x,y) → identical window for save/restore.
; -----------------------------------------------------------------------------

; BobClippedLoresPasteParams
; In:  d0.w = x (signed), d4.w = bob_w
; Out: Z set = no-op; else d0.w=draw_x, d2.w=src_px, d3.w=blit_chunks, d7.w=full_chunks
; Clobbers: d6
BobClippedLoresPasteParams:
    move.w  d0,d6                   ; d6 = x
    move.w  gfx_pf_bpr,d2
    lsl.w   #3,d2                   ; screen width
    cmp.w   d2,d6
    bge.s   .bclpp_noop
    move.w  d6,d2
    add.w   d4,d2                   ; d2 = x + bob_w
    ble.s   .bclpp_noop

    move.w  d6,d0                   ; draw_x = x
    bpl.s   .bclpp_draw_ok
    moveq   #0,d0                   ; draw_x = 0
.bclpp_draw_ok:
    move.w  d0,d2
    sub.w   d6,d2                   ; src_px = draw_x - x

    move.w  d4,d7
    addi.w  #15,d7
    lsr.w   #4,d7                   ; full_chunks

    move.w  d2,d3
    lsr.w   #4,d3                   ; src_chunk
    neg.w   d3
    add.w   d7,d3                   ; blit_chunks = full_chunks - src_chunk

    move.w  d2,-(sp)                ; keep src_px
    move.w  d0,d6
    lsr.w   #4,d6                   ; draw_x >> 4
    neg.w   d6
    move.w  gfx_pf_bpr,d2
    lsr.w   #1,d2                   ; screen words
    add.w   d2,d6                   ; max chunks to right edge
    cmp.w   d6,d3
    ble.s   .bclpp_blit_ok
    move.w  d6,d3
.bclpp_blit_ok:
    move.w  (sp)+,d2                ; src_px
    tst.w   d3
    ble.s   .bclpp_noop
    rts

.bclpp_noop:
    moveq   #0,d3
    rts

; BobClippedLoresBgParams
; In:  d0.w = x (signed), d4.w = bob_w
; Out: Z set = no-op; else d0.w=align_x, d3.w=bg_chunks
; Clobbers: d2, d6, d7
BobClippedLoresBgParams:
    move.w  d0,d6                   ; d6 = x
    move.w  gfx_pf_bpr,d2
    lsl.w   #3,d2                   ; screen width
    cmp.w   d2,d6
    bge.s   .bclbp_noop
    move.w  d6,d2
    add.w   d4,d2                   ; d2 = x + bob_w
    ble.s   .bclbp_noop

    move.w  d6,d0                   ; draw_x candidate
    bpl.s   .bclbp_draw_ok
    moveq   #0,d0
.bclbp_draw_ok:
    ; vis_end = min(x+bob_w, width). d2 still holds x+bob_w.
    move.w  gfx_pf_bpr,d7
    lsl.w   #3,d7
    cmp.w   d7,d2
    ble.s   .bclbp_ve_ok
    move.w  d7,d2
.bclbp_ve_ok:
    move.w  d0,d7                   ; d7 = draw_x
    andi.w  #$FFF0,d0               ; d0 = align_x

    ; content words covering [draw_x, vis_end)
    move.w  d2,d6
    subq.w  #1,d6
    lsr.w   #4,d6                   ; last word index
    move.w  d0,d3
    lsr.w   #4,d3                   ; first word index
    sub.w   d3,d6
    addq.w  #1,d6                   ; d6 = content bg_chunks

    ; one shift spill word if draw_x&15 and still on-screen
    move.w  d7,d2
    andi.w  #15,d2
    beq.s   .bclbp_no_spill
    move.w  d0,d2
    move.w  d6,d3
    lsl.w   #4,d3
    add.w   d3,d2                   ; align_x + chunks*16
    move.w  gfx_pf_bpr,d7
    lsl.w   #3,d7
    cmp.w   d7,d2
    bge.s   .bclbp_no_spill
    addq.w  #1,d6
.bclbp_no_spill:
    move.w  d6,d3                   ; bg_chunks

    ; clamp to screen words
    move.w  d0,d2
    lsr.w   #4,d2                   ; first
    move.w  d2,d6
    add.w   d3,d6
    move.w  gfx_pf_bpr,d7
    lsr.w   #1,d7                   ; screen words
    cmp.w   d7,d6
    ble.s   .bclbp_scr_ok
    move.w  d7,d3
    sub.w   d2,d3
.bclbp_scr_ok:
    ; clamp to CreateBob buffer words = ceil(bob_w/16)
    move.w  d4,d6
    addi.w  #15,d6
    lsr.w   #4,d6
    cmp.w   d6,d3
    ble.s   .bclbp_sz_ok
    move.w  d6,d3
.bclbp_sz_ok:
    tst.w   d3
    ble.s   .bclbp_noop
    rts

.bclbp_noop:
    moveq   #0,d3
    rts

; BobClippedY
; In:  d1.w = y (signed), d5.w = height
; Out: Z set = no-op; else d1.w = draw_y, d5.w = visible height, d6.w = skipped rows
BobClippedY:
    moveq   #0,d6
    cmp.w   #256,d1
    bge.s   .bcy_noop
    move.w  d1,d2
    add.w   d5,d2
    ble.s   .bcy_noop
    tst.w   d1
    bpl.s   .bcy_top_ok
    move.w  d1,d6
    neg.w   d6
    sub.w   d6,d5
    moveq   #0,d1
.bcy_top_ok:
    move.w  d1,d2
    add.w   d5,d2
    cmp.w   #256,d2
    ble.s   .bcy_bot_ok
    move.w  #256,d5
    sub.w   d1,d5
.bcy_bot_ok:
    tst.w   d5
    ble.s   .bcy_noop
    rts
.bcy_noop:
    moveq   #0,d5
    rts

; Advance a source pointer by skipped interleaved rows.
; In: a0 = pixels, d6.w = skipped rows, d7.w = full chunks
; Clobbers d4
BobClippedSkipRows:
    tst.w   d6
    beq.s   .bcsr_done
    move.w  d7,d4
    add.w   d4,d4
    mulu    gfx_pf_planes,d4
    mulu    d6,d4
    adda.l  d4,a0
.bcsr_done:
    rts

; DrawBobClippedLores — opaque paste of a horizontal source window
; a0 = object pixels (header skipped, advanced by src_chunk*2)
; d0.w = draw_x, d1.w = y, d3.w = blit_chunks
; d4.w = AMOD = (full_chunks-blit_chunks)*2, d5.w = height, d6.w = BLTAFWM
DrawBobClippedLores:
    move.w  #$FFFF,d7
    tst.w   d4
    beq.s   .dbcl_lwm_ok
    move.w  d0,d2
    andi.w  #15,d2
    lsl.w   d2,d7
.dbcl_lwm_ok:
    move.l  gfx_current_screen_ptr,a2
    move.w gfx_pf_row_bytes,d2
    mulu.w  d2,d1
    add.l   d1,a2
    ext.l   d0
    ror.l   #4,d0
    add.w   d0,d0
    adda.w  d0,a2
    swap    d0

    WAITBLIT

    move.l  a0,BLTAPT(a5)
    move.l  a2,BLTDPT(a5)
    move.w  d6,BLTAFWM(a5)
    move.w  d7,BLTALWM(a5)
    move.w  #0,BLTADAT(a5)
    or.w    #$09F0,d0
    move.w  d0,BLTCON0(a5)
    move.w  #0,BLTCON1(a5)
    move.w  d4,BLTAMOD(a5)

    move.w  d3,d7
    add.w   d7,d7                   ; blit_chunks*2
    move.w  gfx_pf_bpr,d2
    sub.w   d7,d2
    move.w  d2,BLTDMOD(a5)

    move.w  d5,d6
    mulu    gfx_pf_planes,d6
    lsl.w   #6,d6
    or.w    d3,d6
    move.w  d6,BLTSIZE(a5)
    rts

; DrawBobWithMaskClippedLores — masked sibling of DrawBobClippedLores
; a0 = object, a1 = mask (both header-skipped + src_chunk advanced)
; d0/d1/d3/d4/d5/d6 as DrawBobClippedLores
DrawBobWithMaskClippedLores:
    move.w  #$FFFF,d7
    tst.w   d4
    beq.s   .dbmcl_lwm_ok
    move.w  d0,d2
    andi.w  #15,d2
    lsl.w   d2,d7
.dbmcl_lwm_ok:
    move.l  gfx_current_screen_ptr,a2
    move.w gfx_pf_row_bytes,d2
    mulu.w  d2,d1
    add.l   d1,a2
    ext.l   d0
    ror.l   #4,d0
    add.w   d0,d0
    adda.w  d0,a2
    swap    d0

    WAITBLIT

    move.l  a1,BLTAPT(a5)
    move.l  a0,BLTBPT(a5)
    move.l  a2,BLTCPT(a5)
    move.l  a2,BLTDPT(a5)
    move.w  d6,BLTAFWM(a5)
    move.w  d7,BLTALWM(a5)
    move.w  #0,BLTADAT(a5)
    move.w  #0,BLTBDAT(a5)
    move.w  d0,BLTCON1(a5)
    or.w    #$0FCA,d0
    move.w  d0,BLTCON0(a5)
    move.w  d4,BLTAMOD(a5)
    move.w  d4,BLTBMOD(a5)

    move.w  d3,d7
    add.w   d7,d7
    move.w  gfx_pf_bpr,d2
    sub.w   d7,d2
    move.w  d2,BLTDMOD(a5)
    move.w  d2,BLTCMOD(a5)

    move.w  d5,d6
    mulu    gfx_pf_planes,d6
    lsl.w   #6,d6
    or.w    d3,d6
    move.w  d6,BLTSIZE(a5)
    rts

; Fractional left crop. A0/A1 = header-skipped image/mask; A4 = mode.
; D1 = y, D2 = crop shift (1..15), D3 = visible chunks,
; D5 = height, D7 = full chunks. Clobbers D0-D7/A0-A3.
; Descending DMA shifts toward the left, starting at the bottom-right.
; The last-word mask removes the off-screen high bits AND the carry into
; the next plane row. B carry is harmless where the shifted A mask is zero.
DrawBobLeftClippedLores:
    move.w  d7,d4
    add.w   d4,d4                   ; full source row bytes
    mulu    gfx_pf_planes,d5         ; interleaved plane rows
    move.w  d5,d6
    mulu    d4,d6
    subq.l  #2,d6
    adda.l  d6,a0
    adda.l  d6,a1

    move.l  gfx_current_screen_ptr,a2
    move.w  gfx_pf_row_bytes,d6
    mulu    d6,d1
    adda.l  d1,a2
    move.w  d5,d6
    subq.w  #1,d6
    mulu    gfx_pf_bpr,d6
    adda.l  d6,a2
    move.w  d3,d6
    add.w   d6,d6                   ; visible row bytes
    subq.w  #2,d6
    adda.w  d6,a2
    addq.w  #2,d6
    sub.w   d6,d4                   ; source modulo
    move.w  gfx_pf_bpr,d7
    sub.w   d6,d7                   ; destination modulo
    move.w  #$FFFF,d6
    lsr.w   d2,d6                   ; remove off-left bits / row carry
    move.w  d2,d0
    ror.w   #4,d0                   ; shift in control bits 15..12

    WAITBLIT

    move.w  #$FFFF,BLTAFWM(a5)
    move.w  d6,BLTALWM(a5)
    move.w  #0,BLTADAT(a5)
    move.w  #0,BLTBDAT(a5)
    move.l  a2,BLTDPT(a5)
    move.w  d4,BLTAMOD(a5)
    move.w  d7,BLTDMOD(a5)
    cmpa.l  #0,a4
    bne.s   .dblcl_masked
    move.l  a0,BLTAPT(a5)
    or.w    #$09F0,d0
    move.w  d0,BLTCON0(a5)
    move.w  #2,BLTCON1(a5)
    bra.s   .dblcl_start
.dblcl_masked:
    move.l  a1,BLTAPT(a5)
    move.l  a0,BLTBPT(a5)
    move.l  a2,BLTCPT(a5)
    move.w  d4,BLTBMOD(a5)
    move.w  d7,BLTCMOD(a5)
    move.w  d0,d6
    ori.w   #2,d6
    move.w  d6,BLTCON1(a5)
    or.w    #$0FCA,d0
    move.w  d0,BLTCON0(a5)
.dblcl_start:
    lsl.w   #6,d5
    or.w    d3,d5
    move.w  d5,BLTSIZE(a5)
    rts

; -----------------------------------------------------------------------------
; Function: PasteBobClipped
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y, 20(a6)=mode
; Output: d0=0
; Description: Clipped PasteBob for mode 0 and mode 1. Silent no-op when the
;              mode is unsupported or the BOB is fully off the current buffer.
; Notes: mode 0 opaque / 1 masked. Clips X and Y. Width follows gfx_pf_bpr,
;        so a scrolling screen clips to its wide display buffer.
; -----------------------------------------------------------------------------
    XDEF PasteBobClipped
PasteBobClipped:
    link    a6,#-2
    movem.l d1-d7/a0-a4,-(sp)
    lea     CUSTOM,a5

    move.w  gfx_current_mode,d6
    cmp.w   #1,d6
    bhi     .pbc_done

    move.l  8(a6),a1                ; handle
    move.l  12(a6),d0               ; x
    move.l  16(a6),d1               ; y
    move.l  20(a6),d2               ; mode
    move.l  d2,a4                   ; BobClippedY clobbers d2

    move.w  18(a1),d4               ; bob_w
    move.w  20(a1),d5               ; height

    jsr     BobClippedY
    beq     .pbc_done
    move.w  d6,-2(a6)               ; skipped source rows

    ; Paste params clobber d6/d7
    jsr     BobClippedLoresPasteParams
    beq     .pbc_done               ; Z set → no-op

    move.w  d2,d6
    andi.w  #15,d6
    bne.s   .pbc_left_shift

    ; d0=draw_x d2=src_px d3=blit_chunks d7=full_chunks d5=height d1=draw_y
    move.l  (a1),a0                 ; data_ptr
    addq.l  #4,a0                   ; skip header
    move.w  -2(a6),d6
    jsr     BobClippedSkipRows
    move.w  d2,d6
    lsr.w   #4,d6                   ; src_chunk
    add.w   d6,d6                   ; bytes
    adda.w  d6,a0                   ; advance by src_chunk words

    ; AMOD = (full_chunks - blit_chunks)*2
    move.w  d7,d4
    sub.w   d3,d4
    add.w   d4,d4

    move.w  #$FFFF,d6

    cmpa.l  #0,a4
    bne.s   .pbc_masked

    jsr     DrawBobClippedLores
    bra.s   .pbc_done

.pbc_masked:
    move.l  4(a1),a3                ; mask_ptr
    addq.l  #4,a3
    move.l  a3,a0
    move.w  -2(a6),d6
    jsr     BobClippedSkipRows
    move.l  a0,a3
    move.w  d2,d6
    lsr.w   #4,d6
    add.w   d6,d6
    adda.w  d6,a3
    move.l  (a1),a0
    addq.l  #4,a0
    move.w  -2(a6),d6
    jsr     BobClippedSkipRows
    move.w  d2,d6
    lsr.w   #4,d6
    add.w   d6,d6
    adda.w  d6,a0
    move.l  a3,a1                   ; A1 = mask for DrawBobWithMaskClippedLores
    ; SkipRows clobbers d4, and the chunk advance leaves d6 as a byte offset.
    move.w  d7,d4
    sub.w   d3,d4
    add.w   d4,d4                   ; AMOD = (full_chunks - blit_chunks)*2
    move.w  #$FFFF,d6               ; BLTAFWM
    jsr     DrawBobWithMaskClippedLores
    bra.s   .pbc_done

.pbc_left_shift:
    move.l  (a1),a0
    move.l  4(a1),a1
    addq.l  #4,a0
    addq.l  #4,a1
    move.w  d6,d2                   ; crop shift, before skip reuses d6
    move.w  d2,-(sp)
    move.w  -2(a6),d6
    jsr     BobClippedSkipRows
    exg     a0,a1
    jsr     BobClippedSkipRows
    exg     a0,a1
    move.w  (sp)+,d2
    jsr     DrawBobLeftClippedLores

.pbc_done:
    moveq   #0,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk    a6
    rts

; -----------------------------------------------------------------------------
; Function: GetBobBackgroundClipped
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y
; Output: d0=0
; Description: Clipped background save into the BOB bg buffer.
; Notes: No-op when mode is not 0 or 1, no bg flag, or fully off-screen.
;        Y-clipped saves pack the visible rows at the start of the buffer.
; -----------------------------------------------------------------------------
    XDEF GetBobBackgroundClipped
GetBobBackgroundClipped:
    link    a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    lea     CUSTOM,a5

    move.w  gfx_current_mode,d6
    cmp.w   #1,d6
    bhi     .gbc_done

    move.l  8(a6),a1
    move.w  16(a1),d0
    andi.w  #1,d0
    beq     .gbc_done

    move.l  16(a6),d1               ; y
    move.w  20(a1),d5               ; height
    jsr     BobClippedY
    beq     .gbc_done

    move.l  12(a6),d0               ; x
    move.w  18(a1),d4               ; bob_w
    jsr     BobClippedLoresBgParams
    beq     .gbc_done               ; Z → no-op

    ; d0=align_x d3=bg_chunks — width for PrepBOB = bg_chunks*16
    ; d1/d5 already hold the Y-clipped window
    move.w  d3,d4
    lsl.w   #4,d4                   ; width in pixels
    move.l  8(a1),a0                ; bg_ptr
    addq.l  #4,a0                   ; dense pack after header
    jsr     PrepBOB

.gbc_done:
    moveq   #0,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk    a6
    rts

; -----------------------------------------------------------------------------
; Function: PasteBackgroundClipped
; Input: 8(a6)=handle, 12(a6)=x, 16(a6)=y
; Output: d0=0
; Description: Clipped background restore from the BOB bg buffer.
; Notes: Must use the same (x,y) as GetBobBackgroundClipped. Mode/flag/off
;        screen no-ops match the save path.
; -----------------------------------------------------------------------------
    XDEF PasteBackgroundClipped
PasteBackgroundClipped:
    link    a6,#0
    movem.l d1-d7/a0-a4,-(sp)
    lea     CUSTOM,a5

    move.w  gfx_current_mode,d6
    cmp.w   #1,d6
    bhi     .pbgc_done

    move.l  8(a6),a1
    move.w  16(a1),d0
    andi.w  #1,d0
    beq     .pbgc_done

    move.l  16(a6),d1               ; y
    move.w  20(a1),d5               ; height
    jsr     BobClippedY
    beq     .pbgc_done

    move.l  12(a6),d0               ; x
    move.w  18(a1),d4               ; bob_w
    jsr     BobClippedLoresBgParams
    beq     .pbgc_done

    move.w  d3,d4
    lsl.w   #4,d4
    move.l  8(a1),a0
    addq.l  #4,a0
    jsr     DrawBob                 ; shift 0 at align_x; dense src → screen

.pbgc_done:
    moveq   #0,d0
    movem.l (sp)+,d1-d7/a0-a4
    unlk    a6
    rts

; GetBobPalette: Return pointer to BOB's palette
; Args: handle
; Returns: d0 = pointer to palette array, or 0 if error
; -----------------------------------------------------------------------------
; Function: GetBobPalette
; Input: 8(a6)=handle
; Output: d0=palette pointer or 0
; Description: Returns the palette pointer stored in a BOB handle.
; Notes: Returns zero for invalid or null handles.
; -----------------------------------------------------------------------------
    XDEF GetBobPalette
GetBobPalette:
    link a6,#0
    movem.l a0-a1,-(sp)
    
    move.l 8(a6),a0        ; a0 = handle
    cmpa.l #0,a0
    beq .get_bob_pal_error
    ; Return palette pointer from runtime struct at offset 12
    move.l 12(a0),d0
    
    movem.l (sp)+,a0-a1
    unlk a6
    rts

.get_bob_pal_error:
    moveq #0,d0
    movem.l (sp)+,a0-a1
    unlk a6
    rts

; SetBobPalette: Copy new palette to BOB (updates the converter's static palette)
; Args: handle, pointer to new palette array
; Returns: d0 = 0 on success, -1 on error
; Note: This updates the palette in the converter data, affecting all BOBs
;       that share the same descriptor. For per-instance palettes, you would
;       need to allocate and manage separate palette copies.
; -----------------------------------------------------------------------------
; Function: SetBobPalette
; Input: 8(a6)=handle, 12(a6)=palette_ptr
; Output: d0=0 on success, -1 on error
; Description: Copies palette values into the BOB's palette storage.
; Notes: Updates the shared descriptor-backed palette storage.
; -----------------------------------------------------------------------------
    XDEF SetBobPalette
SetBobPalette:
    link a6,#0
    movem.l d1-d3/a0-a2,-(sp)
    
    move.l 8(a6),a0        ; a0 = handle
    cmpa.l #0,a0
    beq .set_bob_pal_error
    move.l 12(a6),a1       ; a1 = new palette pointer
    cmpa.l #0,a1
    beq .set_bob_pal_error
    
    ; Get palette pointer from runtime struct
    move.l 12(a0),a2
    cmpa.l #0,a2
    beq .set_bob_pal_error
    
    ; Get color count from runtime struct offset 22
    move.w 22(a0),d2
    tst.w d2
    beq .set_bob_pal_error
    
    ; Copy palette (d2 words)
    subq.w #1,d2           ; adjust for dbra
.copy_pal_loop:
    move.w (a1)+,(a2)+
    dbra d2,.copy_pal_loop
    
    moveq #0,d0
    movem.l (sp)+,d1-d3/a0-a2
    unlk a6
    rts

.set_bob_pal_error:
    moveq #-1,d0
    movem.l (sp)+,d1-d3/a0-a2
    unlk a6
    rts

; GetBobWidth: Return BOB width in pixels
; Args: handle
; Returns: d0 = width in pixels, or 0 if error
; -----------------------------------------------------------------------------
; Function: GetBobWidth
; Input: 8(a6)=handle
; Output: d0=width or 0
; Description: Returns the BOB blit width in pixels.
; Notes: Returns zero for invalid or null handles. Blit width can include
;        chunk padding and the optional add_word scroll word.
; -----------------------------------------------------------------------------
    XDEF GetBobWidth
GetBobWidth:
    link a6,#0
    movem.l a0,-(sp)
    
    move.l 8(a6),a0        ; a0 = handle
    cmpa.l #0,a0
    beq .get_bob_width_error
    
    ; Return width from offset 18
    moveq #0,d0
    move.w 18(a0),d0
    
    movem.l (sp)+,a0
    unlk a6
    rts

.get_bob_width_error:
    moveq #0,d0
    movem.l (sp)+,a0
    unlk a6
    rts

; GetBobVisibleWidth: Return the visible BOB frame width in pixels
; Args: handle
; Returns: d0 = visible width, or 0 if error
; -----------------------------------------------------------------------------
; Function: GetBobVisibleWidth
; Input: 8(a6)=handle
; Output: d0=visible width or 0
; Description: Returns the source frame width used by Spot origins.
;              GetBobWidth stays the blit width, which can include chunk
;              padding and the optional add_word scroll word.
; Notes: Falls back to the blit width when the data header is missing.
; -----------------------------------------------------------------------------
    XDEF GetBobVisibleWidth
GetBobVisibleWidth:
    link a6,#0
    movem.l d1/a0-a1,-(sp)

    move.l 8(a6),a0
    cmpa.l #0,a0
    beq .get_bob_visible_width_error

    moveq #0,d0
    move.w 18(a0),d0               ; blit width fallback
    move.l (a0),a1                 ; data_ptr
    cmpa.l #0,a1
    beq .get_bob_visible_width_done
    moveq #0,d1
    move.w (a1),d1                 ; visible width stored in the data header
    tst.w d1
    ble .get_bob_visible_width_done
    cmp.w d0,d1
    bhi .get_bob_visible_width_done
    move.w d1,d0

.get_bob_visible_width_done:
    movem.l (sp)+,d1/a0-a1
    unlk a6
    rts

.get_bob_visible_width_error:
    moveq #0,d0
    movem.l (sp)+,d1/a0-a1
    unlk a6
    rts

; GetBobHeight: Return BOB height in pixels
; Args: handle
; Returns: d0 = height in pixels, or 0 if error
; -----------------------------------------------------------------------------
; Function: GetBobHeight
; Input: 8(a6)=handle
; Output: d0=height or 0
; Description: Returns the BOB height in pixels.
; Notes: Returns zero for invalid or null handles.
; -----------------------------------------------------------------------------
    XDEF GetBobHeight
GetBobHeight:
    link a6,#0
    movem.l a0,-(sp)
    
    move.l 8(a6),a0        ; a0 = handle
    cmpa.l #0,a0
    beq .get_bob_height_error
    
    ; Return height from offset 20
    moveq #0,d0
    move.w 20(a0),d0
    
    movem.l (sp)+,a0
    unlk a6
    rts

.get_bob_height_error:
    moveq #0,d0
    movem.l (sp)+,a0
    unlk a6
    rts
