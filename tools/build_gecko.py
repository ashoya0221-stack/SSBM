#!/usr/bin/env python3
"""Build an experimental, version-checked US 1.00 Gecko restoration.

Only generated patch text is written. Input game files are never modified.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

try:
    from .fighter_dat import FighterDat
    from .inspect_dol import inspect
    from .inspect_animations import inspect_pair
    from .packed_runtime import pack_runtime, loader_source, helper_sources
except ImportError:
    from fighter_dat import FighterDat
    from inspect_dol import inspect
    from inspect_animations import inspect_pair
    from packed_runtime import pack_runtime, loader_source, helper_sources


ROOT = Path(__file__).resolve().parents[1]
DAT_HASHES = {
    "master": "e563fb4b2d3d83758f976c11f85aa0898eb7dae1a7228b758b9d115312a371c9",
    "crazy": "26e4475f0e4f5f7b322bc96d652566e7737b5b9e90eceaac5c697997f2e45f60",
}
FUNCTIONS = {
    "MASTER_MOVE": 0x80150474, "CRAZY_MOVE": 0x8015B080,
    "MASTER_IDLE": 0x801506C8, "CRAZY_IDLE": 0x8015B2D4,
    "GET_HAND": 0x8015BA34, "PLAYER_GET_ENTITY": 0x80034090,
    "CHANGE_STATE": 0x80069288,
    "ANIM_INIT": 0x8006EA48, "ANIM_REMAINING": 0x8006F0DC,
    "INIT_GRAB": 0x8007E034, "SET_GRAB_MASK": 0x8007E058,
    "CLEAR_HITBOXES": 0x8007AD14, "CREATE_HITBOX": 0x800710A8,
    "SET_THROW_DATA": 0x80071C90, "CAPTURE_CUT": 0x800DC304,
    "MH_THROWN": 0x801553EC, "CH_THROWN": 0x8015AE9C,
    "APPLY_THROW": 0x800DDE5C, "LAUNCH_VICTIM": 0x800DE374,
    "RANDI": 0x8037E6CC,
    "PLAY_SFX": 0x80087EA0, "BOSS_LAUGH": 0x8015BC44,
    "ANIM_SEEK": 0x8006EA8C, "ANIM_EVALUATE": 0x8006E858,
    "JOINT_WORLD": 0x8000B1CC, "GROUND_PROBE": 0x80081B2C,
    "GROUND_IMPACT": 0x80097628, "SET_AIRBORNE": 0x8007D338,
    "ALLOC": 0x8037D330, "FLUSH_CODE": 0x80342EDC,
    "INVALIDATE_CODE": 0x80342FA4,
    "TAKE_DAMAGE": 0x8006CB20, "RECORD_HIT": 0x80078648,
    "APPLY_FLOWER": 0x8007F9C4, "HIT_EFFECT": 0x80078264,
    "RESET_HIT_VICTIMS": 0x80008440,
    "ATTACH_VICTIM": 0x800DAF1C, "CAPTURE_FOLLOW": 0x800DB018,
    "PLAYER_SET_SLOT_POS": 0x800327A8,
}


def data_words(settings):
    """Native hitbox encoding; only scalar parameters, no archived assets."""
    start, end = settings["grab_start_frame"], settings["grab_end_frame"]
    radius = round(settings["grab_radius"] * 256)
    output = {}
    for hand, suffix, mirrored in (("master", "MH", False), ("crazy", "CH", True)):
        output[f"GRAB_DATA_{suffix}"] = ([
            0x0800000F, 0x44000000, 156, 0x00007F40,
        ] if not mirrored else []) + [
            0x08000000 | start, 0x2C009000, (radius << 16) | 0x03E8,
            0x07D007D0 if mirrored else 0x07D0F830,
            0x14190013, 0x00200007, 0x08000000 | end, 0x40000000, 0,
        ]
        element = settings[hand]["pummel_element"]
        damage = settings[hand]["pummel_damage"]
        output[f"PUMMEL_PARAMS_{suffix}"] = [
            struct.unpack(">I", struct.pack(">f", damage))[0], damage,
            settings[hand]["pummel_hit_sound"], element,
        ]
        output[f"PUMMEL_DATA_{suffix}"] = [
            0x2C089000 | settings[hand]["pummel_damage"], 0x096003E8,
            0xFC1807D0 if mirrored else 0xFC18F830, 0x28000012,
            (element << 18) | 0x10F,
            0x00080000,  # native reader's following-word victim-only flag
        ]
        # MH's resident tag throw and CH's resident reverse throw knockback.
        output[f"THROW_DATA_{suffix}"] = [
            0x88000000 | settings[hand]["throw_damage"],
            (settings["slam_angle"] << 23) | (0x118000 if mirrored else 0x190000),
            0x1E002000 if mirrored else 0x19002000,
        ]
    return output


def expand(source, settings):
    constants = dict(FUNCTIONS)
    for i, frame in enumerate(settings["pummel_frames"], 1):
        constants[f"PUMMEL_{i}"] = frame
    constants["ACTIVE_FRAMES"] = settings["pummel_active_frames"]
    constants["GRAB_START"] = settings["grab_start_frame"]
    constants["GRAB_END"] = settings["grab_end_frame"]
    constants["THROW_FRAME"] = settings["throw_frame"]
    constants["HITLAG_DAMAGE"] = max(settings[h]["pummel_damage"] for h in ("master", "crazy"))
    constants["SLAM_DROP_BITS"] = struct.unpack(">I", struct.pack(">f", settings["release_drop"]))[0]
    blobs = data_words(settings)
    calls = Counter(re.findall(r"^\s*(?:CALL|TAIL) (\w+)\s*$", source, re.M))
    thunks = {name for name, count in calls.items() if count > 1}
    lines = []
    counter = 0
    for raw in source.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line == "ENTER":
            lines += ["stwu 1,-0x60(1)", "mflr 0", "stw 0,0x64(1)", "stmw 26,0x48(1)"]
        elif line in ("LEAVE", "LEAVE_HOOK"):
            lines += ["lmw 26,0x48(1)", "lwz 0,0x64(1)", "mtlr 0", "addi 1,1,0x60"]
            if line == "LEAVE":
                lines.append("blr")
        elif line.startswith(("CALL ", "TAIL ")):
            name = line.split()[1]
            if name in thunks:
                branch = "bl" if line.startswith("CALL ") else "b"
                lines.append(f"{branch} native_{name}")
            else:
                value = constants[name]
                lines += [f"lis 12,{value >> 16}", f"ori 12,12,{value & 0xFFFF}",
                          "mtctr 12", "bctrl" if line.startswith("CALL ") else "bctr"]
        elif line.startswith("PTR "):
            reg, target = line[4:].split(",")
            label = f"get_pc_{counter}"
            counter += 1
            lines += [f"bl {label}", label + ":", f"mflr {reg}",
                      f"addi {reg},{reg},{target}-{label}"]
        elif line in blobs:
            lines += [f".long 0x{word:08x}" for word in blobs[line]]
        else:
            for key, value in constants.items():
                line = re.sub(r"\b" + key + r"\b", str(value), line)
            lines.append(line)
    # Keep the manual capture-follow helper after runtime_end, so its hook
    # branch skips the veneers. Short standalone snippets (selector/request/
    # reset hooks) have no runtime_end label and retain the original tail slot.
    veneers = []
    for name in sorted(thunks):
        value = constants[name]
        veneers += [f"native_{name}:", f"lis 12,{value >> 16}",
                    f"ori 12,12,{value & 0xFFFF}", "mtctr 12", "bctr"]
    if "runtime_end:" in lines:
        tail = lines.index("runtime_end:")
        lines[tail:tail] = veneers
    else:
        lines[-2:-2] = veneers
    labels, pc = {}, 0
    for line in lines:
        if line.endswith(":"):
            labels[line[:-1]] = pc
        else:
            pc += 4
    return "\n".join(lines), labels


def assemble(source, settings):
    from keystone import Ks, KS_ARCH_PPC, KS_MODE_PPC32, KS_MODE_BIG_ENDIAN
    expanded, labels = expand(source, settings)
    ks = Ks(KS_ARCH_PPC, KS_MODE_PPC32 | KS_MODE_BIG_ENDIAN)
    code, _ = ks.asm(expanded, as_bytes=True)
    if len(code) != max(labels.values(), default=0) + 4:
        # Every payload ends in an explicitly labeled single nop.
        raise ValueError("assembler layout differs from symbol layout")
    return bytes(code), labels, expanded


def c2(address, code):
    if len(code) % 4 or address & 3:
        raise ValueError("unaligned C2 hook")
    words = list(struct.unpack(">" + "I" * (len(code) // 4), code))
    if len(words) % 2 == 0:
        words.append(0x60000000)
    words.append(0)  # code handler fills this with the branch back to hook+4
    result = [f"{0xC2000000 | (address & 0x1FFFFFF):08X} {len(words) // 2:08X}"]
    result += [f"{words[i]:08X} {words[i+1]:08X}" for i in range(0, len(words), 2)]
    return result


def build(settings, force_combo=False, manual=False):
    frames = settings["pummel_frames"]
    if (len(frames) != 5 or frames != sorted(set(frames)) or frames[0] < 1
            or frames[-1] + settings["pummel_active_frames"] >= settings["throw_frame"]
            or settings["throw_frame"] >= 331 or settings["pummel_active_frames"] < 1
            or any(b - a <= settings["pummel_active_frames"] for a, b in zip(frames, frames[1:]))):
        raise ValueError("invalid pummel/throw schedule")
    if not 0 < settings["grab_start_frame"] < settings["grab_end_frame"] < 180:
        raise ValueError("invalid grab window")
    if not 0 < settings["grab_radius"] < 128:
        raise ValueError("invalid grab radius")
    if settings["slam_angle"] != 270 or not 0 < settings["release_drop"] < 64:
        raise ValueError("invalid downward slam parameters")
    for hand in ("master", "crazy"):
        if not (1 <= settings[hand]["pummel_damage"] <= 1023
                and 0 <= settings[hand]["pummel_element"] <= 16
                and settings[hand]["pummel_element"] != 8
                and 1 <= settings[hand]["throw_damage"] <= 1023):
            raise ValueError("invalid damage or element")
    source = (ROOT / "patches/tagtsukamu.s").read_text()
    if not manual:
        # Keep the established CPU v4 runtime unchanged: remove the Human-only
        # attachment and Player nametag callback while retaining get_slots.
        manual_follow = (
            "bl get_slots\n"
            "mr 26,8\n"
            "mr 27,9\n"
            "lwz 10,0x1a58(8)\n"
            "cmpwi 10,0\n"
            "beq on_grab_slots_ready\n"
            "lwz 11,0x2c(10)\n"
            "mr 3,8\n"
            "mr 4,11\n"
            "CALL ATTACH_VICTIM\n"
            "mr 8,26\n"
            "mr 9,27\n"
            "on_grab_slots_ready:\n"
        )
        if source.count(manual_follow) != 1:
            raise ValueError("manual capture-follow block is missing")
        if source.count("runtime_end:\nnop\nb runtime_exit\n") != 1:
            raise ValueError("manual capture-follow runtime tail is missing")
        source = source.replace(manual_follow, "bl get_slots\n", 1)
        start = source.index("runtime_end:\nnop\nb runtime_exit\n")
        end_marker = "runtime_exit:\nnop"
        end = source.index(end_marker, start) + len(end_marker)
        source = source[:start] + "runtime_end:\nnop" + source[end:]
    hook = 0x80150320 if manual else 0x8014FB2C
    if manual:
        # The tested Human path is two-stage: 4P starts CH and leaves request
        # 380 pending; 3P's MH input handler then reaches its partner-request
        # branch at 0x80150320. Reuse its original GObj and vector stack ABI.
        entry, body = source.split("start_pair:\n", 1)
        replacements = (
            ("stfs 0,0x34(1)", "stfs 0,0x18(1)"),
            ("mr 3,28", "mr 3,30"),
            ("addi 5,1,0x8c", "addi 5,1,0x70"),
        )
        for old, new in replacements:
            if entry.count(old) != 1:
                raise ValueError(f"manual MH entry expected exactly one {old!r}")
            entry = entry.replace(old, new, 1)
        source = entry + "start_pair:\n" + body
        if source.count("li 3,28\nCALL GET_HAND") != 2 or source.count(
                "li 3,27\nCALL GET_HAND") != 1:
            raise ValueError("unexpected manual MH/CH lookup call sites")
        # Once start_pair has stored the reciprocal hand GObjs at +0x1A5C,
        # animation callbacks read that stable partner pointer rather than
        # re-querying the player manager on every tick.
        tag_at = source.index("tag_anim:\n")
        before_tag, tag_tail = source[:tag_at], source[tag_at:]
        if tag_tail.count("li 3,28\nCALL GET_HAND\nmr 29,3\n") != 1:
            raise ValueError("manual primary callback partner lookup changed")
        if tag_tail.count("li 3,27\nCALL GET_HAND\n") != 1:
            raise ValueError("manual secondary callback partner lookup changed")
        tag_tail = tag_tail.replace(
            "li 3,28\nCALL GET_HAND\nmr 29,3\n",
            "lwz 29,0x1a5c(30)\n", 1)
        tag_tail = tag_tail.replace(
            "li 3,27\nCALL GET_HAND\n",
            "li 3,2\nCALL PLAYER_GET_ENTITY\n", 1)
        source = before_tag + tag_tail
        # The remaining P4 lookup in start_pair resolves Crazy Hand's GObj.
        source = source.replace("li 3,28\nCALL GET_HAND",
                                "li 3,3\nCALL PLAYER_GET_ENTITY")
        # Use +0x1A5C as a manual-only marker pointing to Crazy Hand from
        # both hand Fighter objects; the native CPU build remains untouched.
        if source.count("stw 31,0x1a5c(28)") != 1:
            raise ValueError("manual secondary hand link store changed")
        source = source.replace("stw 31,0x1a5c(28)",
                                "stw 29,0x1a5c(28)", 1)
        if source.count("lwz 0,0x2250(28)\ncmpwi 0,380\nbne start_cancel") != 1:
            raise ValueError("US 1.00 manual pair gate must remain request 380")
        source = source.replace("tag_anim:\nENTER\nmr 31,3\n",
                                "tag_anim:\nENTER\nmr 31,3\n"
                                "bl sync_captured_slots\nmr 3,31\nbl manual_grab_tick\n")
        source = source.replace("# Data use no absolute relocations.",
                                (ROOT / "patches/manual_grab.s").read_text()
                                + "\n# Data use no absolute relocations.")
    runtime, symbols, expanded = assemble(source, settings)
    selection = """
        stw 27,0x224c(29)
        cmpwi 27,5
        bne selection_end
        ENTER
        li 3,27
        CALL GET_HAND
        cmpwi 3,0
        beq no_master
        lwz 8,0x2c(3)
        lwz 0,0x10(8)
        cmpwi 0,344
        beq no_master
        cmpwi 0,345
        beq no_master
        lbz 0,0x221f(8)
        andi. 0,0,0x10
        bne no_master
        SELECT
        b selection_restore
        no_master:
        li 3,343
        selection_restore:
        LEAVE_HOOK
        selection_end:
        nop
    """.replace("SELECT", "li 3,380" if force_combo else "li 3,4\nCALL RANDI\naddi 3,3,377")
    selector, _, _ = assemble(selection, settings)
    request = """
        stfs 0,0x2c(1)
        ENTER
        mr 3,31
        lis 4,0x8015
        ori 4,4,0xa114
        addi 5,1,0x84
        CALL CRAZY_MOVE
        LEAVE_HOOK
        request_end:
        nop
    """
    requester, _, _ = assemble(request, settings)
    # The generator validates the full US 1.00 DOL hash before exporting.
    # Keep the two runtime signature guards on the non-manual distributions.
    lines = [] if manual else ["2014F8E0 7C0802A6", "20155A84 7C0802A6"]
    if not manual:
        lines += c2(0x80155CCC, selector)
        lines += c2(0x80155FDC, requester)
    # The core lives in game-allocated memory and expires with the native heap.
    # Compress our own code to leave the default Gecko area usable by test codes.
    # Return to the original caller after the entry trampoline has run.
    resume = hook + 4
    back = struct.pack(">4I", 0x3D800000 | (resume >> 16),
                       0x618C0000 | (resume & 0xFFFF), 0x7D8903A6, 0x4E800420)
    packed = pack_runtime(runtime + back)
    # The direct MH hook uses r30 for its incoming GObj; ENTER/LEAVE_HOOK
    # preserve r26-r31. r3 is intentionally not part of this callback ABI.
    loader, loader_labels, _ = assemble(
        loader_source(packed, len(runtime) + len(back), preserve_r3=False), settings)
    reset, sound_mask = helper_sources(loader_labels["loaded_core"], hook)
    reset_code, _, _ = assemble(reset, settings)
    sound_code, _, _ = assemble(sound_mask, settings)
    lines += c2(hook, loader)
    lines += c2(0x80373574, reset_code)
    lines += c2(0x80026FAC, sound_code)
    if manual:
        # Fighter_procPlayer's final callback runs after the original nametag
        # coordinate update. Both hand objects carry a Tagtsukamu-only marker
        # at Fighter+0x1A5C pointing to Crazy Hand's GObj.
        nametag_hook = """
            lwz 8,0x1a58(31)
            cmpwi 8,0
            beq nametag_post_done
            lwz 8,0x2c(8)
            lwz 3,0x1a5c(8)
            cmpwi 3,0
            beq nametag_post_done
            lwz 3,0x2c(3)
            addi 5,3,0xb0
            lbz 3,0x0c(31)
            lbz 4,0x221f(31)
            rlwinm 4,4,29,31,31
            CALL PLAYER_SET_SLOT_POS
        nametag_post_done:
            lwz 0,0x1c(1)
        nametag_post_update_end:
        nop
        """
        nametag_hook_code, _, _ = assemble(nametag_hook, settings)
        lines += c2(0x8006D94C, nametag_hook_code)
    lines.append("E0000000 80008000")
    # Dolphin 5.0-21460's default 6 KiB handler area, less its 2880-byte handler
    # and the 8-byte code-list header. Do not silently emit an oversized code.
    code_list_bytes = len(lines) * 8
    if code_list_bytes > 3256:
        raise ValueError(f"patch exceeds Dolphin's default Gecko code-list capacity: {code_list_bytes} > 3256 bytes")
    # The user's supplied GALE01.ini also enables the 88-byte widescreen Gecko
    # code. Reserve that space in the manual build so both codes fit together.
    if manual and code_list_bytes + 88 > 3256:
        raise ValueError(
            f"manual patch plus existing widescreen code exceeds Gecko capacity: "
            f"{code_list_bytes} + 88 > 3256 bytes"
        )
    return "\n".join(lines) + "\n", runtime, symbols, expanded


def validate_inputs(dol_data, master_data, crazy_data):
    profile = json.loads((ROOT / "config/us-1.00.json").read_text())
    inspect(dol_data, profile)
    for hand, data, motion, root_name in (
        ("master", master_data, 339, "ftDataMasterhand"),
        ("crazy", crazy_data, 334, "ftDataCrazyhand"),
    ):
        if hashlib.sha256(data).hexdigest() != DAT_HASHES[hand]:
            raise ValueError(f"unsupported {hand} DAT hash")
        archive = FighterDat(data)
        if archive.name != root_name or not archive.motion(motion)["name"].endswith(
                "_Tagtsukamu_figatree"):
            raise ValueError(f"unexpected {hand} motion mapping")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dol", type=Path)
    parser.add_argument("master_dat", type=Path)
    parser.add_argument("crazy_dat", type=Path)
    parser.add_argument("--master-aj", type=Path)
    parser.add_argument("--crazy-aj", type=Path)
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    try:
        validate_inputs(args.dol.read_bytes(), args.master_dat.read_bytes(), args.crazy_dat.read_bytes())
        settings = json.loads((ROOT / "config/restoration.json").read_text())
        if bool(args.master_aj) != bool(args.crazy_aj):
            raise ValueError("supply both --master-aj and --crazy-aj")
        if args.master_aj:
            report = inspect_pair(args.master_dat.read_bytes(), args.master_aj.read_bytes(),
                                  args.crazy_dat.read_bytes(), args.crazy_aj.read_bytes())
            if any(r["finger_flexion_peaks"] != settings["pummel_frames"]
                   for r in report.values()):
                raise ValueError("configured pulses differ from supplied AJ flexion peaks")
            print("Both AJ archives verified: 78 / 331 / 100 frames; five matching flexion peaks")
        outputs = {}
        for force, manual, name in ((False, False, "Tagtsukamu-US-1.00"),
                                    (True, False, "Tagtsukamu-US-1.00-combo-test"),
                                    (False, True, "Tagtsukamu-US-1.00-manual")):
            text, _, _, _ = build(settings, force, manual)
            outputs[name + ".txt"] = text
        args.out_dir.mkdir(parents=True, exist_ok=True)
        for name, text in outputs.items():
            (args.out_dir / name).write_text(text, encoding="ascii")
            print(args.out_dir / name)
    except (OSError, ValueError, KeyError, ImportError, struct.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
