; Auto-generated bob include
; BOB data generated from import_bob_player.png
; Row-interleaved format: 2 bitplanes, original width=16px, converted width=16px (1 chunks)
; Layout: For each image row (0..3): plane0 row, plane1 row, ... plane1 row
	SECTION bobs,DATA_C
	CNOP	0,4
	XDEF	bob_import_bob_player, bob_import_bob_player_data, bob_import_bob_player_mask, bob_import_bob_player_palette
bob_import_bob_player_palette:
	DC.W	$000	; color 0
	DC.W	$0F0	; color 1
	DC.W	$F00	; color 2
	DC.W	$000	; color 3

bob_import_bob_player_data:
	DC.W	16
	DC.W	4
	DC.W	%0001010101010101	; y=0 pl=0 chunk=0
	DC.W	%0010101010101010	; y=0 pl=1 chunk=0
	DC.W	%0010101010101010	; y=1 pl=0 chunk=0
	DC.W	%0001010101010101	; y=1 pl=1 chunk=0
	DC.W	%0001010101010101	; y=2 pl=0 chunk=0
	DC.W	%0010101010101010	; y=2 pl=1 chunk=0
	DC.W	%0010101010101010	; y=3 pl=0 chunk=0
	DC.W	%0001010101010101	; y=3 pl=1 chunk=0

bob_import_bob_player_mask:
	DC.W	16
	DC.W	4
	DC.W	%0011111111111111	; y=0 pl=0 chunk=0
	DC.W	%0011111111111111	; y=0 pl=1 chunk=0
	DC.W	%0011111111111111	; y=1 pl=0 chunk=0
	DC.W	%0011111111111111	; y=1 pl=1 chunk=0
	DC.W	%0011111111111111	; y=2 pl=0 chunk=0
	DC.W	%0011111111111111	; y=2 pl=1 chunk=0
	DC.W	%0011111111111111	; y=3 pl=0 chunk=0
	DC.W	%0011111111111111	; y=3 pl=1 chunk=0

bob_import_bob_player:
	DC.L	bob_import_bob_player_data, bob_import_bob_player_mask, bob_import_bob_player_palette
	DC.W	16, 4, 4
