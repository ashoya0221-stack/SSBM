# Reproduce the native Fighter_ChangeMotionState root-motion history reset.
# r3 = hand GObj. The TransN fields are animation offsets, not world position.
reset_root_motion:
lwz 4,0x2c(3)
lbz 5,0x594(4)
andi. 0,5,0x80
beq reset_secondary
li 6,0
stw 6,0x6a4(4)
stw 6,0x6a8(4)
stw 6,0x6ac(4)
stw 6,0x6b0(4)
stw 6,0x6b4(4)
stw 6,0x6b8(4)
lwz 7,0x68c(4)
stw 7,0x698(4)
lwz 7,0x690(4)
stw 7,0x69c(4)
lwz 7,0x694(4)
stw 7,0x6a0(4)
reset_secondary:
andi. 0,5,0x04
beq reset_root_done
li 6,0
stw 6,0x6d8(4)
stw 6,0x6dc(4)
stw 6,0x6e0(4)
stw 6,0x6e4(4)
stw 6,0x6e8(4)
stw 6,0x6ec(4)
lwz 7,0x6c0(4)
stw 7,0x6cc(4)
lwz 7,0x6c4(4)
stw 7,0x6d0(4)
lwz 7,0x6c8(4)
stw 7,0x6d4(4)
reset_root_done:
blr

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
mr 3,29
CALL ANIM_INIT
lis 0,0x4244
stw 0,0x38(1)
lfs 1,0x38(1)
lwz 3,0x28(31)
CALL ANIM_REQ_FRAME
mr 3,31
CALL ANIM_EVALUATE
mr 3,31
bl reset_root_motion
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
