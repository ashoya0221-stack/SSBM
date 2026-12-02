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
# Rebuild both active animation states at the same boundary, then seek both
# complete skeletons to frame 49. ANIM_REQ_FRAME alone only requests a frame;
# ANIM_INIT clears the per-animation state accumulated by the repeated loop.
li 8,48
stw 8,4(27)
mr 3,31
CALL ANIM_INIT
mr 3,29
CALL ANIM_INIT
# ANIM_SEEK ABI: f1=target frame, f2=1.0, f3=0.0.
lis 0,0x4244
stw 0,0x38(1)
lfs 1,0x38(1)
lis 0,0x3f80
stw 0,0x3c(1)
lfs 2,0x3c(1)
li 0,0
stw 0,0x40(1)
lfs 3,0x40(1)
mr 3,31
CALL ANIM_SEEK
mr 3,29
CALL ANIM_SEEK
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
