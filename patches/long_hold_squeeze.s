# 30-hit derivative of the original five-hit squeeze.
# Keep the original startup, capture, animation callbacks and release path intact.
# MH is still the sole coordinator; CH is reset in the same tick at each cycle.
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
cmpwi 8,LONG_HOLD_COUNT
bge throw_due
cmpwi 8,0
bne long_hold_next_peak
li 9,LONG_HOLD_FIRST
b long_hold_peak_ready
long_hold_next_peak:
li 9,LONG_HOLD_NEXT
long_hold_peak_ready:
cmpw 26,9
blt throw_due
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
bge throw_due
# Reinitialize both active states, then evaluate both hands at frame 49
# inside the same callback so their TransN/root-motion history advances together.
li 8,48
stw 8,4(27)
mr 3,31
CALL ANIM_INIT
mr 3,31
bl reset_transn_history
mr 3,29
CALL ANIM_INIT
mr 3,29
bl reset_transn_history
lis 0,0x4244
stw 0,0x38(1)
lfs 1,0x38(1)
lwz 3,0x28(31)
CALL ANIM_REQ_FRAME
mr 3,31
CALL ANIM_EVALUATE
throw_due:
lwz 8,16(27)
cmpwi 8,0
bne pair_recovery
cmpwi 26,THROW_FRAME
blt tick_done
mr 3,31
li 4,9
bl play_sfx
mr 3,31
bl throw_victim
mr 3,29
bl throw_victim
li 0,1
stw 0,16(27)

# Match the root-motion bookkeeping reset performed by the native
# Fighter_ActionStateChange path when an animation begins at frame zero.
reset_transn_history:
lwz 8,0x2c(3)
li 0,0
stw 0,0x6a4(8)
stw 0,0x6a8(8)
stw 0,0x6ac(8)
stw 0,0x6b0(8)
stw 0,0x6b4(8)
stw 0,0x6b8(8)
lwz 9,0x68c(8)
stw 9,0x698(8)
lwz 9,0x690(8)
stw 9,0x69c(8)
lwz 9,0x694(8)
stw 9,0x6a0(8)
blr
