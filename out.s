; High Amiga Assembler (HAS) by Piotr Rozentreter (Rozsoft) Version: 0.9.12
; Date: 2026-11-30 18:56

; --- HAS Build Statistics ---
; Source procedures: 3
; Source declarations: 0
; Source structures: 0
; Source loops total: 0 (while=0, do_while=0, for=0, repeat=0, loop=0)
; Assembly lines total: 83
; Assembly lines non-empty: 77
; Assembly instructions: 55
; Assembly labels: 7
; Assembly directives: 0
; Assembly comments: 15
; ----------------------------


    SECTION runtime_inline_params,code
    cnop 0,4

        jsr run_test
        stop #$2700
    

add:
    ; param a: int at 8(a6)
    ; param b: int at 12(a6)
    link a6,#0
    move.l 8(a6),d0
    move.l 12(a6),d1
    add.l d1,d0
    unlk a6
    rts

mul_add:
    ; param x: int in d0
    ; param y: int at 8(a6)
    ; local x: int at -4(a4)
    ; local t: int at -8(a4)
    link a6,#-12
    move.l d0,-4(a6)  ; save x from d0
    move.l a4,-12(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    move.l -4(a4),d0
    move.l 8(a6),d1
    muls.w d1,d0
    move.l d0,-8(a4)
    addq.l #1,d0
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts

run_test:
    ; local s: int at -4(a4)
    ; local m: int at -8(a4)
    ; local __inl0_a: int at -12(a4)
    ; local __inl0_b: int at -16(a4)
    ; local __inl1_x: int at -20(a4)
    ; local __inl1_y: int at -24(a4)
    ; local __inl1_t: int at -28(a4)
    link a6,#-32
    move.l a4,-32(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; inline add
    move.l #20,-12(a4); __inl0_a
    move.l #22,-16(a4); __inl0_b
    move.l -12(a4),d0
    move.l -16(a4),d1
    add.l d1,d0
inl_add_exit1:
    move.l d0,-4(a4)
    ; inline mul_add
    move.l #6,-20(a4); __inl1_x
    move.l #7,-24(a4); __inl1_y
    move.l -20(a4),d0
    move.l -24(a4),d1
    muls.w d1,d0
    move.l d0,-28(a4)
    addq.l #1,d0
inl_mul_add_exit2:
    move.l d0,-8(a4)
    move.l -4(a4),d0
    cmp.l #42,d0
    bne.s endif3
    move.l -8(a4),d0
    cmp.l #43,d0
    bne.s endif4
    move.l #1,$00100004
    moveq #0,d0
    move.l -32(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif4:
endif3:
    move.l #1,$00100000
    moveq #1,d0
    move.l -32(a6),a4  ; restore a4 from frame
    unlk a6
    rts