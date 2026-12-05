; =============================================================================
; trackio.s - DOS-free raw floppy track loader for HAS runtime (Motorola 68000)
;
; Purpose:
; - Read custom payloads from DF0: while takeover is active, without dos.library.
; - Decode MFM track data and expose sector/file reads.
;
; Container format (logical sector 0, 512 bytes):
;   +0  long  magic 'HAST' ($48415354)
;   +4  word  version (=1)
;   +6  word  entry_count (0..31)
;   +8  array of 16-byte directory entries (up to 31 entries)
;
; Directory entry (16 bytes, big-endian):
;   +0  long  file_id
;   +4  long  start_lba
;   +8  long  size_bytes
;   +12 word  flags (bit0: XOR decode enabled)
;   +14 byte  xor_key (used when flags bit0 set)
;   +15 byte  reserved
;
; Public API:
;   TrackIoInit() -> int                 ; 0 on success, -1 on failure
;   TrackIoDone() -> int                 ; 0 (idempotent)
;   TrackIoGetLastError() -> int         ; last error code
;   TrackIoGetFileSize(file_id) -> int   ; size bytes or negative on error
;   TrackIoReadSector(lba, dst) -> int   ; 512 on success, negative on error
;   TrackIoReadFile(file_id, dst, max) -> int ; bytes read or negative on error
;
; Error codes:
;   -1  not initialized / init failed
;   -2  invalid LBA
;   -3  sector not found in decoded track
;   -4  disk DMA timeout
;   -5  bad container magic/version
;   -6  file_id not found
;   -7  destination buffer too small
;
; Notes:
; - Designed for DD ADF-compatible geometry: 160 logical tracks, 11 sectors/track.
; - Uses direct hardware access (CIA/CUSTOM). Requires takeover mode.
; =============================================================================

    include "hardware.i"

    SECTION trackio_data,DATA
    CNOP 0,4

TRACKIO_MAGIC            EQU $48415354
TRACKIO_VERSION          EQU 1
TRACKIO_SECTORS_PER_TRK  EQU 11
TRACKIO_TRACKS_TOTAL     EQU 160
TRACKIO_BYTES_PER_SECTOR EQU 512
; Decoded track is 11×512 payload bytes, indexed by AmigaDOS sector number.
TRACKIO_DECODED_SIZE     EQU (TRACKIO_SECTORS_PER_TRK*TRACKIO_BYTES_PER_SECTOR)
; Raw MFM words to DMA (Sting/testkit-style ~full track + margin).
TRACKIO_MFM_WORDS        EQU $1900

CIA_PRB_OFF              EQU $100
CIA_DDRB_OFF             EQU $300

DSKPTH_OFF               EQU $020
DSKLEN_OFF               EQU $024
DSKSYNC_OFF              EQU $07e
ADKCON_OFF               EQU $09E
INTREQ_OFF               EQU $09C
INTREQR_OFF              EQU $01E
DMACON_OFF               EQU $096

; CIA PRB bits used by floppy control.
; bit7 motor, bit2 side, bit1 direction, bit0 step

trackio_initialized:     dc.w 0
trackio_last_error:      dc.w 0
trackio_cached_track:    dc.w -1
trackio_sec_mask:        dc.w 0          ; bit N set => sector N decoded this track
trackio_want_track:      dc.w 0          ; logical track expected in AmigaDOS header
trackio_org_cyl:         dc.b 0
trackio_cur_cyl:         dc.b 0
                         even

TRACKIO_SEC_MASK_ALL     EQU $07FF       ; sectors 0..10
TRACKIO_LOAD_RETRIES     EQU 3

    SECTION trackio_code,CODE
    CNOP 0,4

    XDEF TrackIoInit
    XDEF TrackIoDone
    XDEF TrackIoGetLastError
    XDEF TrackIoGetFileSize
    XDEF TrackIoReadSector
    XDEF TrackIoReadFile

; -----------------------------------------------------------------------------
; TrackIoInit
; -----------------------------------------------------------------------------
TrackIoInit:
    link a6,#0
    movem.l d1-d7/a0-a5,-(sp)

    lea CUSTOM,a5

    tst.w trackio_initialized
    bne .ok

    bsr.w TrackIo_StartDf0
    tst.l d0
    bmi .fail

    move.w #1,trackio_initialized
    move.w #-1,trackio_cached_track

.ok:
    clr.w trackio_last_error
    moveq #0,d0
    bra .done

.fail:
    ; StartDf0 may already have latched motor ON before home-seek/RDY failed.
    ; initialized stays 0, so Done would be a no-op without this StopDisk.
    bsr.w TrackIo_StopDisk
    move.w #-1,trackio_last_error
    moveq #-1,d0

.done:
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

; -----------------------------------------------------------------------------
; TrackIoDone
; -----------------------------------------------------------------------------
TrackIoDone:
    link a6,#0
    movem.l d1-d7/a0-a5,-(sp)

    lea CUSTOM,a5

    ; Always StopDisk: Init-fail and DOS leftover spin leave motor ON with
    ; trackio_initialized==0; the latch is idempotent.
    bsr.w TrackIo_StopDisk
    clr.w trackio_initialized
    move.w #-1,trackio_cached_track

    clr.w trackio_last_error
    moveq #0,d0

    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

; -----------------------------------------------------------------------------
; TrackIoGetLastError
; -----------------------------------------------------------------------------
TrackIoGetLastError:
    link a6,#0
    move.w trackio_last_error,d0
    ext.l d0
    unlk a6
    rts

; -----------------------------------------------------------------------------
; TrackIoReadSector(lba, dst)
; returns 512 on success, negative on error
; -----------------------------------------------------------------------------
TrackIoReadSector:
    link a6,#0
    movem.l d1-d7/a0-a5,-(sp)

    lea CUSTOM,a5            ; FOO(a5) in raw read path
    move.l 8(a6),d0          ; lba
    move.l 12(a6),a1         ; dst
    bsr.w TrackIo_ReadSectorToBuf
    tst.l d0
    bmi .done

    moveq #127,d1
.copy_longs:
    move.l (a0)+,(a1)+
    dbf d1,.copy_longs

    move.l #TRACKIO_BYTES_PER_SECTOR,d0
    clr.w trackio_last_error
    bra .done

.done:
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

; -----------------------------------------------------------------------------
; TrackIoGetFileSize(file_id)
; returns size in bytes or negative error
; -----------------------------------------------------------------------------
TrackIoGetFileSize:
    link a6,#0
    movem.l d1-d7/a0-a5,-(sp)

    lea CUSTOM,a5            ; FOO(a5) in raw read path
    move.l 8(a6),d7          ; file_id

    ; Ensure initialized.
    tst.w trackio_initialized
    bne .init_ok
    move.w #-1,trackio_last_error
    moveq #-1,d0
    bra .done

.init_ok:
    ; Read directory sector (LBA 0).
    moveq #0,d0
    bsr.w TrackIo_ReadSectorToBuf
    tst.l d0
    bmi .done

    ; Validate magic + version.
    move.l (a0),d0
    cmp.l #TRACKIO_MAGIC,d0
    bne .bad_container

    move.w 4(a0),d0
    cmp.w #TRACKIO_VERSION,d0
    bne .bad_container

    move.w 6(a0),d5          ; entry_count
    and.l #$0000ffff,d5
    cmp.w #31,d5
    bls .count_ok
    moveq #31,d5

.count_ok:
    lea 8(a0),a2             ; first entry
    moveq #0,d4              ; index

.find_entry:
    cmp.l d4,d5
    beq .not_found

    move.l (a2),d0           ; entry.file_id
    cmp.l d7,d0
    beq .entry_found

    adda.w #16,a2
    addq.l #1,d4
    bra .find_entry

.entry_found:
    move.l 8(a2),d0          ; entry.size_bytes
    clr.w trackio_last_error
    bra .done

.bad_container:
    move.w #-5,trackio_last_error
    moveq #-5,d0
    bra .done

.not_found:
    move.w #-6,trackio_last_error
    moveq #-6,d0

.done:
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

; -----------------------------------------------------------------------------
; TrackIoReadFile(file_id, dst, max_bytes)
; returns bytes read or negative error
; -----------------------------------------------------------------------------
TrackIoReadFile:
    link a6,#-4
    movem.l d1-d7/a0-a5,-(sp)

    lea CUSTOM,a5            ; FOO(a5) in raw read path
    move.l 8(a6),d7          ; file_id
    move.l 12(a6),a4         ; dst
    move.l 16(a6),d6         ; max_bytes

    ; Ensure initialized.
    tst.w trackio_initialized
    bne .init_ok
    move.w #-1,trackio_last_error
    moveq #-1,d0
    bra .done

.init_ok:
    ; Read directory sector (LBA 0).
    moveq #0,d0
    bsr.w TrackIo_ReadSectorToBuf
    tst.l d0
    bmi .done

    ; Validate magic + version.
    move.l (a0),d0
    cmp.l #TRACKIO_MAGIC,d0
    bne .bad_container

    move.w 4(a0),d0
    cmp.w #TRACKIO_VERSION,d0
    bne .bad_container

    move.w 6(a0),d5          ; entry_count
    and.l #$0000ffff,d5
    cmp.w #31,d5
    bls .count_ok
    moveq #31,d5

.count_ok:
    lea 8(a0),a2             ; first entry
    moveq #0,d4              ; index

.find_entry:
    cmp.l d4,d5
    beq .not_found

    move.l (a2),d0           ; entry.file_id
    cmp.l d7,d0
    beq .entry_found

    adda.w #16,a2
    addq.l #1,d4
    bra .find_entry

.entry_found:
    move.l 4(a2),d3          ; start_lba
    move.l 8(a2),d2          ; size_bytes
    move.l d2,-4(a6)         ; preserve original size across helper calls
    move.w 12(a2),d1         ; flags
    moveq #0,d0
    move.b 14(a2),d0         ; xor_key
    move.l d0,a3             ; key in low 8 bits of a3.l (convenient holder)

    ; Validate destination capacity.
    cmp.l d2,d6
    bhs .size_ok
    move.w #-7,trackio_last_error
    moveq #-7,d0
    bra .done

.size_ok:
    move.l d2,d7             ; bytes_remaining

.read_loop:
    tst.l d7
    beq .read_done

    move.l d3,d0             ; lba
    bsr.w TrackIo_ReadSectorToBuf
    tst.l d0
    bmi .done

    ; bytes_this = min(512, remaining)
    move.l d7,d4
    cmp.l #TRACKIO_BYTES_PER_SECTOR,d4
    bls .have_chunk
    move.l #TRACKIO_BYTES_PER_SECTOR,d4

.have_chunk:
    move.l d4,d5
    subq.l #1,d5

    btst #0,d1
    bne .copy_xor

.copy_plain:
    move.b (a0)+,(a4)+
    dbf d5,.copy_plain
    bra .chunk_done

.copy_xor:
    moveq #0,d6
    move.l a3,d6
.copy_xor_loop:
    move.b (a0)+,d0
    eor.b d6,d0
    move.b d0,(a4)+
    dbf d5,.copy_xor_loop

.chunk_done:
    addq.l #1,d3             ; next lba
    sub.l d4,d7              ; remaining -= bytes_this
    bra .read_loop

.read_done:
    move.l -4(a6),d0         ; bytes read (original size)
    clr.w trackio_last_error
    bra .done

.bad_container:
    move.w #-5,trackio_last_error
    moveq #-5,d0
    bra .done

.not_found:
    move.w #-6,trackio_last_error
    moveq #-6,d0

.done:
    movem.l (sp)+,d1-d7/a0-a5
    unlk a6
    rts

; -----------------------------------------------------------------------------
; Internal: TrackIo_ReadSectorToBuf
; Input: d0=lba, a5=CUSTOM
; Output: a0=ptr to 512-byte sector payload, d0=0 success or negative error
; Preserves: d1-d7/a1-a4 (ReadFile keeps LBA in d3, flags in d1, remain in d7).
; -----------------------------------------------------------------------------
TrackIo_ReadSectorToBuf:
    ; MUST preserve caller regs: old code wrote sector index into d3 and returned,
    ; so ReadFile's addq.l #1,d3 advanced the sector# instead of the LBA. That
    ; left frontpage header (M.K./title) intact while shredding samples, and made
    ; gamemusic fail music_buf_is_mod (-8) after a "successful" ReadFile.
    movem.l d1-d7/a1-a4,-(sp)

    ; initialized?
    tst.w trackio_initialized
    bne .is_init
    move.w #-1,trackio_last_error
    moveq #-1,d0
    bra .out

.is_init:
    ; LBA range check (ADF DD: 1760 sectors)
    cmp.l #1760,d0
    blo .lba_ok
    move.w #-2,trackio_last_error
    moveq #-2,d0
    bra .out

.lba_ok:
    ; d0 = lba
    move.l d0,d1
    divu #TRACKIO_SECTORS_PER_TRK,d1
    move.w d1,d2             ; track in low word
    swap d1
    move.w d1,d3             ; sector index in low word

    ; load track when cache miss
    move.w trackio_cached_track,d4
    cmp.w d2,d4
    beq .track_ready

    move.w d2,d0
    ext.l d0
    bsr.w TrackIo_LoadTrack
    tst.l d0
    bmi .out

.track_ready:
    ; Payload packed by AmigaDOS sector number (0..10); mask from last decode.
    cmp.w #TRACKIO_SECTORS_PER_TRK,d3
    bhs .bad_sec
    move.w trackio_sec_mask,d0
    btst d3,d0
    beq .bad_sec
    lea trackio_decoded,a0
    move.w d3,d0
    mulu #TRACKIO_BYTES_PER_SECTOR,d0
    adda.l d0,a0
    moveq #0,d0
    bra .out

.bad_sec:
    move.w #-3,trackio_last_error
    moveq #-3,d0

.out:
    movem.l (sp)+,d1-d7/a1-a4
    rts

; -----------------------------------------------------------------------------
; Internal: TrackIo_LoadTrack
; Input: d0=logical track (0..159)
; Output: d0=0 success, negative error
; -----------------------------------------------------------------------------
TrackIo_LoadTrack:
    move.l d0,d6
    move.w d6,trackio_want_track

    cmp.l #TRACKIO_TRACKS_TOTAL,d0
    blo .trk_ok
    move.w #-2,trackio_last_error
    moveq #-2,d0
    rts

.trk_ok:
    move.l d0,d1
    andi.l #1,d1             ; side = track & 1
    lsr.l #1,d0              ; cylinder = track / 2

    bsr.w TrackIo_SetSide

    ; Move heads to cylinder
    move.w d0,d2
    bsr.w TrackIo_MoveHeads
    ; HRM: ≥15ms head settle after last step before reliable read.
    moveq #5-1,d0
.head_settle:
    move.l d0,-(sp)
    bsr.w TrackIo_Delay3ms
    move.l (sp)+,d0
    dbf d0,.head_settle

    moveq #TRACKIO_LOAD_RETRIES-1,d5
.retry:
    ; Raw read current track to encoded buffer.
    bsr.w TrackIo_ReadRawTrack
    tst.l d0
    bmi .fail

    clr.w trackio_sec_mask
    bsr.w TrackIo_DecTrack

    ; Require a full 11-sector AmigaDOS track (checksum-verified).
    cmp.w #TRACKIO_SEC_MASK_ALL,trackio_sec_mask
    beq .decoded_ok

    dbf d5,.retry
    bra .nodecode

.decoded_ok:
    ; Update cache with the original logical track.
    move.w d6,trackio_cached_track

    clr.w trackio_last_error
    moveq #0,d0
    rts

.nodecode:
    move.w #-3,trackio_last_error
    moveq #-3,d0
    rts

.fail:
    rts

; -----------------------------------------------------------------------------
; Internal: start/stop drive
; -----------------------------------------------------------------------------
TrackIo_StartDf0:
    ; Floppy lines on CIAB PRB must be outputs (Kick usually left DDRB=$FF;
    ; set explicitly so STEP/DIR/SIDE/SEL/MTR work after takeover).
    move.b #$FF,CIAB+CIA_DDRB_OFF

    ; /MTR and /SELx are active-low. Latch motor ON while deselected, then select DF0.
    ; $7F = bit7 clear (motor on), bits3-6 set (all drives deselected). NOT $F7
    ; (that leaves motor OFF and SEL0 already asserted — WinUAE can still pass
    ; TK0/RDY, then DMA completes with undecodable MFM → TrackIo -3).
    move.b #$7F,CIAB+CIA_PRB_OFF
    bsr.w TrackIo_Delay3ms
    bclr.b #3,CIAB+CIA_PRB_OFF       ; select DF0 (latches motor)
    bsr.w TrackIo_Delay3ms

    ; DIR=1 → step toward outer edge (track 0). HRM: settle DIR ≥18ms first.
    bset.b #1,CIAB+CIA_PRB_OFF
    moveq #6-1,d0
.home_dir_settle:
    move.l d0,-(sp)
    bsr.w TrackIo_Delay3ms
    move.l (sp)+,d0
    dbf d0,.home_dir_settle
    moveq #85,d1                     ; >80 cyl margin
.home_seek:
    btst.b #4,CIAAPRA                ; TK0* low on cylinder 0
    beq .on_zero
    bsr.w TrackIo_DiskStep
    dbf d1,.home_seek
    move.w #-4,trackio_last_error
    moveq #-4,d0
    rts

.on_zero:
    clr.b trackio_cur_cyl
    clr.b trackio_org_cyl

    ; RDY* low when motor up; bound the wait (empty DF0).
    move.l #500000,d0
.wait_ready:
    btst.b #5,CIAAPRA
    beq .ready_ok
    subq.l #1,d0
    bne .wait_ready
    move.w #-4,trackio_last_error
    moveq #-4,d0
    rts

.ready_ok:
    ; Extra settle after RDY so the first track DMA sees stable MFM.
    moveq #20-1,d0
.spin_settle:
    move.l d0,-(sp)
    bsr.w TrackIo_Delay3ms
    move.l (sp)+,d0
    dbf d0,.spin_settle
    moveq #0,d0
    rts

TrackIo_StopDisk:
    ; Motor state is latched on a /SEL falling edge (HRM Table 8-5). Just writing
    ; $FF while SEL0 was already selected does not latch motor OFF. Pulse SEL0
    ; with /MTR high, then deselect — same pattern as amigadev/trackloader.
    move.b #$FF,CIAB+CIA_PRB_OFF     ; /MTR high, all /SELx high
    bclr.b #3,CIAB+CIA_PRB_OFF       ; select DF0 → latch motor OFF
    bsr.w TrackIo_Delay3ms
    bset.b #3,CIAB+CIA_PRB_OFF       ; deselect DF0
    move.b #$FF,CIAB+CIA_PRB_OFF     ; all drives deselected

    clr.b trackio_org_cyl
    clr.b trackio_cur_cyl
    move.w #-1,trackio_cached_track
    clr.w trackio_sec_mask
    rts

; -----------------------------------------------------------------------------
; Internal: set side from d1 bit0 (0 lower, 1 upper)
; -----------------------------------------------------------------------------
TrackIo_SetSide:
    tst.b d1
    beq .side0
    ; Side 1: clear side bit (SIDE*=0 → upper head).
    bclr.b #2,CIAB+CIA_PRB_OFF
    bra .side_settle
.side0:
    ; Side 0: set side bit (SIDE*=1 → lower head).
    bset.b #2,CIAB+CIA_PRB_OFF
.side_settle:
    ; HRM: SIDE stable ≥100µs before read; 3ms is cheap during loads.
    bsr.w TrackIo_Delay3ms
    rts

; -----------------------------------------------------------------------------
; Internal: Move heads to cylinder d2.w (0..79)
; -----------------------------------------------------------------------------
TrackIo_MoveHeads:
    moveq #0,d0
    move.b trackio_cur_cyl,d0
    move.w d2,d1
    sub.w d1,d0              ; delta = cur - target
    beq .done

    bpl .move_down

    ; target > cur => step toward center (DIR*=0)
    neg.w d0
    bclr.b #1,CIAB+CIA_PRB_OFF
    bra .pulse

.move_down:
    ; target < cur => step toward track 0 (DIR*=1)
    bset.b #1,CIAB+CIA_PRB_OFF

.pulse:
    ; HRM: ≥18ms after DSKDIREC change before STEP. Always settle DIR here
    ; (music loads are not seek-rate critical; avoids reverse-without-delay).
    move.w d0,-(sp)
    moveq #6-1,d0
.dir_settle:
    move.l d0,-(sp)
    bsr.w TrackIo_Delay3ms
    move.l (sp)+,d0
    dbf d0,.dir_settle
    move.w (sp)+,d0

    subq.w #1,d0
.step_loop:
    bsr.w TrackIo_DiskStep
    dbf d0,.step_loop

    move.b d2,trackio_cur_cyl
.done:
    rts

TrackIo_DiskStep:
    ; /STEP pulse: inactive(1) → active(0) → inactive(1), then ≥3ms settle.
    bclr.b #0,CIAB+CIA_PRB_OFF
    nop
    nop
    nop
    bset.b #0,CIAB+CIA_PRB_OFF
    bsr.w TrackIo_Delay3ms
    rts

; ~3ms settle via beam position (CPU-speed independent).
; CIAB TOD equality hangs under takeover; CPU dbra#2500 is ~3ms only on 7MHz
; and collapses to microseconds on fast/JIT WinUAE → seeks "finish" before the
; head settles → -3 / corrupt MOD. PAL line ≈64µs; 48 lines ≈3.07ms.
; Preserves d0 (DiskStep is in MoveHeads dbf loops).
TrackIo_Delay3ms:
    movem.l d0-d2/a0,-(sp)
    lea CUSTOM,a0
    moveq #48-1,d2                   ; wait 48 scanline edges
.line:
    move.l VPOSR(a0),d0              ; long read — byte VHPOSR unreliable on OCS
    and.l #$1ff00,d0
.change:
    move.l VPOSR(a0),d1
    and.l #$1ff00,d1
    cmp.l d0,d1
    beq.s .change
    move.l d1,d0
    dbf d2,.line
    movem.l (sp)+,d0-d2/a0
    rts

; -----------------------------------------------------------------------------
; Internal: raw track read into trackio_encoded
; -----------------------------------------------------------------------------
TrackIo_ReadRawTrack:
    ; Toggle DISK only — do not clear BPL/COPPER (that blinks the whole screen
    ; once per track during MOD loads). Real load corruption was ReadFile LBA
    ; clobber in d3, not display DMA contention.
    move.w #$8010,DMACON_OFF(a5)     ; SET|DISK (MASTER already on from TakeSystem)
    move.w #$7F00,ADKCON_OFF(a5)     ; clear disk ADKCON bits
    move.w #$4000,DSKLEN_OFF(a5)     ; DMA off before re-arm (Sting/HRM)
    move.w #$0002,INTREQ_OFF(a5)     ; clear DSKBLK
    move.w #$4489,DSKSYNC_OFF(a5)
    move.w #$9500,ADKCON_OFF(a5)     ; SETCLR|MFMPREC|WORDSYNC|FAST
    move.l #trackio_encoded,DSKPTH_OFF(a5)
    move.w #TRACKIO_MFM_WORDS+$8000,DSKLEN_OFF(a5)
    move.w #TRACKIO_MFM_WORDS+$8000,DSKLEN_OFF(a5)

    move.l #400000,d0                ; timeout guard
.wait_int:
    move.w INTREQR_OFF(a5),d1
    btst #1,d1
    bne .complete
    subq.l #1,d0
    bne .wait_int

    move.w #$4000,DSKLEN_OFF(a5)
    move.w #$0010,DMACON_OFF(a5)     ; clear DISK only
    move.w #-4,trackio_last_error
    moveq #-4,d0
    rts

.complete:
    move.w #$0002,INTREQ_OFF(a5)
    move.w #$4000,DSKLEN_OFF(a5)
    move.w #$0010,DMACON_OFF(a5)     ; clear DISK only
    moveq #0,d0
    rts

; -----------------------------------------------------------------------------
; Decode full track (Sting / AmigaDOS MFM layout).
; Scans trackio_encoded for $4489 syncs; accepts a sector only when:
;   format=$FF, header track==trackio_want_track, sector<11, header+data
;   checksums match (XOR of raw MFM longs & $55555555).
; Payload lands in trackio_decoded[sector*512]; trackio_sec_mask bit set.
; -----------------------------------------------------------------------------
TrackIo_DecTrack:
    movem.l d2-d7/a0-a4,-(sp)
    move.l #$55555555,d3
    lea trackio_encoded,a1
    lea trackio_encoded+(TRACKIO_MFM_WORDS*2),a4
    moveq #0,d7                      ; unique sectors accepted

.secloop:
    cmp.w #TRACKIO_SECTORS_PER_TRK,d7
    bge .done

    move.l a1,a2
.getsync:
    cmp.l a4,a2
    bhs .done
    cmp.w #$4489,(a2)+
    bne .getsync
    cmp.l a4,a2
    bhs .done
    cmp.w #$4489,(a2)
    beq .getsync
    ; a2 -> odd half of sector ID long

    lea $438(a2),a0                  ; need ID + header + 512 odd + 512 even
    cmp.l a4,a0
    bhi .done

    move.l (a2),d0
    move.l 4(a2),d1
    bsr.w TrackIo_DecodeMFMLong
    ; d0 = $FFttssgg (format, track, sector, gap)
    move.l d0,d1
    rol.l #8,d1
    cmp.b #$FF,d1                    ; AmigaDOS format marker
    bne .advance

    ; Header track must match the cylinder/side we sought.
    move.l d0,d1
    swap d1                          ; 68000: no lsr.l #16
    and.w #$00FF,d1
    cmp.w trackio_want_track,d1
    bne .advance

    moveq #0,d2
    move.l d0,d2
    lsr.l #8,d2                      ; low byte = sector
    and.w #$00FF,d2
    cmp.w #TRACKIO_SECTORS_PER_TRK,d2
    bhs .advance

    move.w trackio_sec_mask,d0
    btst d2,d0
    bne .advance                     ; already have this sector

    ; Header checksum: XOR of info+label MFM longs (10 longs) & mask.
    moveq #0,d5
    move.l a2,a0
    moveq #10-1,d6
.hdrxor:
    move.l (a0)+,d0
    eor.l d0,d5
    dbf d6,.hdrxor
    and.l d3,d5
    move.l $28(a2),d0
    move.l $2c(a2),d1
    bsr.w TrackIo_DecodeMFMLong
    cmp.l d0,d5
    bne .advance

    ; Data checksum (Sting): decode csum at $30, XOR raw data MFM & mask.
    move.l $30(a2),d0
    move.l $34(a2),d1
    bsr.w TrackIo_DecodeMFMLong
    move.l d0,d5                     ; expected data checksum

    lea $38(a2),a0                   ; odd data bits
    lea trackio_decoded,a3
    move.w d2,d0
    mulu #TRACKIO_BYTES_PER_SECTOR,d0
    adda.l d0,a3

    moveq #0,d4                      ; running raw MFM XOR
    moveq #127,d6
.dataloop:
    move.l (a0),d0
    move.l $200(a0),d1
    eor.l d0,d4
    eor.l d1,d4
    addq.l #4,a0
    bsr.w TrackIo_DecodeMFMLong
    move.l d0,(a3)+
    dbf d6,.dataloop

    and.l d3,d4
    cmp.l d4,d5
    bne .advance                     ; bad data CRC — do not set mask bit

    move.w trackio_sec_mask,d0
    bset d2,d0
    move.w d0,trackio_sec_mask
    addq.w #1,d7

.advance:
    lea $438(a2),a1                  ; Sting skip: next sector MFM
    cmp.l a4,a1
    bhs .done
    bra .secloop

.done:
    movem.l (sp)+,d2-d7/a0-a4
    rts

; d0=odd MFM long, d1=even MFM long, d3=$55555555 -> d0 decoded long
TrackIo_DecodeMFMLong:
    and.l d3,d0
    and.l d3,d1
    add.l d0,d0
    or.l d1,d0
    rts

; MFM DMA destination must be chip RAM (DSKPTH). Decoded track stays with it
; so the section is never empty when only one buffer is referenced.
    SECTION trackio_bss,BSS_C
    CNOP 0,4

trackio_encoded:         ds.b (TRACKIO_MFM_WORDS*2)
trackio_decoded:         ds.b TRACKIO_DECODED_SIZE
