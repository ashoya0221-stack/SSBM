# Alternate squeeze loop for the manual 30-cycle add-on.
# pair_state +4 is the next native animation frame that triggers a squeeze.
# A squeeze seeks MH back to frame 49; sync_partner brings CH back on the next tick.
pair_squeeze:
lwz 8,16(27)
cmpwi 8,0
bne pair_recovery
lfs 0,0x894(30)
fctiwz 0,0
stfd 0,0x30(1)
lwz 26,0x34(1)
bl sync_partner
lwz 8,4(27)
cmpw 26,8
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
li 8,LONG_HOLD_NEXT
stw 8,4(27)
lis 0,0x4244
stw 0,0x34(1)
lfs 1,0x34(1)
mr 3,31
CALL ANIM_SEEK
mr 3,31
CALL ANIM_EVALUATE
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
