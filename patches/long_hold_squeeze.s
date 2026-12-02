# Alternate squeeze loop for the manual 30-cycle add-on.
# Repeats the native 49->78 flexion segment, keeping both hand animations aligned.
pair_squeeze:
lwz 8,16(27)
cmpwi 8,0
bne pair_recovery
lfs 0,0x894(30)
fctiwz 0,0
stfd 0,0x30(1)
lwz 26,0x34(1)
lwz 8,4(27)
cmpw 26,8
ble tick_done
stw 26,4(27)
bl sync_partner
lwz 8,8(27)
cmpwi 8,0
bne long_hold_next_peak
li 9,LONG_HOLD_FIRST
b long_hold_peak_ready
long_hold_next_peak:
li 9,LONG_HOLD_NEXT
long_hold_peak_ready:
cmpw 26,9
blt tick_done
mr 3,31
bl emit_pummel
mr 3,29
bl emit_pummel
mr 3,31
lis 4,4
ori 4,4,0xe212
bl play_sfx
lwz 8,8(27)
addi 8,8,1
stw 8,8(27)
li 0,HITLAG_DAMAGE
stw 0,0x1914(30)
stw 0,0x1914(28)
cmpwi 8,LONG_HOLD_COUNT
bge long_hold_throw
# Seek both hands to the first native flexion peak. The next pass through
# frame 78 is one complete additional squeeze cycle.
lis 0,0x4244
stw 0,0x34(1)
lfs 1,0x34(1)
mr 3,31
CALL ANIM_SEEK
mr 3,31
CALL ANIM_EVALUATE
lis 0,0x4244
stw 0,0x34(1)
lfs 1,0x34(1)
mr 3,29
CALL ANIM_SEEK
mr 3,29
CALL ANIM_EVALUATE
li 8,LONG_HOLD_FIRST
stw 8,4(27)
b tick_done
long_hold_throw:
li 0,1
stw 0,16(27)
mr 3,31
li 4,9
bl play_sfx
mr 3,31
bl throw_victim
mr 3,29
bl throw_victim
b pair_recovery
