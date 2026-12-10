; High Amiga Assembler (HAS) by Piotr Rozentreter (Rozsoft) Version: 1.0
; Date: 2026-12-08 18:59

; --- HAS Build Statistics ---
; Source procedures: 26
; Source declarations: 0
; Source structures: 3
; Source loops total: 20 (while=9, do_while=0, for=11, repeat=0, loop=0)
; Assembly lines total: 2117
; Assembly lines non-empty: 2082
; Assembly instructions: 1678
; Assembly labels: 154
; Assembly directives: 0
; Assembly comments: 250
; ----------------------------


    XREF SetGraphicsMode
    XREF ClearScreen
    XREF SetPixel
    XREF SetColor
    XREF LoadPalette
    XREF ShowPicture
    XREF Text
    XREF Print
    XREF SetTextMode
    XREF StrLen
    XREF StrCmp
    XREF StrFind
    XREF StrConcatAlloc
    XREF Atoi
    XREF ItoaAlloc
    XREF HeapFree
    XREF SwapScreen
    XREF UpdateCopperList
    XREF TakeSystem
    XREF ReleaseSystem
    XREF SetFont
    XREF WaitVBlank
    XREF InitKeyboard
    XREF GetKey
    XREF CreateSprite
    XREF SetSpritePosition
    XREF ApplySpritePalette
    XREF UpdateSpritePointers
    XREF Show
    XREF ShowSprite
    XREF ShowSprites
    XREF HideSprite
    XREF HideSprites
    XREF ReadMouse
    XREF GetMouseDX
    XREF GetMouseDY
    XREF GetMouseLBtn
    XREF CreateBob
    XREF DestroyBob
    XREF PasteBob
    XREF GetBobBackground
    XREF PasteBackground
    XREF GetBobPalette
    XREF SetBobPalette
    XREF GetBobWidth
    XREF GetBobHeight
    XREF PrintToBob
    XREF SeedRnd
    XREF Rnd
    XREF RndMaxAMOS
    XREF HeapAlloc
    XREF HeapInit
    XREF InitAudio
    XREF QuitAudio
    XREF SuspendAudioForDisk
    XREF ResumeAudioForDisk
    XREF PlayMusic
    XREF PlayMusicPtr
    XREF ChangeMusic
    XREF StopMusic
    XREF PauseMusic
    XREF ResumeMusic
    XREF PlaySound
    XREF SetMusicVolume
    XREF fonts

    SECTION game_code,code
    cnop 0,4

        jsr TakeSystem  ;sets register a5 with CUSTOM chip address
        jsr main    ; call main game procedure
        jmp ReleaseSystem   ;release system and exit
    

peek_w:
    ; param a: long in a0

    move.w (a0),d0
    ext.l  d0

    rts

DrawMissiles:
    ; local i: u8 at -2(a4)
    ; local p: bullet* at -6(a4)
    link a6,#-12
    move.l a4,-12(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d0
    move.b d0,-2(a4)
for1:
    move.b -2(a4),d0
    moveq #2,d1
    cmp.b d1,d0
    bgt.w endfor2
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    beq.s endif4
    ; p = UnaryOp(op='&', operand=ArrayAccess(name='bullet', indices=[VarRef(name='i')]))
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    lea (a0,d1.l),a0
    move.l a0,d0
    move.l d0,-6(a4)
    move.l #1,-(a7)
    move.l -6(a4),a0
    move.l 4(a0),d0
    move.l d0,-(a7)
    move.l -6(a4),a0
    move.l (a0),d0
    move.l d0,-(a7)
    move.l bob_bullet_id,-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
endif4:
forcont3:
    moveq #1,d1
    move.b -2(a4),d0
    add.b d1,d0
    move.b d0,-2(a4)
    bra.w for1
endfor2:
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts

DrawExplosions:
    ; local i: u8 at -2(a4)
    ; local frame_id: int at -6(a4)
    ; local f: int at -10(a4)
    link a6,#-16
    move.l a4,-16(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d0
    move.b d0,-2(a4)
for5:
    move.b -2(a4),d0
    moveq #2,d1
    cmp.b d1,d0
    bgt.w endfor6
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    beq.w endif8
    ; f = MemberAccess(base=ArrayAccess(name='explosions', indices=[VarRef(name='i')]), field='frame_idx')
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    addq.l #1,d1
    clr.l d0
    move.b (a0,d1.l),d0
    move.l d0,-10(a4)
    ; frame_id = ArrayAccess(name='explosion_frame_id', indices=[VarRef(name='f')])
    lea explosion_frame_id,a0
    move.l -10(a4),d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    move.l d0,-6(a4)
    move.l #1,-(a7)
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    addq.l #8,d1
    move.l (a0,d1.l),d0
    move.l d0,-(a7)
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l (a0,d1.l),d0
    move.l d0,-(a7)
    move.l -6(a4),-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
    add.l #1,-10(a4)
    move.l -10(a4),d0
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    addq.l #1,d1
    move.b d0,(a0,d1.l)
    move.l -10(a4),d0
    moveq #6,d1
    cmp.l d1,d0
    blt.s endif9
    moveq #0,d0
    lea explosions,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    mulu.w #12,d1
    move.b d0,(a0,d1.l)
endif9:
endif8:
forcont7:
    moveq #1,d1
    move.b -2(a4),d0
    add.b d1,d0
    move.b d0,-2(a4)
    bra.w for5
endfor6:
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts

SetExplosionAnimation:
    ; param x: int at 8(a6)
    ; param y: int at 12(a6)
    ; local i: u8 at -2(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 3 iteration(s)
    moveq #2,d7
for10:
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    bne.s endif13
    moveq #1,d0
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    move.b d0,(a0,d1.l)
    moveq #0,d0
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    addq.l #1,d1
    move.b d0,(a0,d1.l)
    move.l 8(a6),d0
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l d0,(a0,d1.l)
    move.l 12(a6),d0
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    addq.l #8,d1
    move.l d0,(a0,d1.l)
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif13:
forcont12:
    addq.b #1,d6
    dbra d7,for10
endfor11:
    move.b d6,-2(a4)  ; write back induction i
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

FindEnemyLauncherCollision:
    ; param ex: int at 8(a6)
    ; param ey: int at 12(a6)
    ; local i: int at -4(a4)
    ; local lx: int at -8(a4)
    ; local ly: int at -12(a4)
    ; local lw: int at -16(a4)
    ; local lh: int at -20(a4)
    link a6,#-24
    move.l a4,-24(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; i = Number(value=0)
    move.l #0,-4(a4)
while14:
    move.l -4(a4),d0
    moveq #6,d1
    cmp.l d1,d0
    bge.w endwhile15
    ; lx = ArrayAccess(name='launcher_x', indices=[VarRef(name='i')])
    lea launcher_x,a0
    move.l -4(a4),d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    move.l d0,-8(a4)
    ; ly = Tree('sub', [VarRef(name='SCREEN_HEIGHT'), Number(value=32)])
    move.l #224,d0
    move.l d0,-12(a4)
    ; lw = Call(name='GetBobWidth', args=[VarRef(name='bob_launcher_id')])
    move.l bob_launcher_id,-(a7)
    jsr GetBobWidth
    addq.l #4,a7
    move.l d0,-16(a4)
    ; lh = Call(name='GetBobHeight', args=[VarRef(name='bob_launcher_id')])
    move.l bob_launcher_id,-(a7)
    jsr GetBobHeight
    addq.l #4,a7
    move.l d0,-20(a4)
    move.l 8(a6),d0
    move.l -8(a4),d1
    cmp.l d1,d0
    sgt d0  ; set byte if greater
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_17
    move.l 8(a6),d0
    move.l d0,d6  ; preserve left operand
    move.l -8(a4),d1
    move.l -16(a4),d2
    add.l d2,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_17
    moveq #1,d0
    bra.s .and_done_17
.and_false_17:
    moveq #0,d0
.and_done_17:
    tst.l d0
    beq.s .and_false_16
    move.l 12(a6),d0
    move.l -12(a4),d1
    cmp.l d1,d0
    sgt d0  ; set byte if greater
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_16
    moveq #1,d0
    bra.s .and_done_16
.and_false_16:
    moveq #0,d0
.and_done_16:
    tst.l d0
    beq.s endif16
    move.l 12(a6),d0
    move.l d0,d6  ; preserve left operand
    move.l -12(a4),d1
    move.l -20(a4),d2
    add.l d2,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    beq.s endif16
    move.l -4(a4),d0
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif16:
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.w while14
endwhile15:
    moveq #-1,d0
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts

FindEnemyCollisionWithBullet:
    ; param bx: int at 8(a6)
    ; param by: int at 12(a6)
    ; local i: int at -4(a4)
    ; local ex: int at -8(a4)
    ; local ey: int at -12(a4)
    ; local ew: int at -16(a4)
    ; local eh: int at -20(a4)
    link a6,#-24
    move.l a4,-24(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; i = Number(value=0)
    move.l #0,-4(a4)
while19:
    move.l -4(a4),d0
    moveq #10,d1
    cmp.l d1,d0
    bge.w endwhile20
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    moveq #0,d1
    cmp.l d1,d0
    beq.w endif21
    ; ex = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='x')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    move.l (a0,d1.l),d0
    move.l d0,-8(a4)
    ; ey = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='y')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l (a0,d1.l),d0
    move.l d0,-12(a4)
    ; ew = Call(name='GetBobWidth', args=[VarRef(name='bob_enemy1_id')])
    move.l bob_enemy1_id,-(a7)
    jsr GetBobWidth
    addq.l #4,a7
    move.l d0,-16(a4)
    ; eh = Call(name='GetBobHeight', args=[VarRef(name='bob_enemy1_id')])
    move.l bob_enemy1_id,-(a7)
    jsr GetBobHeight
    addq.l #4,a7
    move.l d0,-20(a4)
    move.l 8(a6),d0
    move.l -8(a4),d1
    cmp.l d1,d0
    sgt d0  ; set byte if greater
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_23
    move.l 8(a6),d0
    move.l d0,d6  ; preserve left operand
    move.l -8(a4),d1
    move.l -16(a4),d2
    add.l d2,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_23
    moveq #1,d0
    bra.s .and_done_23
.and_false_23:
    moveq #0,d0
.and_done_23:
    tst.l d0
    beq.s .and_false_22
    move.l 12(a6),d0
    move.l -12(a4),d1
    cmp.l d1,d0
    sgt d0  ; set byte if greater
    andi.l #$FF,d0
    neg.b d0
    beq.s .and_false_22
    moveq #1,d0
    bra.s .and_done_22
.and_false_22:
    moveq #0,d0
.and_done_22:
    tst.l d0
    beq.s endif22
    move.l 12(a6),d0
    move.l d0,d6  ; preserve left operand
    move.l -12(a4),d1
    move.l -20(a4),d2
    add.l d2,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    beq.s endif22
    move.l -12(a4),-(a7)
    move.l -8(a4),-(a7)
    ; param x: int on stack
    ; param y: int on stack
    jsr SetExplosionAnimation
    addq.l #8,a7
    move.l #2,-(a7)
    ; param sfx_id: int on stack
    jsr PlaySound
    addq.l #4,a7
    move.l -4(a4),d0
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif22:
endif21:
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.w while19
endwhile20:
    moveq #-1,d0
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts

UpdateMissiles:
    ; local i: u8 at -2(a4)
    ; local p: bullet* at -6(a4)
    ; local new_x: int at -10(a4)
    ; local new_y: int at -14(a4)
    ; local current_idx: int at -18(a4)
    link a6,#-24
    move.l a4,-24(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d0
    move.b d0,-2(a4)
for25:
    move.b -2(a4),d0
    moveq #2,d1
    cmp.b d1,d0
    bgt.w endfor26
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    beq.w endif28
    ; p = UnaryOp(op='&', operand=ArrayAccess(name='bullet', indices=[VarRef(name='i')]))
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    lea (a0,d1.l),a0
    move.l a0,d0
    move.l d0,-6(a4)
    ; current_idx = MemberAccess(base=UnaryOp(op='*', operand=VarRef(name='p')), field='idx')
    move.l -6(a4),a0
    move.l 28(a0),d0
    move.l d0,-18(a4)
    ; new_x = BinOp(op='>>', left=BinOp(op='+', left=MemberAccess(base=UnaryOp(op='*', operand=VarRef(name='p')), field='base_x'), right=Tree('mul', [MemberAccess(base=UnaryOp(op='*', operand=VarRef(name='p')), field='step_x'), VarRef(name='current_idx')])), right=Number(value=8))
    move.l -6(a4),a0
    move.l 12(a0),d0
    move.l d0,d6  ; preserve left operand
    move.l -6(a4),a0
    move.l 20(a0),d1
    move.l -18(a4),d2
    muls.w d2,d1
    move.l d6,d0  ; restore left operand
    add.l d1,d0
    asr.l #8,d0
    move.l d0,-10(a4)
    ; new_y = BinOp(op='>>', left=BinOp(op='+', left=MemberAccess(base=UnaryOp(op='*', operand=VarRef(name='p')), field='base_y'), right=Tree('mul', [MemberAccess(base=UnaryOp(op='*', operand=VarRef(name='p')), field='step_y'), VarRef(name='current_idx')])), right=Number(value=8))
    move.l -6(a4),a0
    move.l 16(a0),d0
    move.l d0,d6  ; preserve left operand
    move.l -6(a4),a0
    move.l 24(a0),d1
    move.l -18(a4),d2
    muls.w d2,d1
    move.l d6,d0  ; restore left operand
    add.l d1,d0
    asr.l #8,d0
    move.l d0,-14(a4)
    move.l -10(a4),d0
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    move.l d0,(a0,d1.l)
    move.l -14(a4),d0
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    addq.l #4,d1
    move.l d0,(a0,d1.l)
    ; current_idx = BinOp(op='+', left=VarRef(name='current_idx'), right=VarRef(name='BULLET_SPEED'))
    move.l -18(a4),d0
    addq.l #3,d0
    move.l d0,-18(a4)
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    add.l #28,d1
    move.l d0,(a0,d1.l)
    move.l -10(a4),d0
    moveq #0,d1
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    bne.s .or_true_30
    move.l -10(a4),d0
    move.l d0,d6  ; preserve left operand
    move.l #304,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    sgt d0  ; set byte if greater
    andi.l #$FF,d0
    neg.b d0
    bne.s .or_true_30
    moveq #0,d0
    bra.s .or_done_30
.or_true_30:
    moveq #1,d0
.or_done_30:
    tst.l d0
    bne.s .or_skip_29
    move.l -14(a4),d0
    moveq #0,d1
    cmp.l d1,d0
    slt d0  ; set byte if less
    andi.l #$FF,d0
    neg.b d0
    beq.s endif29
.or_skip_29:
    moveq #0,d0
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    bra.s forcont27
endif29:
    ; current_idx = Call(name='FindEnemyCollisionWithBullet', args=[VarRef(name='new_x'), VarRef(name='new_y')])
    move.l -14(a4),-(a7)
    move.l -10(a4),-(a7)
    jsr FindEnemyCollisionWithBullet
    addq.l #8,a7
    move.l d0,-18(a4)
    moveq #-1,d1
    cmp.l d1,d0
    beq.s endif32
    moveq #0,d0
    lea bullet,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #5,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    moveq #0,d0
    lea Enemy,a0
    move.l -18(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    ; score += Number(value=10)
    add.l #10,score
endif32:
endif28:
forcont27:
    moveq #1,d1
    move.b -2(a4),d0
    add.b d1,d0
    move.b d0,-2(a4)
    bra.w for25
endfor26:
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts

LaunchMissile:
    ; param x0: int at 8(a6)
    ; param y0: int at 12(a6)
    ; param xt: int at 16(a6)
    ; param yt: int at 20(a6)
    ; local i: u8 at -2(a4)
    ; local dx: int at -6(a4)
    ; local dy: int at -10(a4)
    ; local steps: int at -14(a4)
    ; local abs_dx: int at -18(a4)
    ; local abs_dy: int at -22(a4)
    ; local x1: int at -26(a4)
    ; local y1: int at -30(a4)
    link a6,#-36
    move.l a4,-36(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    move.l 16(a6),d0
    subq.l #4,d0
    move.l d0,-26(a4)
    move.l 20(a6),d0
    subq.l #4,d0
    move.l d0,-30(a4)
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 3 iteration(s)
    moveq #2,d7
for33:
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    bne.w endif36
    ; dx = Tree('sub', [VarRef(name='x1'), VarRef(name='x0')])
    move.l -26(a4),d0
    move.l 8(a6),d1
    sub.l d1,d0
    move.l d0,-6(a4)
    ; dy = Tree('sub', [VarRef(name='y1'), VarRef(name='y0')])
    move.l -30(a4),d0
    move.l 12(a6),d1
    sub.l d1,d0
    move.l d0,-10(a4)
    ; abs_dx = VarRef(name='dx')
    move.l -6(a4),d0
    move.l d0,-18(a4)
    ; abs_dy = VarRef(name='dy')
    move.l -10(a4),d0
    move.l d0,-22(a4)
    move.l -18(a4),d0
    bge.s endif37
    ; abs_dx = UnaryOp(op='-', operand=VarRef(name='abs_dx'))
    move.l -18(a4),d0
    neg.l d0
    move.l d0,-18(a4)
endif37:
    move.l -22(a4),d0
    bge.s endif38
    ; abs_dy = UnaryOp(op='-', operand=VarRef(name='abs_dy'))
    move.l -22(a4),d0
    neg.l d0
    move.l d0,-22(a4)
endif38:
    move.l -18(a4),d0
    move.l -22(a4),d1
    cmp.l d1,d0
    ble.s endif39
    ; steps = VarRef(name='abs_dx')
    move.l -18(a4),d0
    move.l d0,-14(a4)
endif39:
    move.l -22(a4),d0
    move.l -18(a4),d1
    cmp.l d1,d0
    blt.s endif40
    ; steps = VarRef(name='abs_dy')
    move.l -22(a4),d0
    move.l d0,-14(a4)
endif40:
    move.l -14(a4),d0
    bgt.s endif41
    moveq #0,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    move.l -36(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif41:
    move.l 8(a6),d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    move.l d0,(a0,d1.l)
    move.l 12(a6),d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    addq.l #4,d1
    move.l d0,(a0,d1.l)
    move.l 8(a6),d0
    lsl.l #8,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    add.l #12,d1
    move.l d0,(a0,d1.l)
    move.l 12(a6),d0
    lsl.l #8,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    add.l #16,d1
    move.l d0,(a0,d1.l)
    move.l -6(a4),d0
    lsl.l #8,d0
    move.l -14(a4),d2
    divs.w d2,d0
    ext.l d0  ; isolate quotient and clear remainder word
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    add.l #20,d1
    move.l d0,(a0,d1.l)
    move.l -10(a4),d0
    lsl.l #8,d0
    move.l -14(a4),d2
    divs.w d2,d0
    ext.l d0  ; isolate quotient and clear remainder word
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    add.l #24,d1
    move.l d0,(a0,d1.l)
    moveq #0,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    add.l #28,d1
    move.l d0,(a0,d1.l)
    moveq #1,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    move.l -36(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif36:
forcont35:
    addq.b #1,d6
    dbra d7,for33
endfor34:
    move.b d6,-2(a4)  ; write back induction i
    move.l -36(a6),a4  ; restore a4 from frame
    unlk a6
    rts

FindClosestLauncher:
    ; param x: int at 8(a6)
    ; local i: u8 at -2(a4)
    ; local closest_index: int at -6(a4)
    ; local closest_dist: int at -10(a4)
    ; local dist: int at -14(a4)
    link a6,#-20
    move.l a4,-20(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #-1,d0
    move.l d0,-6(a4)
    move.l #2147483647,-10(a4)
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 6 iteration(s)
    moveq #5,d7
for42:
    ; dist = ArrayAccess(name='launcher_x', indices=[VarRef(name='i')])
    lea launcher_x,a0
    move.l d6,d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    move.l d0,-14(a4)
    bge.s endif45
    bra.s forcont44
endif45:
    ; dist = Tree('sub', [VarRef(name='dist'), VarRef(name='x')])
    move.l -14(a4),d0
    move.l 8(a6),d1
    sub.l d1,d0
    move.l d0,-14(a4)
    bge.s endif46
    ; dist = UnaryOp(op='-', operand=VarRef(name='dist'))
    move.l -14(a4),d0
    neg.l d0
    move.l d0,-14(a4)
endif46:
    move.l -14(a4),d0
    move.l -10(a4),d1
    cmp.l d1,d0
    bge.s endif47
    ; closest_dist = VarRef(name='dist')
    move.l -14(a4),d0
    move.l d0,-10(a4)
    ; closest_index = VarRef(name='i')
    move.l d6,d0
    move.l d0,-6(a4)
endif47:
forcont44:
    addq.b #1,d6
    dbra d7,for42
endfor43:
    move.b d6,-2(a4)  ; write back induction i
    move.l -6(a4),d0
    move.l -20(a6),a4  ; restore a4 from frame
    unlk a6
    rts

MovePointer:
    ; local launcher_index: int at -4(a4)
    ; local launcher_pos_x: int at -8(a4)
    ; local w: int at -12(a4)
    link a6,#-16
    move.l a4,-16(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; pos_x += Call(name='GetMouseDX', args=[])
    jsr GetMouseDX
    move.l d0,d1
    move.l pos_x,d0
    add.l d1,d0
    move.l d0,pos_x
    ; pos_y += Call(name='GetMouseDY', args=[])
    jsr GetMouseDY
    move.l d0,d1
    move.l pos_y,d0
    add.l d1,d0
    move.l d0,pos_y
    move.l pos_x,d0
    bge.s endif48
    ; pos_x = Number(value=0)
    move.l #0,pos_x
endif48:
    move.l pos_y,d0
    bge.s endif49
    ; pos_y = Number(value=0)
    move.l #0,pos_y
endif49:
    move.l pos_x,d0
    cmp.l #312,d0
    ble.s endif50
    ; pos_x = Number(value=312)
    move.l #312,pos_x
endif50:
    move.l pos_y,d0
    move.l #240,d1
    cmp.l d1,d0
    ble.s endif51
    ; pos_y = Tree('sub', [Number(value=256), Number(value=16)])
    move.l #240,d0
    move.l d0,pos_y
endif51:
    jsr GetMouseLBtn
    tst.l d0
    beq.w else53
    move.b button_clicked,d0
    andi.l #$FF,d0
    moveq #0,d1
    cmp.l d1,d0
    bne.w endif54
    move.l bob_bullet_id,-(a7)
    jsr GetBobWidth
    addq.l #4,a7
    move.l d0,-12(a4)
    ; button_clicked = VarRef(name='TRUE')
    move.b #1,button_clicked
    move.l pos_y,d0
    move.l #224,d1
    cmp.l d1,d0
    bge.w endif55
    ; launcher_index = Call(name='FindClosestLauncher', args=[VarRef(name='pos_x')])
    move.l pos_x,-(a7)
    jsr FindClosestLauncher
    addq.l #4,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif56
    moveq #0,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif56:
    ; launcher_pos_x = ArrayAccess(name='launcher_x', indices=[VarRef(name='launcher_index')])
    lea launcher_x,a0
    move.l -4(a4),d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    move.l d0,-8(a4)
    move.l #0,-(a7)
    ; param sfx_id: int on stack
    jsr PlaySound
    addq.l #4,a7
    move.l pos_y,d0
    addq.l #8,d0
    move.l d0,-(a7)
    move.l pos_x,d0
    addq.l #8,d0
    move.l d0,-(a7)
    move.l #224,-(a7)
    move.l -8(a4),d0
    move.l d0,d6  ; preserve left operand
    move.l -12(a4),d1
    moveq #2,d2
    divs.w d2,d1
    ext.l d1  ; isolate quotient and clear remainder word
    move.l d6,d0  ; restore left operand
    add.l d1,d0
    move.l d0,-(a7)
    ; param x0: int on stack
    ; param y0: int on stack
    ; param xt: int on stack
    ; param yt: int on stack
    jsr LaunchMissile
    lea 16(a7),a7
endif55:
endif54:
    bra.s endif52
else53:
    ; button_clicked = VarRef(name='FALSE')
    moveq #0,d0
    move.b d0,button_clicked
endif52:
    move.l pos_y,-(a7)
    move.l pos_x,-(a7)
    move.l #0,-(a7)
    ; param id: int on stack
    ; param x: int on stack
    ; param y: int on stack
    jsr SetSpritePosition
    lea 12(a7),a7
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts

DrawLaunchers:
    ; local i: u8 at -2(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d0
    move.b d0,-2(a4)
for57:
    move.b -2(a4),d0
    moveq #5,d1
    cmp.b d1,d0
    bgt.s endfor58
    lea launcher_x,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    tst.l d0
    bge.s endif60
    bra.s forcont59
endif60:
    move.l #1,-(a7)
    move.l #224,-(a7)
    lea launcher_x,a0
    move.b -2(a4),d1
    andi.l #$FF,d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    move.l d0,-(a7)
    move.l bob_launcher_id,-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
forcont59:
    moveq #1,d1
    move.b -2(a4),d0
    add.b d1,d0
    move.b d0,-2(a4)
    bra.w for57
endfor58:
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

SetEnemy:
    ; param i: int at 8(a6)
    ; param x: int at 12(a6)
    ; param y: int at 16(a6)
    ; param active: u8 at 20(a6)
    link a6,#0
    move.l 12(a6),d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    move.l d0,(a0,d1.l)
    move.l 16(a6),d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l d0,(a0,d1.l)
    move.l 20(a6),d0
    andi.l #$FF,d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    move.l #2,-(a7)
    jsr RndMaxAMOS
    addq.l #4,a7
    addq.l #1,d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    add.l #10,d1
    move.b d0,(a0,d1.l)
    jsr Rnd
    andi.l #1,d0
    cmp.l #1,d0
    bne.s else62
    moveq #1,d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    add.l #9,d1
    move.b d0,(a0,d1.l)
    bra.s endif61
else62:
    moveq #0,d0
    lea Enemy,a0
    move.l 8(a6),d1
    mulu.w #12,d1
    add.l #9,d1
    move.b d0,(a0,d1.l)
endif61:
    unlk a6
    rts

RandomizeEnemies:
    ; param count: int at 8(a6)
    ; local i: int at -4(a4)
    ; local rx: int at -8(a4)
    link a6,#-12
    move.l a4,-12(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    move.l #0,-4(a4)
while63:
    move.l -4(a4),d0
    move.l 8(a6),d1
    cmp.l d1,d0
    bge.s endwhile64
    move.l #288,d0
    move.l d0,-(a7)
    jsr RndMaxAMOS
    addq.l #4,a7
    move.l d0,-8(a4)
    move.l #1,-(a7)
    move.l #0,-(a7)
    move.l -8(a4),-(a7)
    move.l -4(a4),-(a7)
    ; param i: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param active: u8 on stack
    jsr SetEnemy
    lea 16(a7),a7
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.s while63
endwhile64:
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts

FindInactiveEnemy:
    ; local i: int at -4(a4)
    ; local active: u8 at -6(a4)
    link a6,#-12
    move.l a4,-12(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; i = Number(value=0)
    move.l #0,-4(a4)
while65:
    move.l -4(a4),d0
    moveq #10,d1
    cmp.l d1,d0
    bge.s endwhile66
    ; active = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='active')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    move.b d0,-6(a4)
    andi.l #$FF,d0
    moveq #0,d1
    cmp.l d1,d0
    bne.s endif67
    move.l -4(a4),d0
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif67:
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.s while65
endwhile66:
    moveq #-1,d0
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts

CreateEnemy:
    ; local x: int at -4(a4)
    ; local i: int at -8(a4)
    ; local w: int at -12(a4)
    link a6,#-16
    move.l a4,-16(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    move.l bob_enemy1_id,-(a7)
    jsr GetBobWidth
    addq.l #4,a7
    move.l d0,-12(a4)
    ; i = Call(name='FindInactiveEnemy', args=[])
    jsr FindInactiveEnemy
    move.l d0,-8(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif68
    moveq #0,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif68:
    ; x = Call(name='RndMaxAMOS', args=[Tree('sub', [VarRef(name='SCREEN_WIDTH'), VarRef(name='w')])])
    move.l #320,d0
    move.l -12(a4),d1
    sub.l d1,d0
    move.l d0,-(a7)
    jsr RndMaxAMOS
    addq.l #4,a7
    move.l d0,-4(a4)
    move.l #1,-(a7)
    move.l #0,-(a7)
    move.l -4(a4),-(a7)
    move.l -8(a4),-(a7)
    ; param i: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param active: u8 on stack
    jsr SetEnemy
    lea 16(a7),a7
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts

MoveEnemies:
    ; local i: int at -4(a4)
    ; local x: int at -8(a4)
    ; local y: int at -12(a4)
    ; local launcher_index: int at -16(a4)
    ; local active: u8 at -18(a4)
    link a6,#-24
    move.l a4,-24(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; i = Number(value=0)
    move.l #0,-4(a4)
while69:
    move.l -4(a4),d0
    moveq #10,d1
    cmp.l d1,d0
    bge.w endwhile70
    ; active = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='active')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    clr.l d0
    move.b (a0,d1.l),d0
    move.b d0,-18(a4)
    andi.l #$FF,d0
    moveq #1,d1
    cmp.l d1,d0
    bne.w endif71
    ; y = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='y')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l (a0,d1.l),d0
    move.l d0,-12(a4)
    ; y = BinOp(op='+', left=VarRef(name='y'), right=MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='speed'))
    move.l -12(a4),d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    add.l #10,d1
    move.b (a0,d1.l),d1
    and.l #$FF,d1
    add.l d1,d0
    move.l d0,-12(a4)
    move.l #240,d1
    cmp.l d1,d0
    blt.s endif72
    moveq #0,d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.w while69
endif72:
    ; x = MemberAccess(base=ArrayAccess(name='Enemy', indices=[VarRef(name='i')]), field='x')
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    move.l (a0,d1.l),d0
    move.l d0,-8(a4)
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    add.l #9,d1
    clr.l d0
    move.b (a0,d1.l),d0
    tst.l d0
    bne.s else74
    ; x = Tree('sub', [VarRef(name='x'), Number(value=1)])
    move.l -8(a4),d0
    subq.l #1,d0
    move.l d0,-8(a4)
    bgt.s endif75
    ; x = Number(value=0)
    move.l #0,-8(a4)
    moveq #1,d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    add.l #9,d1
    move.b d0,(a0,d1.l)
endif75:
    bra.s endif73
else74:
    ; x = BinOp(op='+', left=VarRef(name='x'), right=Number(value=1))
    move.l -8(a4),d0
    addq.l #1,d0
    move.l d0,-8(a4)
    move.l #288,d1
    cmp.l d1,d0
    blt.s endif76
    ; x = Tree('sub', [VarRef(name='SCREEN_WIDTH'), Number(value=32)])
    move.l #288,-8(a4)
    moveq #0,d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    add.l #9,d1
    move.b d0,(a0,d1.l)
endif76:
endif73:
    ; launcher_index = Call(name='FindEnemyLauncherCollision', args=[VarRef(name='x'), VarRef(name='y')])
    move.l -12(a4),-(a7)
    move.l -8(a4),-(a7)
    jsr FindEnemyLauncherCollision
    addq.l #8,a7
    move.l d0,-16(a4)
    moveq #-1,d1
    cmp.l d1,d0
    beq.s endif77
    moveq #0,d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
    ; launcher_x[...] = UnaryOp(op='-', operand=Number(value=100))
    moveq #-100,d0
    lea launcher_x,a0
    move.l -16(a4),d1
    lsl.l #2,d1
    move.l d0,(a0,d1.l)
    move.l -12(a4),-(a7)
    move.l -8(a4),-(a7)
    ; param x: int on stack
    ; param y: int on stack
    jsr SetExplosionAnimation
    addq.l #8,a7
    move.l #1,-(a7)
    ; param sfx_id: int on stack
    jsr PlaySound
    addq.l #4,a7
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.w while69
endif77:
    move.l -8(a4),d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    move.l d0,(a0,d1.l)
    move.l -12(a4),d0
    lea Enemy,a0
    move.l -4(a4),d1
    mulu.w #12,d1
    addq.l #4,d1
    move.l d0,(a0,d1.l)
    move.l #1,-(a7)
    move.l -12(a4),-(a7)
    move.l -8(a4),-(a7)
    move.l bob_enemy1_id,-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
endif71:
    ; i += Number(value=1)
    addq.l #1,-4(a4)
    bra.w while69
endwhile70:
    move.l -24(a6),a4  ; restore a4 from frame
    unlk a6
    rts

IsGameOver:
    ; local i: u8 at -2(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 6 iteration(s)
    moveq #5,d7
for78:
    lea launcher_x,a0
    move.l d6,d1
    lsl.l #2,d1
    move.l (a0,d1.l),d0
    tst.l d0
    blt.s endif81
    moveq #0,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif81:
forcont80:
    addq.b #1,d6
    dbra d7,for78
endfor79:
    move.b d6,-2(a4)  ; write back induction i
    moveq #1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

DrawScore:
    ; local numstr: int at -4(a4)
    ; local label: int at -8(a4)
    link a6,#-12
    move.l a4,-12(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    move.l score,d0
    move.l score_cache,d1
    cmp.l d1,d0
    beq.w endif82
    move.l score_bob,d0
    beq.s endif83
    move.l score_bob,-(a7)
    ; param handle: int on stack
    jsr DestroyBob
    addq.l #4,a7
    ; score_bob = Number(value=0)
    move.l #0,score_bob
endif83:
    ; numstr = Call(name='ItoaAlloc', args=[VarRef(name='score')])
    move.l score,-(a7)
    jsr ItoaAlloc
    addq.l #4,a7
    move.l d0,-4(a4)
    ; label = Call(name='StrConcatAlloc', args=[UnaryOp(op='&', operand=VarRef(name='score_txt')), VarRef(name='numstr')])
    move.l -4(a4),-(a7)
    lea score_txt,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr StrConcatAlloc
    addq.l #8,a7
    move.l d0,-8(a4)
    move.l -4(a4),-(a7)
    ; param ptr: int on stack
    jsr HeapFree
    addq.l #4,a7
    ; score_bob = Call(name='PrintToBob', args=[VarRef(name='label'), Number(value=2), VarRef(name='TB_MASK_ADDWORD')])
    move.l #3,-(a7)
    move.l #2,-(a7)
    move.l -8(a4),-(a7)
    jsr PrintToBob
    lea 12(a7),a7
    move.l d0,score_bob
    move.l -8(a4),-(a7)
    ; param ptr: int on stack
    jsr HeapFree
    addq.l #4,a7
    ; score_cache = VarRef(name='score')
    move.l score,d0
    move.l d0,score_cache
endif82:
    move.l score_bob,d0
    move.l d0,d6  ; preserve left operand
    moveq #-1,d1
    move.l d6,d0  ; restore left operand
    cmp.l d1,d0
    sne d0  ; set byte if not equal
    andi.l #$FF,d0
    neg.b d0
    beq.s endif84
    move.l score_bob,d0
    moveq #0,d1
    cmp.l d1,d0
    sne d0  ; set byte if not equal
    andi.l #$FF,d0
    neg.b d0
    beq.s endif84
    move.l #1,-(a7)
    move.l #40,-(a7)
    move.l #40,-(a7)
    move.l score_bob,-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
endif84:
    move.l -12(a6),a4  ; restore a4 from frame
    unlk a6
    rts

GameOverScreen:
    link a6,#0
    jsr SwapScreen
    jsr Show
    jsr ClearScreen
    move.l #2,-(a7)
    lea gameover_txt,a0
    move.l a0,d0
    move.l d0,-(a7)
    move.l #12,-(a7)
    move.l #4,-(a7)
    ; param x: int on stack
    ; param y: int on stack
    ; param msg: ptr on stack
    ; param color: int on stack
    jsr Text
    lea 16(a7),a7
    jsr HideSprites
while85:
    jsr GetMouseLBtn
    tst.l d0
    bne.s endwhile86
    jsr ReadMouse
    bra.s while85
endwhile86:
    ; score = Number(value=0)
    move.l #0,score
    jsr ShowSprites
    jsr InitLaunchers
    jsr InitBullets
    move.l #10,-(a7)
    ; param count: int on stack
    jsr RandomizeEnemies
    addq.l #4,a7
    unlk a6
    rts

GameLoop:
    ; local run: bool at -2(a4)
    ; local key: u8 at -4(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #1,d0
    move.b d0,-2(a4)
    move.l #0,-(a7)
    ; param track_id: int on stack
    jsr PlayMusic
    addq.l #4,a7
    move.l #12,-(a7)
    ; param vol: int on stack
    jsr SetMusicVolume
    addq.l #4,a7
while87:
    move.b -2(a4),d0
    andi.l #$FF,d0
    moveq #1,d1
    cmp.l d1,d0
    bne.w endwhile88
    jsr SwapScreen
    jsr ClearScreen
    jsr DrawScore
    move.l #0,-(a7)
    move.l #179,d0
    move.l d0,-(a7)
    move.l #0,-(a7)
    move.l bobx_mountains_id,-(a7)
    ; param handle: int on stack
    ; param x: int on stack
    ; param y: int on stack
    ; param mode: int on stack
    jsr PasteBob
    lea 16(a7),a7
    jsr DrawLaunchers
    jsr ReadMouse
    jsr MovePointer
    jsr MoveEnemies
    jsr CreateEnemy
    jsr UpdateMissiles
    jsr DrawMissiles
    jsr DrawExplosions
    ; key = Call(name='GetKey', args=[])
    jsr GetKey
    move.b d0,-4(a4)
    andi.l #$FF,d0
    cmp.l #69,d0
    bne.s endif89
    ; run = VarRef(name='FALSE')
    moveq #0,d0
    move.b d0,-2(a4)
endif89:
    jsr IsGameOver
    moveq #0,d1
    cmp.l d1,d0
    beq.s endif90
    jsr GameOverScreen
endif90:
    jsr WaitVBlank
    jsr Show
    bra.w while87
endwhile88:
    jsr QuitAudio
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

InitBullets:
    ; local i: u8 at -2(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 3 iteration(s)
    moveq #2,d7
for91:
    moveq #0,d0
    lea bullet,a0
    move.l d6,d1
    lsl.l #5,d1
    addq.l #8,d1
    move.b d0,(a0,d1.l)
forcont93:
    addq.b #1,d6
    dbra d7,for91
endfor92:
    move.b d6,-2(a4)  ; write back induction i
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 3 iteration(s)
    moveq #2,d7
for94:
    moveq #0,d0
    lea explosions,a0
    move.l d6,d1
    mulu.w #12,d1
    move.b d0,(a0,d1.l)
forcont96:
    addq.b #1,d6
    dbra d7,for94
endfor95:
    move.b d6,-2(a4)  ; write back induction i
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

InitLaunchers:
    ; local i: u8 at -2(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    moveq #0,d6
    ; for i = ... -> dbra + induction d6, 6 iteration(s)
    moveq #5,d7
for97:
    ; launcher_x[...] = BinOp(op='+', left=Tree('mul', [Tree('div', [VarRef(name='SCREEN_WIDTH'), VarRef(name='MAX_LAUNCHERS')]), VarRef(name='i')]), right=Number(value=10))
    moveq #53,d0
    move.l d6,d2
    muls.w d2,d0
    add.l #10,d0
    lea launcher_x,a0
    move.l d6,d1
    lsl.l #2,d1
    move.l d0,(a0,d1.l)
forcont99:
    addq.b #1,d6
    dbra d7,for97
endfor98:
    move.b d6,-2(a4)  ; write back induction i
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

LoadAnims:
    ; local i: int at -4(a4)
    link a6,#-8
    move.l a4,-8(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl1')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl1,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif100
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif100:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #0,d1
    move.l d0,(a0,d1.l)
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl2')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl2,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif101
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif101:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #4,d1
    move.l d0,(a0,d1.l)
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl3')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl3,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif102
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif102:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #8,d1
    move.l d0,(a0,d1.l)
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl4')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl4,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif103
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif103:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #12,d1
    move.l d0,(a0,d1.l)
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl5')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl5,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif104
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif104:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #16,d1
    move.l d0,(a0,d1.l)
    ; i = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_expl6')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_expl6,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,-4(a4)
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif105
    moveq #-1,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif105:
    ; explosion_frame_id[...] = VarRef(name='i')
    move.l -4(a4),d0
    lea explosion_frame_id,a0
    moveq #20,d1
    move.l d0,(a0,d1.l)
    moveq #0,d0
    move.l -8(a6),a4  ; restore a4 from frame
    unlk a6
    rts

Init:
    ; local pal: int at -4(a4)
    ; local color_count: int at -8(a4)
    ; local i: int at -12(a4)
    link a6,#-16
    move.l a4,-16(a6)  ; save a4 in frame
    move.l a6,a4  ; save frame pointer in a4
    jsr HeapInit
    jsr InitAudio
    ; sprite_handle = Call(name='CreateSprite', args=[VarRef(name='SPRITE_POINTER_ID'), UnaryOp(op='&', operand=VarRef(name='sprite_pointer'))])
    lea sprite_pointer,a0
    move.l a0,d0
    move.l d0,-(a7)
    move.l #0,-(a7)
    jsr CreateSprite
    addq.l #8,a7
    move.l d0,sprite_handle
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif106
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif106:
    ; bob_launcher_id = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_launcher')), Number(value=1)])
    move.l #1,-(a7)
    lea bob_launcher,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,bob_launcher_id
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif107
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif107:
    ; bob_enemy1_id = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_enemy1')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_enemy1,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,bob_enemy1_id
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif108
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif108:
    ; bob_bullet_id = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bob_bullet')), Number(value=0)])
    move.l #0,-(a7)
    lea bob_bullet,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,bob_bullet_id
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif109
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif109:
    ; bobx_mountains_id = Call(name='CreateBob', args=[UnaryOp(op='&', operand=VarRef(name='bobx_mountains')), Number(value=0)])
    move.l #0,-(a7)
    lea bobx_mountains,a0
    move.l a0,d0
    move.l d0,-(a7)
    jsr CreateBob
    addq.l #8,a7
    move.l d0,bobx_mountains_id
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif110
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif110:
    jsr LoadAnims
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif111
    moveq #-1,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts
endif111:
    ; pal = Call(name='GetBobPalette', args=[VarRef(name='bob_launcher_id')])
    move.l bob_launcher_id,-(a7)
    jsr GetBobPalette
    addq.l #4,a7
    move.l d0,-4(a4)
    ; color_count = Number(value=32)
    move.l #32,-8(a4)
    ; i = Number(value=0)
    move.l #0,-12(a4)
while112:
    move.l -12(a4),d0
    move.l -8(a4),d1
    cmp.l d1,d0
    bge.s endwhile113
    move.l a0,-(a7)
    move.l -4(a4),a0
    move.l a0,d6  ; preserve left operand
    move.l -12(a4),d1
    lsl.l #1,d1
    move.l d6,a0  ; restore left operand
    add.l d1,a0
    jsr peek_w
    move.l (a7)+,a0
    move.l d0,-(a7)
    move.l -12(a4),-(a7)
    ; param id: int on stack
    ; param col: int on stack
    jsr SetColor
    addq.l #8,a7
    ; i += Number(value=1)
    addq.l #1,-12(a4)
    bra.s while112
endwhile113:
    move.l #0,-(a7)
    ; param id: int on stack
    jsr ApplySpritePalette
    addq.l #4,a7
    move.l #0,-(a7)
    ; param id: int on stack
    jsr ShowSprite
    addq.l #4,a7
    lea fonts,a0
    move.l a0,d0
    move.l d0,-(a7)
    ; param ptr: int on stack
    jsr SetFont
    addq.l #4,a7
    jsr InitKeyboard
    jsr InitLaunchers
    jsr InitBullets
    move.l #10,-(a7)
    ; param count: int on stack
    jsr RandomizeEnemies
    addq.l #4,a7
    ; score_bob = Number(value=0)
    move.l #0,score_bob
    ; score_cache = UnaryOp(op='-', operand=Number(value=1))
    moveq #-1,d0
    move.l d0,score_cache
    move.l #303,-(a7)
    move.l #0,-(a7)
    ; param id: int on stack
    ; param col: int on stack
    jsr SetColor
    addq.l #8,a7
    moveq #0,d0
    move.l -16(a6),a4  ; restore a4 from frame
    unlk a6
    rts

ShowFrontPage:
    link a6,#0
    move.l #2,-(a7)
    ; param mode: int on stack
    jsr SetGraphicsMode
    addq.l #4,a7
    jsr ClearScreen
    move.l #16,-(a7)
    lea title_pic_palette,a0
    move.l a0,d0
    move.l d0,-(a7)
    ; param palette_ptr: ptr on stack
    ; param num_colors: int on stack
    jsr LoadPalette
    addq.l #8,a7
    lea title_pic,a0
    move.l a0,d0
    move.l d0,-(a7)
    ; param picture_addr: ptr on stack
    jsr ShowPicture
    addq.l #4,a7
    jsr UpdateCopperList
while114:
    jsr GetMouseLBtn
    tst.l d0
    bne.s endwhile115
    jsr ReadMouse
    bra.s while114
endwhile115:
    unlk a6
    rts

main:
    link a6,#0
    jsr ShowFrontPage
    move.l #0,-(a7)
    jsr SetGraphicsMode
    addq.l #4,a7
    moveq #-1,d1
    cmp.l d1,d0
    bne.s endif116
    moveq #0,d0
    unlk a6
    rts
endif116:
    jsr Init
    tst.l d0
    bne.s endif117
    jsr GameLoop
endif117:
    unlk a6
    rts

    SECTION game_data,data
    cnop 0,4
pos_x:
    dc.l 0
pos_y:
    dc.l 0
button_clicked:
    dc.b 0
score_txt:
    dc.b "Score: ",0
gameover_txt:
    dc.b "Game Over! Click to restart.",0
score:
    dc.l 0

    SECTION game_bss,bss
    cnop 0,4
sprite_handle: ds.l 1  ; 1 elements
bob_launcher_id: ds.l 1  ; 1 elements
bob_enemy1_id: ds.l 1  ; 1 elements
bob_bullet_id: ds.l 1  ; 1 elements
bobx_mountains_id: ds.l 1  ; 1 elements
score_bob: ds.l 1  ; 1 elements
score_cache: ds.l 1  ; 1 elements
launcher_x: ds.l 6  ; array [6]
explosion_frame_id: ds.l 6  ; array [6]
explosions: ds.b 36  ; struct size=12, count=3
explosions__size equ 12
explosions__stride equ 12
explosions_active equ explosions+0
explosions_frame_idx equ explosions+1
explosions_x equ explosions+4
explosions_y equ explosions+8
bullet: ds.b 96  ; struct size=32, count=3
bullet__size equ 32
bullet__stride equ 32
bullet_x equ bullet+0
bullet_y equ bullet+4
bullet_active equ bullet+8
bullet_base_x equ bullet+12
bullet_base_y equ bullet+16
bullet_step_x equ bullet+20
bullet_step_y equ bullet+24
bullet_idx equ bullet+28
Enemy: ds.b 120  ; struct size=12, count=10
Enemy__size equ 12
Enemy__stride equ 12
Enemy_x equ Enemy+0
Enemy_y equ Enemy+4
Enemy_active equ Enemy+8
Enemy_dir equ Enemy+9
Enemy_speed equ Enemy+10

; ---- #import bob|palette|sprite|atlas|tileset|tilemap|font|music|sound|image assets (auto-generated) ----
	INCLUDE	"../../../build/gen/mus_title_music.s"
	INCLUDE	"../../../build/gen/sfx_laser.s"
	INCLUDE	"../../../build/gen/sfx_explosion.s"
	INCLUDE	"../../../build/gen/sfx_hit.s"
	INCLUDE	"../../../build/gen/bob_launcher.s"
	INCLUDE	"../../../build/gen/bob_enemy1.s"
	INCLUDE	"../../../build/gen/bob_bullet.s"
	INCLUDE	"../../../build/gen/bob_expl1.s"
	INCLUDE	"../../../build/gen/bob_expl2.s"
	INCLUDE	"../../../build/gen/bob_expl3.s"
	INCLUDE	"../../../build/gen/bob_expl4.s"
	INCLUDE	"../../../build/gen/bob_expl5.s"
	INCLUDE	"../../../build/gen/bob_expl6.s"
	INCLUDE	"../../../build/gen/bobx_mountains.s"
	INCLUDE	"../../../build/gen/sprite_pointer.s"
	INCLUDE	"../../../build/gen/title_pic.s"
	INCLUDE	"../../../build/gen/audio_tables.s"