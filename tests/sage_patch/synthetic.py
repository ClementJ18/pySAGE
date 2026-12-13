"""A synthetic PE32 image carrying the ROTWK patch sites, with the real original bytes planted.

The point is that the whole apply + verify path runs in CI without the copyrighted `game.dat`:
every address a patch asserts, repoints or replaces exists here holding exactly what the real
build holds there, and nothing else does. A patch aimed at the wrong address therefore fails here
the same way it would fail on a real binary.

Everything both condition-adding patches need is planted in one image, because they share the
model-condition name table and the tests that matter most are the ones that apply *both*.

:func:`worldbuilder_image` is a second, separate image, because `desert-weather-wb` targets a
different binary. Its sites are ~35 MB apart in a 34 MB executable, so rather than allocate that
it maps only the pages the patch touches, as several small sections - which `va_to_offset` handles
exactly as it handles the real thing.

:func:`cah_factions_worldbuilder_image` is a third: `cah-factions-wb` repoints the editor's two
copies of the Create-A-Hero side table and raises ten copies of its bit count, spread over eleven
megabytes.

:func:`instance_guard_image` builds the same way, and builds both stand-ins the `multi-instance`
pair needs: `game.dat`'s two guards and `lotrbfme2ep1.exe`'s one live in different binaries, so the
image is chosen by which patch is under test.

:func:`observer_command_range_image` is sparse too, and for the same reason as the one below it:
`observer-command-range` edits one `call` in the ControlBar and reads a predicate and a pair of
switch tables spread over 2.7 MB either side of it.

:func:`observer_all_commands_image` is the same neighbourhood with less in it: that patch answers
the gate with a constant rather than a cave, so only the gate and the three sites around it exist.

:func:`observer_switch_image` is sparse for the same reason: `observer-switch` edits one `call` and
reads two functions most of a megabyte away from it, so only those two pages need to exist.

:func:`worldbuilder_mod_image` is the third Worldbuilder stand-in. Its hook sits in the editor's
own `InitInstance` and its anchors are ~16 MB away in the file-system module, so it is sparse too.

:func:`worldbuilder_object_typeahead_image` is the fourth, and the only one that plants a resource:
the object picker's dialog template lives in `.rsrc`, 5 MB past the class that opens it.

:func:`contained_horde_respawn_image` is sparse for the usual reason: `contained-horde-respawn`
hooks one instruction in `AutoHealBehavior::update` and reads four routines spread over four
megabytes below it, plus a vtable and a string in `.rdata` above.

:func:`construction_initial_health_image` is sparse because the eight sites it hooks are the whole
of the engine's construction arithmetic, spread over 1.4 MB: `BuildAssistant`'s placement, two
`GettingBuiltBehavior` paths, two `DozerAIUpdate` ones and the builder's own. Each is planted as
its full stock sequence rather than just the displaced bytes, because what entitles the caves to
their calling conventions is the instructions *around* the call - that `ecx` is still the body,
that the delta is already on the stack, that the divisor is the caller's local.

:func:`script_debug_window_image` is the odd one out: it stands in for `DebugWindowLite.dll`, so it
is the only image here built at a base other than `0x400000`.
"""

from __future__ import annotations

import struct

from sage_patch import addresses as ad
from sage_patch.patches.ai import ai_farm_kill_gate as afk
from sage_patch.patches.ai import ai_flag_capture_gate as afc
from sage_patch.patches.ai import ai_hero_build_delay as ahbd
from sage_patch.patches.ai import ai_tunnel_routing as atr
from sage_patch.patches.ai import skirmish_ai_fallback as saf
from sage_patch.patches.campaign import call_in_reinforcements as cir
from sage_patch.patches.campaign import scenario_player_factions as spf
from sage_patch.patches.campaign import summon_carryover as sc
from sage_patch.patches.combat import deploy_before_attack as dba
from sage_patch.patches.combat import drain_life_fix as dlf
from sage_patch.patches.combat import experience_award as xa
from sage_patch.patches.combat import healing_received as hr
from sage_patch.patches.commandbar import commandset_button_upgrade as cbu
from sage_patch.patches.commandbar import revive_object_binding as rob
from sage_patch.patches.commandbar import spell_store_deferral as ssd
from sage_patch.patches.commandbar import spellbook_commandset_refresh as sbcsr
from sage_patch.patches.diagnostics import crash_dump as cd
from sage_patch.patches.diagnostics import perf_scope_skip as pss
from sage_patch.patches.diagnostics import perf_stage_readout as psr
from sage_patch.patches.diagnostics import script_debug_window as sdw
from sage_patch.patches.economy import cost_modifier_upgrade_groups as cmug
from sage_patch.patches.economy import player_upgrade_discount as pud
from sage_patch.patches.economy import production_condition as pc
from sage_patch.patches.economy import production_death_no_refund as pdnr
from sage_patch.patches.economy import production_split as ps
from sage_patch.patches.experimental import battle_school as bs
from sage_patch.patches.experimental import campaign_select as cs
from sage_patch.patches.experimental import capture_the_flag as ctf
from sage_patch.patches.experimental import map_transition as mtr
from sage_patch.patches.experimental import observer_all_commands as oac
from sage_patch.patches.experimental import ranged_stand_off as rso
from sage_patch.patches.experimental import shared_control_on_leave as scl
from sage_patch.patches.experimental import smart_rally as sr
from sage_patch.patches.experimental import spellbook_hotkeys as sbhk
from sage_patch.patches.multiplayer import better_hud_toggle as bht
from sage_patch.patches.multiplayer import cah_factions as cf
from sage_patch.patches.multiplayer import lobby_faction_byte as lfb
from sage_patch.patches.multiplayer import observer_command_range as ocr
from sage_patch.patches.multiplayer import observer_switch as obs
from sage_patch.patches.platform import accel_module as accel
from sage_patch.patches.platform import command_line_skirmish as cls
from sage_patch.patches.platform import mod_load_order as mlo
from sage_patch.patches.platform import multi_instance as mi
from sage_patch.patches.platform import multi_mod as mm
from sage_patch.patches.platform import null_guards as ng
from sage_patch.patches.platform import save_temp_file as stf
from sage_patch.patches.platform import score_keeper_dangling_keys as skdk
from sage_patch.patches.platform import standalone_launcher as sl
from sage_patch.patches.platform import texture_any_extension as tae
from sage_patch.patches.render import infantry_lighting as il
from sage_patch.patches.render import interpolation_alpha as ia
from sage_patch.patches.render import render_only_frames as rof
from sage_patch.patches.render import render_rate as rrate
from sage_patch.patches.special_powers import multi_execute_cooldown as mxc
from sage_patch.patches.special_powers import recharge_rescale as rr
from sage_patch.patches.special_powers import special_power_object_cap as spoc
from sage_patch.patches.special_powers import special_power_refund_upgrade as spru
from sage_patch.patches.special_powers import spell_recharge_targets as srt
from sage_patch.patches.special_powers import trigger_recharge_list as trl
from sage_patch.patches.structures import castle_unpack_buttons as cubtn
from sage_patch.patches.structures import replace_self_rubble as rsr
from sage_patch.patches.ui import description_timers as dt
from sage_patch.patches.ui import hero_bar_slots as hbs
from sage_patch.patches.ui import herobar as hb
from sage_patch.patches.ui import kill_count_tooltip as kct
from sage_patch.patches.ui import model_condition_images as mci
from sage_patch.patches.ui import object_image_upgrade as oi
from sage_patch.patches.ui import upgrade_complete_skip_unnamed as ucsu
from sage_patch.patches.ui import upgrade_description as ud
from sage_patch.patches.units import banner_modifier as bm
from sage_patch.patches.units import gate_close_repath as gcr
from sage_patch.patches.units import horde_self_experience as hsx
from sage_patch.patches.units import multi_contain as mcon
from sage_patch.patches.units import pickup_stuff_enter as pse
from sage_patch.patches.units import wall_layer_promotion as wlp
from sage_patch.patches.upgrades import give_upgrade_all as gua
from sage_patch.patches.upgrades import grant_science_upgrade as gsu
from sage_patch.patches.upgrades import replacement_transfer as rpx
from sage_patch.patches.upgrades import upgrade_alias as ua
from sage_patch.patches.upgrades import upgrade_grant_lists as ugl
from sage_patch.patches.utils import kind_of as ko
from sage_patch.patches.utils import locomotor_sets as ls
from sage_patch.patches.utils import map_weather as dw
from sage_patch.patches.utils import map_weather as wb
from sage_patch.patches.utils import model_conditions as mc
from sage_patch.patches.utils import modifier_types as mt
from sage_patch.patches.utils import script_actions
from sage_patch.patches.utils import token_lists as tl
from sage_patch.patches.utils import weapon_set_flags as ws
from sage_patch.patches.worldbuilder import worldbuilder_mod as wbm
from sage_patch.patches.worldbuilder import worldbuilder_object_typeahead as wbt
from sage_patch.utils import call_rel32

IMAGE_BASE = 0x400000


def spellbook_commandset_refresh_image() -> bytearray:
    """A sparse image carrying the stock spellbook cache function and its read-only anchors."""
    split = 0x1000 - (sbcsr.SPELLBOOK_UI_CACHE & 0xFFF)
    planted = {
        sbcsr.SPELLBOOK_UI_CACHE: sbcsr.CACHE_BYTES[:split],
        sbcsr.SPELLBOOK_UI_CACHE + split: sbcsr.CACHE_BYTES[split:],
        **sbcsr.ANCHORS,
    }
    return _sparse_image(planted)


def spellbook_hotkeys_image() -> bytearray:
    """A sparse image carrying both hotkey sites and every helper the cave's ABI depends on.

    The two edited windows sit 0x1DA bytes apart in one function and the anchors are scattered
    across five megabytes, so a sparse image maps eight pages rather than the whole `.text`.
    """
    planted = {**sbhk.SITES, **sbhk.ANCHORS}
    return _sparse_image(planted)


def spellbook_hotkeys_and_refresh_image() -> bytearray:
    """Both spellbook patches' regions in one image, for the composition check.

    The two pin two helpers in common - `Player::getSpellBookObject` and
    `CommandSetStore::findCommandSet` - and the merge below would silently keep one patch's
    expectation over the other's if they ever disagreed about those bytes, so it asserts they
    agree first. The longer run wins, which is what makes the merged image satisfy both.
    """
    split = 0x1000 - (sbcsr.SPELLBOOK_UI_CACHE & 0xFFF)
    planted = {
        sbcsr.SPELLBOOK_UI_CACHE: sbcsr.CACHE_BYTES[:split],
        sbcsr.SPELLBOOK_UI_CACHE + split: sbcsr.CACHE_BYTES[split:],
        **sbhk.SITES,
        **sbhk.ANCHORS,
    }
    for va, blob in sbcsr.ANCHORS.items():
        shared = planted.get(va, b"")
        assert blob[: len(shared)] == shared, f"the two patches disagree about 0x{va:08x}"
        planted[va] = max(blob, shared, key=len)
    return _sparse_image(planted)


#: Where the image parks every name string, past the two tables that point into it.
STRINGS_VA = 0x00DA4000


def stock_condition_name(index: int) -> str:
    """The name the synthetic table carries at ``index``: the real one where the patch fingerprints
    it, an index-derived placeholder everywhere else."""
    return mc.TABLE_FINGERPRINT.get(index, f"COND_{index}")


def stock_weapon_set_name(index: int) -> str:
    return ws.TABLE_FINGERPRINT.get(index, f"WSFLAG_{index}")


def stock_locomotor_set_name(index: int) -> str:
    return ls.TABLE_FINGERPRINT.get(index, f"SET_STOCK_{index}")


def stock_kindof_name(index: int) -> str:
    return ko.TABLE_FINGERPRINT.get(index, f"KIND_{index}")


def synthetic_image() -> bytearray:
    strings = bytearray()
    string_vas: dict[str, int] = {}

    def intern(text: str) -> int:
        if text not in string_vas:
            string_vas[text] = STRINGS_VA + len(strings)
            strings.extend(text.encode("ascii") + b"\x00")
        return string_vas[text]

    condition_vas = [intern(stock_condition_name(i)) for i in range(mc.STOCK_BIT_COUNT)]
    weather_vas = [intern(name) for name in dw.STOCK_WEATHER_NAMES]
    weapon_set_vas = [intern(stock_weapon_set_name(i)) for i in range(ws.STOCK_FLAG_COUNT)]
    locomotor_vas = [intern(stock_locomotor_set_name(i)) for i in range(ls.STOCK_SET_COUNT)]
    kindof_vas = [intern(stock_kindof_name(i)) for i in range(ko.STOCK_KIND_COUNT)]
    modifier_vas = [intern(stock_modifier_name(i)) for i in range(mt.STOCK_TYPE_COUNT)]

    # The modifier-type table sits above the string pool, so it - not the pool - is what decides
    # how far the image has to reach.
    highest = (
        max(
            STRINGS_VA + len(strings),
            mt.NAME_TABLE_VA + (mt.STOCK_TYPE_COUNT + 1) * 4,
        )
        - IMAGE_BASE
        + 0x100
    )
    data = bytearray(((highest + 0x400) // 0x200 + 1) * 0x200)

    data[0:2] = b"MZ"
    e = 0x80
    struct.pack_into("<I", data, 0x3C, e)
    data[e : e + 4] = b"PE\x00\x00"
    struct.pack_into("<H", data, e + 4, 0x14C)  # Machine (i386)
    struct.pack_into("<H", data, e + 6, 1)  # NumberOfSections
    struct.pack_into("<H", data, e + 20, 0xE0)  # SizeOfOptionalHeader
    opt = e + 24
    struct.pack_into("<H", data, opt, 0x10B)  # PE32 magic
    struct.pack_into("<I", data, opt + 28, IMAGE_BASE)
    struct.pack_into("<I", data, opt + 32, 0x1000)  # SectionAlignment
    struct.pack_into("<I", data, opt + 36, 0x200)  # FileAlignment
    struct.pack_into("<I", data, opt + 56, 0x2000000)  # SizeOfImage
    struct.pack_into("<I", data, opt + 60, 0x400)  # SizeOfHeaders, room for more headers
    header = bytearray(40)
    header[0:8] = b".text\x00\x00\x00"
    size = len(data) - 0x1000
    struct.pack_into("<IIII", header, 8, size, 0x1000, size, 0x1000)
    data[opt + 0xE0 : opt + 0xE0 + 40] = header

    def write(va: int, blob: bytes) -> None:
        data[va - IMAGE_BASE : va - IMAGE_BASE + len(blob)] = blob

    def u32(va: int, value: int) -> None:
        struct.pack_into("<I", data, va - IMAGE_BASE, value)

    write(STRINGS_VA, bytes(strings))

    for index, va in enumerate(condition_vas):
        u32(mc.NAME_TABLE_VA + index * 4, va)
    u32(mc.NAME_TABLE_VA + mc.STOCK_BIT_COUNT * 4, 0)  # the terminator
    for va in mc.TABLE_REF_VAS:
        u32(va, mc.NAME_TABLE_VA)
    for va, prefix in mc.COUNT_SITES:
        write(va, prefix)
        u32(va + len(prefix), mc.STOCK_BIT_COUNT)
    for va in mc.XFER_LENGTH_VAS:
        write(va, bytes([0x6A, mc.XFER_STOCK_LENGTH]))  # push 0x4a

    write(pc._UPDATE_VA, pc._UPDATE_ENTRY)
    u32(pc._UPDATE_VTABLE + pc._UPDATE_VTABLE_SLOT, pc._UPDATE_VA)

    # Neither has a count to raise; the weapon-set one has a count that must *not* move, so its
    # four bytes are planted for the check that asserts exactly that.
    for table_va, vas, ref_vas in (
        (ws.NAME_TABLE_VA, weapon_set_vas, ws.TABLE_REF_VAS),
        (ls.NAME_TABLE_VA, locomotor_vas, ls.TABLE_REF_VAS),
    ):
        for index, va in enumerate(vas):
            u32(table_va + index * 4, va)
        u32(table_va + len(vas) * 4, 0)  # the terminator
        for va in ref_vas:
            u32(va, table_va)
    write(ws.BIT_COUNT_VA, ws.BIT_COUNT_BYTES)
    write(ws.XFER_COUNT_CALL_VA, ws.XFER_COUNT_CALL_BYTES)

    # `ForcedLocomotorSet`'s descriptor is reached through `HordeContain`'s field-parse table
    # pointer rather than at a fixed address, because a patch that appends a field to
    # `HordeContain` moves that table. Unrelocated, the pointer names the stock table and the
    # descriptor is the reference planted just above.
    write(ls.HORDE_FIELD_TABLE_REF_VA - 1, b"h" + struct.pack("<I", bm.FIELD_TABLE_VA))

    for index, va in enumerate(weather_vas):
        u32(dw.WEATHER_TABLE_VA + index * 4, va)
    u32(dw.WEATHER_TABLE_VA + len(weather_vas) * 4, 0)
    for va in dw.WEATHER_TABLE_REF_VAS:
        u32(va, dw.WEATHER_TABLE_VA)
    write(dw._ANY_WEATHER_DEFAULT_VA, dw._ANY_WEATHER_DEFAULT_PREFIX)
    u32(
        dw._ANY_WEATHER_DEFAULT_VA + len(dw._ANY_WEATHER_DEFAULT_PREFIX),
        len(dw.STOCK_WEATHER_NAMES),
    )
    write(
        dw._ANY_WEATHER_TEST_VA, dw._ANY_WEATHER_TEST_PREFIX + bytes([len(dw.STOCK_WEATHER_NAMES)])
    )
    write(dw.BIND_SITE.site_va, dw.BIND_SITE.original)
    write(dw.UPGRADE_SITE.site_va, dw.UPGRADE_SITE.original)

    for index, va in enumerate(kindof_vas):
        u32(ko.NAME_TABLE_VA + index * 4, va)
    u32(ko.NAME_TABLE_VA + ko.STOCK_KIND_COUNT * 4, 0)  # the terminator
    # The next table starts immediately after it in the real image, which is why the kindof table
    # cannot grow in place either.
    u32(ko.NAME_TABLE_VA + (ko.STOCK_KIND_COUNT + 1) * 4, STRINGS_VA)
    for va in ko.TABLE_REF_VAS:
        u32(va, ko.NAME_TABLE_VA)
    for va, prefix in ko.COUNT_SITES:
        write(va, prefix)
        u32(va + len(prefix), ko.STOCK_KIND_COUNT)

    for index, va in enumerate(modifier_vas):
        u32(mt.NAME_TABLE_VA + index * 4, va)
    u32(mt.NAME_TABLE_VA + mt.STOCK_TYPE_COUNT * 4, 0)  # the terminator
    for va in mt.TABLE_REF_VAS:
        u32(va, mt.NAME_TABLE_VA)

    for hook in hb.HOOKS:
        write(hook.va, hook.original)

    return data


#: Where the Worldbuilder image parks its two stock weather strings. Any mapped page will do; the
#: patch only ever follows the table's pointers.
WB_STRINGS_VA = 0x0056B000 + 0x800


def _pe32(
    sections: list[tuple[str, int, bytes]],
    size_of_image: int,
    base: int = IMAGE_BASE,
) -> bytearray:
    """A minimal PE32 whose section table maps ``(name, rva, content)``, in ascending RVA order.

    Several small sections rather than one big one is what keeps a synthetic image of a 34 MB
    binary down to a few KB: only the pages a patch reads or writes have to exist."""
    file_align, section_align = 0x200, 0x1000
    # The header block has to hold the section table *plus* room for the caves a patch appends,
    # which `append_section` refuses to write without. Sized from the mapping rather than fixed, so
    # a stand-in that grows another anchor page does not silently run a patch out of headers.
    sectab_end = 0x80 + 24 + 0xE0 + (len(sections) + 4) * 40
    headers = max(0x400, (sectab_end + file_align - 1) // file_align * file_align)
    data = bytearray(headers)
    data[0:2] = b"MZ"
    e = 0x80
    struct.pack_into("<I", data, 0x3C, e)
    data[e : e + 4] = b"PE\x00\x00"
    struct.pack_into("<H", data, e + 4, 0x14C)  # Machine (i386)
    struct.pack_into("<H", data, e + 6, len(sections))
    struct.pack_into("<H", data, e + 20, 0xE0)  # SizeOfOptionalHeader
    opt = e + 24
    struct.pack_into("<H", data, opt, 0x10B)  # PE32 magic
    struct.pack_into("<I", data, opt + 28, base)
    struct.pack_into("<I", data, opt + 32, section_align)
    struct.pack_into("<I", data, opt + 36, file_align)
    struct.pack_into("<I", data, opt + 56, size_of_image)
    struct.pack_into("<I", data, opt + 60, headers)
    struct.pack_into("<H", data, opt + 70, 0)  # DllCharacteristics: no DYNAMIC_BASE

    sectab = opt + 0xE0
    for index, (name, rva, content) in enumerate(sections):
        raw_size = (len(content) + file_align - 1) // file_align * file_align
        praw = len(data)
        header = bytearray(40)
        header[0:8] = name.encode("ascii").ljust(8, b"\x00")[:8]
        struct.pack_into("<IIII", header, 8, len(content), rva, raw_size, praw)
        struct.pack_into("<I", header, 36, 0x40000040)
        data[sectab + index * 40 : sectab + (index + 1) * 40] = header
        data += content + b"\x00" * (raw_size - len(content))
    return data


def worldbuilder_image() -> bytearray:
    """A stand-in for `Worldbuilder.exe`, mapping only the pages `desert-weather-wb` touches."""
    pages: dict[int, bytearray] = {}

    def page_of(va: int) -> bytearray:
        base = va & ~0xFFF
        return pages.setdefault(base, bytearray(0x1000))

    def write(va: int, blob: bytes) -> None:
        page = page_of(va)
        start = va & 0xFFF
        assert start + len(blob) <= 0x1000, f"0x{va:08x} straddles a page in the stand-in"
        page[start : start + len(blob)] = blob

    def u32(va: int, value: int) -> None:
        write(va, struct.pack("<I", value))

    # the two stock name strings, and the table pointing at them
    string_vas = []
    blob = bytearray()
    for name in wb.STOCK_WEATHER_NAMES:
        string_vas.append(WB_STRINGS_VA + len(blob))
        blob += name.encode("ascii") + b"\x00"
    write(WB_STRINGS_VA, bytes(blob))
    for index, va in enumerate(string_vas):
        u32(wb.WORLDBUILDER_WEATHER_TABLE_VA + index * 4, va)
    u32(wb.WORLDBUILDER_WEATHER_TABLE_VA + len(string_vas) * 4, 0)  # the terminator
    # the next table starts immediately after it, which is why it cannot grow in place
    u32(wb.WORLDBUILDER_WEATHER_TABLE_VA + (len(string_vas) + 1) * 4, WB_STRINGS_VA)

    for va, prefix in wb.WORLDBUILDER_TABLE_REF_SITES:
        write(va, prefix + struct.pack("<I", wb.WORLDBUILDER_WEATHER_TABLE_VA))
    write(
        wb.WORLDBUILDER_COMBO_BOUND_VA,
        bytes.fromhex("837de0") + bytes([len(wb.STOCK_WEATHER_NAMES)]),
    )
    for va, expected in wb.WORLDBUILDER_DIALOG_FINGERPRINT.items():
        write(va, expected)

    sections = [
        (f".s{index}", base - IMAGE_BASE, bytes(pages[base]))
        for index, base in enumerate(sorted(pages))
    ]
    return _pe32(sections, max(pages) - IMAGE_BASE + 0x1000)


#: Where the Worldbuilder modifier-type stand-in parks its name strings: a page nothing else in
#: that image uses. The patches reach them through the table's own pointers.
WB_MODIFIER_STRINGS_VA = 0x02235000


def modifier_type_worldbuilder_image() -> bytearray:
    """A stand-in for `Worldbuilder.exe`, mapping the pages the modifier-type twins touch.

    One image for both twins - `production-split-wb` and `healing-received-wb` share this table
    the same way their `game.dat` halves share the other one, so the tests that matter most are
    the ones that apply both.
    """
    strings = bytearray()
    pointers = []
    for index in range(mt.STOCK_TYPE_COUNT):
        pointers.append(WB_MODIFIER_STRINGS_VA + len(strings))
        strings += stock_modifier_name(index).encode("ascii") + b"\x00"

    table_va = mt.WORLDBUILDER_NAME_TABLE_VA
    planted: dict[int, bytes] = {
        WB_MODIFIER_STRINGS_VA: bytes(strings),
        table_va: struct.pack(f"<{len(pointers) + 1}I", *pointers, 0),
        # the next table starts immediately after it, which is why it cannot grow in place
        table_va + (len(pointers) + 1) * 4: struct.pack("<I", WB_MODIFIER_STRINGS_VA),
    }
    for va, prefix in mt.WORLDBUILDER_TABLE_REF_SITES:
        planted[va - len(prefix)] = prefix + struct.pack("<I", table_va)
    return _sparse_image(planted)


def object_image_upgrade_worldbuilder_image() -> bytearray:
    """A stand-in carrying Worldbuilder's TooltipUpgrade ModuleFactory registration.

    The generated cave only calls the editor routines at runtime, so apply/verify need to map the
    registration window itself and nothing at the function targets. This deliberately plants the
    two factory pushes and ModuleFactory load as well as the call: accepting a coincidental call
    to the same addModule routine would not establish that the hook wraps TooltipUpgrade.
    """
    call_va = ad.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER_CALL
    prefix = oi._WORLDBUILDER_REGISTER_PREFIX
    return _sparse_image(
        {
            call_va - len(prefix): prefix + oi._WORLDBUILDER_REGISTER_BYTES,
        }
    )


def grant_science_upgrade_worldbuilder_image() -> bytearray:
    """A stand-in carrying Worldbuilder's TooltipUpgrade and AudioLoopUpgrade registrations.

    Both windows are planted, the factory pushes and ModuleFactory load included, so the two
    Worldbuilder module patches can be applied to one image in either order.
    """
    return _sparse_image(
        {
            ad.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER_CALL
            - len(oi._WORLDBUILDER_REGISTER_PREFIX): oi._WORLDBUILDER_REGISTER_PREFIX
            + oi._WORLDBUILDER_REGISTER_BYTES,
            ad.WORLDBUILDER_GRANT_SCIENCE_UPGRADE_REGISTER_CALL
            - len(gsu._WORLDBUILDER_REGISTER_PREFIX): gsu._WORLDBUILDER_REGISTER_PREFIX
            + gsu._WORLDBUILDER_REGISTER_BYTES,
        }
    )


def special_power_refund_upgrade_worldbuilder_image() -> bytearray:
    """A stand-in carrying Worldbuilder's AudioLoopUpgrade and RemoveUpgradeUpgrade registrations.

    Both windows are planted, the factory pushes and ModuleFactory load included, so the two
    Worldbuilder module patches that wrap neighbouring calls can be applied to one image in
    either order.
    """
    return _sparse_image(
        {
            ad.WORLDBUILDER_GRANT_SCIENCE_UPGRADE_REGISTER_CALL
            - len(gsu._WORLDBUILDER_REGISTER_PREFIX): gsu._WORLDBUILDER_REGISTER_PREFIX
            + gsu._WORLDBUILDER_REGISTER_BYTES,
            ad.WORLDBUILDER_SPECIAL_POWER_REFUND_UPGRADE_REGISTER_CALL
            - len(spru._WORLDBUILDER_REGISTER_PREFIX): spru._WORLDBUILDER_REGISTER_PREFIX
            + spru._WORLDBUILDER_REGISTER_BYTES,
        }
    )


def _sparse_image(planted: dict[int, bytes], image_base: int = IMAGE_BASE) -> bytearray:
    """A PE32 mapping one section per touched page, each holding the bytes ``planted`` puts in it.

    Everything not planted reads as zero, which is what makes these images useful negatively as
    well: a patch that looked one instruction to either side of where it claims to would find
    nothing there.

    ``image_base`` is a parameter because not every binary `sage_patch` targets is an executable:
    a DLL stand-in has to answer `image_base()` with the DLL's own base, or every VA a patch looks
    up lands in a different section.
    """
    pages: dict[int, bytearray] = {}
    for va, blob in planted.items():
        base = va & ~0xFFF
        start = va & 0xFFF
        assert start + len(blob) <= 0x1000, f"0x{va:08x} straddles a page in the stand-in"
        pages.setdefault(base, bytearray(0x1000))[start : start + len(blob)] = blob

    sections = [
        (f".s{index}", base - image_base, bytes(pages[base]))
        for index, base in enumerate(sorted(pages))
    ]
    return _pe32(sections, max(pages) - image_base + 0x1000, image_base)


def score_keeper_dangling_keys_image() -> bytearray:
    """A stand-in carrying the four count-map windows and every site their caves return into.

    Sparse: the merge sits in `LivingWorldScoreKeeper` at `0x008F3300`, the other three in
    `xferObjectCountMap` 450 KB above it.
    """
    return _sparse_image({**{va: stock for va, stock, _routine in skdk.HOOKS}, **skdk.ANCHORS})


def save_temp_file_image() -> bytearray:
    """A stand-in carrying `saveGame`'s open call and three close sites, the store that makes
    `[ebp-0x14]` the file, and the wide open the cave calls.

    Sparse: `saveGame` is at `0x006DE498` and the open thunk 3.4 MB above it.
    """
    return _sparse_image({**{va: stock for va, stock, _r, _h in stf.HOOKS}, **stf.ANCHORS})


def wall_layer_promotion_image() -> bytearray:
    """A stand-in carrying all three gated `setLayer` calls and the routines around them.

    Sparse: the three call sites span ~0x16B000. Each hooked `call` and the three bytes that set
    up its arguments are planted adjacently, exactly as the real bodies run them, so a hook aimed
    one byte early would overwrite `mov ecx, esi` and fail here.
    """
    return _sparse_image(
        {
            **{va: stock for va, stock, _args in wlp.HOOK_SITES},
            **wlp.ANCHORS,
            wlp.VALID_MOVEMENT_WALL_LAYER_TEST: wlp.VALID_MOVEMENT_WALL_LAYER_TEST_BYTES,
            wlp.LOCOMOTOR_APPLY_TRANSFORM: wlp.LOCOMOTOR_APPLY_TRANSFORM_BYTES,
        }
    )


def ai_tunnel_routing_image() -> bytearray:
    """A stand-in carrying `aiDoCommand`'s dispatch, the vtable slots the routing takes over, and
    every engine routine its cave calls.

    Sparse: the dispatch is at `0x0066AA09`, the tunnel guard's helper 3 MB above it and the
    vtables in `.rdata`. The six hooked bytes are planted against the switch they fall into, so a
    hook one byte long or short overwrites an anchor and fails here.
    """
    slots = {va: struct.pack("<I", stock) for va, stock in atr.VTABLE_SLOTS.items()}
    return _sparse_image({atr.HOOK_VA: atr.HOOK_ORIGINAL, **atr.ANCHORS, **slots})


def gate_close_repath_image() -> bytearray:
    """A stand-in carrying the gate's re-add call and every site the repath cave depends on.

    Sparse: the gate close, the AI path code and the object hash sit in five different pages. The
    hooked call is planted between the setup and the epilogue it sits between in the real body, so
    a hook aimed at either neighbour would overwrite an anchor and fail here.
    """
    return _sparse_image({gcr.HOOK_VA: gcr.HOOK_ORIGINAL, **gcr.ANCHORS})


def upgrade_alias_image() -> bytearray:
    """A stand-in carrying `UpgradeCenter::findUpgrade` and the two helpers its cave calls.

    Sparse: the name-key generator's C-string overload sits ~1.2 MB below the lookup. The hooked
    five bytes and the resume point two bytes on are planted adjacently, exactly as the real body
    runs them, so a hook written one byte long would overwrite the resume point and fail here.
    """
    return _sparse_image({ua.HOOK_VA: ua.HOOK_ORIGINAL, **ua.ANCHORS})


def player_upgrade_discount_image() -> bytearray:
    """A stand-in carrying `calcCostToBuild`'s discount block and the stock discount sum.

    Sparse: the sum sits ~0x3F000 above the price function. The gate block is planted whole, from
    the `Type` test to the call, because the cave reads `Type` off the `esi` that block leaves
    behind. A patch that edited the wrong byte of it would fail its own anchor here.
    """
    return _sparse_image(dict(pud.ANCHORS))


def observer_switch_image() -> bytearray:
    """A stand-in carrying the palantir's observer-bar gate and both game-mode predicates.

    The gate and the predicates are ~0xB2000 apart, so a sparse image maps two pages rather than
    three-quarters of a megabyte. The two predicates are adjacent in the real binary and are
    planted that way here, which is what makes the "aimed at the wrong function" check meaningful:
    the stock target sits immediately before the new one, so a `call` left unpatched lands in real
    code rather than in zeroes.
    """
    return _sparse_image(
        {
            ad.OBSERVER_BAR_GATE_FINGERPRINT: ad.OBSERVER_BAR_GATE_FINGERPRINT_BYTES,
            **obs.ANCHORS,
        }
    )


#: The switch slots the real build maps the two paging commands to, i.e. what
#: ``index_table[command - 1]`` holds there. Planted rather than invented so that
#: `observer-command-range`'s table walk is exercised against the shape it will actually meet.
PAGING_SWITCH_SLOTS = {
    ad.GUICOMMAND_PUSH_VISIBLE_COMMAND_RANGE: 35,
    ad.GUICOMMAND_POP_VISIBLE_COMMAND_RANGE: 36,
}


def observer_command_range_image() -> bytearray:
    """A stand-in carrying the ControlBar's click gate, the click executor's switch and the
    predicate the cave tail-jumps to.

    Sparse: the gate and the predicate are ~2.7 MB apart. Only the two switch entries the patch
    reads are planted, not the whole 60-entry table - every other command therefore resolves to
    slot 0 and handler 0, which is what makes the "this command is not numbered that here" check
    fail loudly if the walk is ever aimed a byte to either side.
    """
    planted: dict[int, bytes] = {
        ad.CONTROL_BAR_CLICK_GATE_CALL: ad.CONTROL_BAR_CLICK_GATE_CALL_BYTES,
        **ocr.ANCHORS,
    }
    for command, handler, head in ocr.PAGING_COMMANDS:
        slot = PAGING_SWITCH_SLOTS[command]
        planted[ad.CONTROL_BAR_COMMAND_INDEX_TABLE + command - 1] = bytes([slot])
        planted[ad.CONTROL_BAR_COMMAND_JUMP_TABLE + slot * 4] = struct.pack("<I", handler)
        planted[handler] = head
    return _sparse_image(planted)


def observer_all_commands_image() -> bytearray:
    """A stand-in carrying the ControlBar's click gate and the three sites around it that the
    patch reads but does not write.

    Sparse, and smaller than the one above: this patch answers the gate with a constant instead
    of a cave, so it needs neither the predicate it would have tail-jumped to nor the executor's
    switch tables. What it does need that the other stand-in has no reason to plant is the
    argument build below the gate - the ``sete``/``setne`` pair that makes zeroing the whole of
    ``eax`` load-bearing.
    """
    planted: dict[int, bytes] = {
        ad.CONTROL_BAR_CLICK_GATE_CALL: ad.CONTROL_BAR_CLICK_GATE_CALL_BYTES,
        **oac.ANCHORS,
    }
    return _sparse_image(planted)


def capture_the_flag_image() -> bytearray:
    """A stand-in carrying every site `capture-the-flag` rewrites, plus the field-parse table and
    the name strings it asserts before replacing them.

    Sparse for the usual reason: the two allocation literals in `newModule`/`newModuleData`, the
    `ModuleFactory` registration, the module's own two name references and its vtable and field
    table in `.rdata` are spread over six megabytes. The stock table is planted in full - keywords,
    parse functions and offsets - because the patch refuses to run against a table that is not the
    one it read, and that refusal is the check worth having.
    """
    call = bytes([0xE8])
    push_imm32 = bytes([0x68])
    nul = bytes([0])
    planted: dict[int, bytes] = {
        ctf.INSTANCE_SIZE_VA: bytes([0x6A, ctf.STOCK_INSTANCE_SIZE]),
        ctf.MODULEDATA_SIZE_VA: bytes([0x6A, ctf.STOCK_MODULEDATA_SIZE]),
        ctf.INSTANCE_CTOR_CALL_VA: call
        + struct.pack("<i", ctf.INSTANCE_CTOR_VA - (ctf.INSTANCE_CTOR_CALL_VA + 5)),
        ctf.MODULEDATA_CTOR_CALL_VA: call
        + struct.pack("<i", ctf.MODULEDATA_CTOR_VA - (ctf.MODULEDATA_CTOR_CALL_VA + 5)),
        ctf.UPDATE_VTABLE_VA: struct.pack("<I", ctf.STOCK_UPDATE_VA),
        ctf.FIELD_TABLE_REF_VA - 1: push_imm32 + struct.pack("<I", ctf.FIELD_TABLE_VA),
    }
    for va, opcode in zip(ctf.NAME_REF_VAS, ctf.NAME_REF_OPCODES, strict=True):
        planted[va - 1] = opcode + struct.pack("<I", ctf.STOCK_NAME_VA)
    planted[ctf.STOCK_NAME_VA] = b"AutoFindHealingUpdate" + nul

    keyword_va = ctf.STOCK_NAME_VA + 0x40
    table = bytearray()
    for keyword, parse, offset in ctf.STOCK_FIELD_TABLE:
        planted[keyword_va] = keyword.encode() + nul
        table += struct.pack("<IIII", keyword_va, parse, 0, offset)
        keyword_va += 0x20
    table += struct.pack("<IIII", 0, 0, 0, 0)
    planted[ctf.FIELD_TABLE_VA] = bytes(table)
    return _sparse_image(planted)


def skirmish_ai_fallback_image() -> bytearray:
    """A stand-in carrying both hook windows in `Player::initFromDict` and everything the cave
    reaches.

    Sparse for the usual reason: the two windows and the continuation sit in two pages of
    `initFromDict`, and the four engine routines, the name-key object and the `PlayerTemplate`
    field-table entry are spread over eight megabytes around them. Everything not planted reads as
    zero, so a hook aimed one instruction to either side of where it claims to be would find
    nothing there.
    """
    return _sparse_image(
        {
            ad.PLAYER_SKIRMISH_ROUTE: ad.PLAYER_SKIRMISH_ROUTE_BYTES,
            ad.PLAYER_SKIRMISH_IMPORT: ad.PLAYER_SKIRMISH_IMPORT_BYTES,
            **saf.ANCHORS,
        }
    )


def lobby_faction_byte_image() -> bytearray:
    """A stand-in carrying the LAN packer's and parser's two seat arms, each as the whole window
    whose registers the caves read, plus the byte writer, the two nibble helpers and each parser
    arm's next read and template hand-off. Sparse: the arms sit at `0x0084AB40`-`0x0084B7DF` and
    the helpers at `0x009738A5`."""
    return _sparse_image(
        {
            **dict(lfb.WRITE_SITES),
            **dict(lfb.READ_SITES),
            **dict(lfb.SET_TEMPLATE_SITES),
            **lfb.ANCHORS,
        }
    )


def crash_dump_image() -> bytearray:
    """A stand-in carrying both crash-path windows and everything the cave reads through.

    Sparse for the usual reason: `writeMiniDump`'s argument push and `Debug::crash`'s
    `RaiseException` push sit in three pages a few kilobytes apart, and nothing else in the
    11 MB image is touched. Everything not planted reads as zero, so a window aimed one
    instruction to either side of where it claims to be would find nothing there.
    """
    return _sparse_image(
        {
            ad.MINI_DUMP_ARGS: ad.MINI_DUMP_ARGS_BYTES,
            ad.DEBUG_CRASH_RAISE: ad.DEBUG_CRASH_RAISE_BYTES,
            **cd.ANCHORS,
        }
    )


def desync_debug_image() -> bytearray:
    """A stand-in carrying the three `.data` initialisers `desync-debug` writes.

    Sparse and tiny: the patch has no code window at all, so all that has to exist is
    `NetCRCInterval` holding its stock 100, the `-verifyClientCRC` gate holding 0, and the desync
    focus frame holding its `-1` sentinel. `NET_CRC_INTERVAL` and the other two are ~0x4A00 apart,
    which is two pages here rather than one.

    Everything not planted reads as zero, which makes the image negative as well - and pointedly
    so for this patch, because a zero is a *plausible* value at two of its three sites. A patch
    that had the focus frame's address wrong by a dword would find 0 where the sentinel should be
    and fail its stock-bytes assertion, which is the failure the real binary would give too.
    """
    return _sparse_image(
        {
            ad.NET_CRC_INTERVAL: struct.pack("<I", ad.NET_CRC_INTERVAL_STOCK),
            ad.DESYNC_VERIFY_CLIENT_CRC_FLAG: bytes(1),
            ad.DESYNC_FOCUS_FRAME: struct.pack("<I", ad.DESYNC_FOCUS_FRAME_UNSET),
        }
    )


def null_guards_image() -> bytearray:
    """A stand-in carrying every guarded window and every site the null guards depend on.

    Sparse for the usual reason: the transfer check and its two jump targets share a page, its two
    `ToggleMountedSpecialAbilityUpdate` call sites are two megabytes away, and the enter state's
    `onEnter` and its vtable slot sit apart again, as do the Create-a-Hero loader and lookups, and
    `doLocomotor`, its vtable slot and the `Path` method it calls.
    Everything not planted reads as zero, so a hook aimed one instruction to either side of a
    window would find nothing there.
    """
    return _sparse_image(
        {
            ng.TRANSFER_HOOK_VA: ng.TRANSFER_HOOK_ORIGINAL,
            ng.ENTER_HOOK_VA: ng.ENTER_HOOK_ORIGINAL,
            ng.HERO_HOOK_VA: ng.HERO_HOOK_ORIGINAL,
            ng.PATH_HOOK_VA: ng.PATH_HOOK_ORIGINAL,
        }
        | ng.ANCHORS
    )


def pickup_stuff_enter_image() -> bytearray:
    """A stand-in carrying `PickupStuffUpdate`'s move order and the entries of the two AI orders
    the cave chooses between.

    Sparse because the module sits at `0x00895700`, `aiMoveToObject` at `0x007549D7` and `aiEnter`
    at `0x00770EDE`.
    """
    return _sparse_image({pse.HOOK_VA: pse.HOOK_ORIGINAL, **pse.ANCHORS})


def castle_unpack_buttons_image() -> bytearray:
    """A stand-in carrying the control bar's `BASE_BUILD` test, the helpers the cave calls, and the
    `CastleBehavior` sites that fix what the state it reads means.

    Sparse because those span the image: the bar sits at `0x0071EE67`, its under-construction
    update at `0x00944EBB`, the castle's update and `onStructureBuilt` near `0x0079A000`, and the
    two module names and the update vtable in `.rdata`.
    """
    return _sparse_image({cubtn.HOOK_VA: cubtn.HOOK_ORIGINAL, **cubtn.ANCHORS})


def evacuate_contained_heroes_image() -> bytearray:
    """A stand-in carrying the exit-all loop body the cave jumps back into, and the two wrapper
    `call`s that prove it is the loop `EVACUATE` reaches."""
    return _sparse_image(
        {
            ad.CONTAIN_EXIT_ALL_LOOP: ad.CONTAIN_EXIT_ALL_LOOP_BYTES,
            **{
                site: call_rel32(site, ad.CONTAIN_EXIT_ALL_PASSENGERS)
                for site in ad.CONTAIN_EXIT_ALL_WRAPPER_CALLS
            },
        }
    )


def texture_any_extension_image() -> bytearray:
    """A stand-in carrying the texture getter's head, the asset-cache lookup the wrapper calls and
    the `.tga` literal it pushes."""
    return _sparse_image(tae.ANCHORS)


def model_condition_images_image() -> bytearray:
    """A stand-in carrying the two UI resolver sites and both `setModelState` hooks the patch
    repoints, and the field rows, `m_curState` stores, vtable slots and helpers its cave reads.

    Sparse because those span the image: `W3DHordeModelDraw` near `0x0047A000`, `W3DModelDraw` near
    `0x004C4000`, the resolvers near `0x0073D000`, and the field rows and vtables in `.rdata`.
    """
    return _sparse_image({va: stock for va, (stock, _) in mci.HOOKS.items()} | mci.ANCHORS)


def mount_health_ratio_image() -> bytearray:
    """A stand-in carrying the mount swap's and the dismount swap's health hand-over, each as the
    full stock sequence the cave's register contract is read from."""
    return _sparse_image(
        {
            ad.TOGGLE_MOUNTED_MOUNT_HEALTH_COPY: ad.TOGGLE_MOUNTED_HEALTH_COPY_SEQUENCE,
            ad.TOGGLE_MOUNTED_DISMOUNT_HEALTH_COPY: ad.TOGGLE_MOUNTED_HEALTH_COPY_SEQUENCE,
        }
    )


def repair_damage_cancel_image() -> bytearray:
    """A stand-in carrying `GettingBuiltBehavior::update`'s recent-damage probe, the damage cancel
    whose `SpawnTimer` gate the patch erases, the `stopRepair` call it hooks, and the worker
    manager's dismissal the cave repeats."""
    return _sparse_image(
        {
            ad.GETTING_BUILT_RECENT_DAMAGE_PROBE: ad.GETTING_BUILT_RECENT_DAMAGE_PROBE_BYTES,
            ad.GETTING_BUILT_DAMAGE_CANCEL: ad.GETTING_BUILT_DAMAGE_CANCEL_BYTES,
            ad.GETTING_BUILT_CANCEL_STOP: ad.GETTING_BUILT_CANCEL_STOP_BYTES,
            ad.GETTING_BUILT_DISMISS_WORKER: ad.GETTING_BUILT_DISMISS_WORKER_BYTES,
        }
    )


def multi_execute_cooldown_image() -> bytearray:
    """A stand-in carrying the availability evaluator's and `isReady`'s entries, the control bar's
    two availability calls, and the `doCommand` special-power gate holding the two `isReady`
    calls the patch redirects."""
    return _sparse_image(
        {**mxc.ANCHORS, **mxc.AVAILABILITY_SITES, **mxc.READY_SITES, **mxc.USABLE_SITES}
    )


def special_power_object_cap_image() -> bytearray:
    """A stand-in carrying the two hook windows and every routine, exit and instruction the
    `special-power-object-cap` cave relies on."""
    return _sparse_image({**spoc.ANCHORS, **{va: stock for va, (stock, _r) in spoc.HOOKS.items()}})


def drain_life_fix_image() -> bytearray:
    """A stand-in carrying the routines the drain cave calls, the stock drain it makes
    unreachable, and the eight windows the patch rewrites."""
    return _sparse_image({**dlf.ANCHORS, **dlf.STOCK_WINDOWS})


def upgrade_complete_skip_unnamed_image() -> bytearray:
    """A stand-in carrying the notice block's format-key push, the hooked message call and the
    string destructor the cave calls."""
    return _sparse_image(
        {**ucsu.ANCHORS, ad.UPGRADE_COMPLETE_MESSAGE: ad.UPGRADE_COMPLETE_MESSAGE_BYTES}
    )


def horde_self_experience_image() -> bytearray:
    """A stand-in carrying the kill scorer's horde branch around the hooked experience call."""
    return _sparse_image(
        {
            **hsx.ANCHORS,
            ad.KILL_SCORE_HORDE_EXPERIENCE_CALL: ad.KILL_SCORE_HORDE_EXPERIENCE_CALL_BYTES,
        }
    )


def kill_count_tooltip_image() -> bytearray:
    """A stand-in carrying the kill scorer's increments, the tooltip's battles-fought line, its
    append helper, the string destructor and the hooked description release."""
    return _sparse_image(
        {
            **kct.ANCHORS,
            ad.OBJECT_TOOLTIP_DESCRIPTION_RELEASE: ad.OBJECT_TOOLTIP_DESCRIPTION_RELEASE_BYTES,
        }
    )


def better_hud_toggle_image() -> bytearray:
    """A stand-in carrying the seven windows the patch rewrites and the anchors around them: the
    meta translator's key stores and matched tail, the entries of the routines the cave reaches,
    and the `GameLogic+0x99` reads ahead of both occlusion gates."""
    return _sparse_image({**bht.ANCHORS, **{va: stock for va, stock, _ in bht.HOOKS.values()}})


def replacement_transfer_image() -> bytearray:
    """A stand-in carrying the bit-string parser the shim calls, both modules' stock field tables
    and the six windows the patch rewrites: two table pushes, two constructor stores and the two
    replacement sites."""
    return _sparse_image(
        {
            **rpx.ANCHORS,
            ad.REPLACE_SELF_FIELD_TABLE: ad.REPLACE_SELF_FIELD_TABLE_STOCK,
            ad.SUMMON_REPLACEMENT_FIELD_TABLE: ad.SUMMON_REPLACEMENT_FIELD_TABLE_STOCK,
            ad.REPLACE_SELF_FIELD_TABLE_PUSH: ad.REPLACE_SELF_FIELD_TABLE_PUSH_BYTES,
            ad.REPLACE_SELF_MODULE_DATA_LIST_INIT: ad.REPLACE_SELF_MODULE_DATA_LIST_INIT_BYTES,
            ad.REPLACE_SELF_NAME_COPY: ad.REPLACE_SELF_NAME_COPY_BYTES,
            ad.SUMMON_REPLACEMENT_FIELD_TABLE_PUSH: ad.SUMMON_REPLACEMENT_FIELD_TABLE_PUSH_BYTES,
            ad.SUMMON_REPLACEMENT_DEFAULT_STORES: ad.SUMMON_REPLACEMENT_DEFAULT_STORES_BYTES,
            ad.SUMMON_REPLACEMENT_XP_RESTORE: ad.SUMMON_REPLACEMENT_XP_RESTORE_BYTES,
        }
    )


def replace_self_rubble_image() -> bytearray:
    """A stand-in carrying the clearing loop whose predicate `call` is hooked, the predicate the
    cave falls through to, and the two call sites and prologues that make its frame walk sound."""
    return _sparse_image(dict(rsr.ANCHORS))


def revive_object_binding_image() -> bytearray:
    """A stand-in carrying the three hooked sites and every address the cave jumps to or calls.

    Sparse because they span the image: `canMakeUnit` near `0x00795000`, the ControlBar's revive
    populate near `0x00944000`, and the ledger, button and player helpers between them.
    """
    return _sparse_image(
        {**{va: stock for va, (stock, _label) in rob.HOOKS.items()}, **rob.ANCHORS}
    )


def radar_structure_discs_image() -> bytearray:
    """A stand-in carrying the blip painter's KindOf test and circle span loop, both hooked, and
    the three engine routines the caves and the replaced row routine call into, so the caves can
    be emulated against the engine's own bytes."""
    return _sparse_image(
        {
            ad.RADAR_BLIP_KINDOF_SEQUENCE: ad.RADAR_BLIP_KINDOF_SEQUENCE_BYTES,
            ad.RADAR_CIRCLE_SPAN_LOOP: ad.RADAR_CIRCLE_SPAN_LOOP_BYTES,
            ad.RADAR_CIRCLE_RADIUS: ad.RADAR_CIRCLE_RADIUS_BYTES,
            ad.RADAR_PLOT_SPAN_ENDS: ad.RADAR_PLOT_SPAN_ENDS_BYTES,
            ad.RADAR_PIXEL_IN_BOUNDS: ad.RADAR_PIXEL_IN_BOUNDS_BYTES,
            ad.OBJECT_GET_RADAR_PRIORITY: ad.OBJECT_GET_RADAR_PRIORITY_BYTES,
        }
    )


def mount_swap_eject_image() -> bytearray:
    """A stand-in carrying the mount toggle's retire in full, `OpenContain::getContain`, and the
    eject arm of `OpenContain::onDie` the cave's slots are read from."""
    return _sparse_image(
        {
            ad.TOGGLE_MOUNTED_RETIRE: ad.TOGGLE_MOUNTED_RETIRE_BYTES,
            ad.OPEN_CONTAIN_GET_CONTAIN: ad.OPEN_CONTAIN_GET_CONTAIN_BYTES,
            ad.OPEN_CONTAIN_ON_DIE_EJECT: ad.OPEN_CONTAIN_ON_DIE_EJECT_BYTES,
        }
    )


def multi_contain_image() -> bytearray:
    """A stand-in carrying every site `multi-contain` rewrites with its stock bytes, and every
    anchor it reads: the two enter states' vtable slots, the enter hint's slaughter test and the
    two contain vtables' answers to it."""
    return _sparse_image(mcon.stock_windows())


#: `SpellRechargeModifierUpgrade`'s three stock field rows as `(name VA, name, parse, offset)`.
SPELL_RECHARGE_FIELD_ROWS = (
    (0x00C5EF1C, "Percentage", 0x008BA26F, 0x138),
    (0x00C06684, "StartsActive", 0x0042E558, 0x144),
    (0x00C6EEFC, "LabelForPalantirString", 0x0042EE5E, 0x148),
)


def spell_recharge_targets_image() -> bytearray:
    """A stand-in carrying `SpellRechargeModifierUpgrade`'s field table and its name strings,
    every site `spell-recharge-targets` rewrites with its stock bytes, and every anchor it reads.

    Sparse: the sites span `newModuleData` at `0x0065xxxx` to the second `startPowerRecharge` at
    `0x0099xxxx`, and the table's strings sit in three different `.rdata` pages."""
    planted: dict[int, bytes] = {
        srt.FIELD_TABLE_VA: b"".join(
            struct.pack("<4I", name_va, parse, 0, offset)
            for name_va, _name, parse, offset in SPELL_RECHARGE_FIELD_ROWS
        ),
        srt.MODULEDATA_SIZE_VA: b"\x68" + struct.pack("<I", srt.STOCK_MODULEDATA_SIZE),
        srt.MODULEDATA_CTOR_CALL_VA: bytes.fromhex("e846a02600"),
        srt.FIELD_TABLE_PUSH_VA: b"\x68" + struct.pack("<I", srt.FIELD_TABLE_VA),
        srt.ON_DELETE_VA: srt.ON_DELETE_STOCK,
        srt.ON_CAPTURE_VA: srt.ON_CAPTURE_STOCK,
        srt.UPGRADE_IMPL_VA: srt.UPGRADE_IMPL_STOCK,
        srt.GATE1_VA: srt.GATE1_STOCK,
        srt.GATE2_VA: srt.GATE2_STOCK,
    }
    for name_va, name, _parse, _offset in SPELL_RECHARGE_FIELD_ROWS:
        planted[name_va] = name.encode("ascii") + b"\x00"
    for va, blob, _what in srt.ANCHORS:
        planted[va] = blob
    return _sparse_image(planted)


def cost_modifier_upgrade_groups_image(extra: dict[int, bytes] | None = None) -> bytearray:
    """A stand-in for the CMU ModuleData table, Player key helpers and Palantir query."""
    names = (
        (0x00BF2B7C, "ObjectFilter", 0x0076392F, 0x138),
        (0x00C5EF1C, "Percentage", 0x008BA26F, 0x13C),
        (0x00C6EF38, "UpgradeDiscount", 0x0042E558, 0x148),
        (0x00C6EF20, "ApplyToTheseUpgrades", 0x0042EED6, 0x150),
        (0x00C06684, "StartsActive", 0x0042E558, 0x149),
        (0x00C6EF14, "Slaughter", 0x0042E558, 0x14A),
        (0x00C6EEFC, "LabelForPalantirString", 0x0042EE5E, 0x14C),
    )
    table = b"".join(
        struct.pack("<4I", va, parser, 0, offset) for va, _name, parser, offset in names
    )
    planted = {
        **{va: name.encode("ascii") + b"\0" for va, name, _parser, _offset in names},
        cmug.COST_MODIFIER_UPGRADE_FIELD_TABLE: table + bytes(cmug.FIELD_ENTRY_SIZE),
        cmug.COST_MODIFIER_UPGRADE_MODULEDATA_SIZE_SITE: (
            cmug.COST_MODIFIER_UPGRADE_MODULEDATA_SIZE_SITE_BYTES
        ),
        cmug.COST_MODIFIER_UPGRADE_MODULEDATA_CTOR_CALL: (
            cmug.COST_MODIFIER_UPGRADE_MODULEDATA_CTOR_CALL_BYTES
        ),
        cmug.COST_MODIFIER_UPGRADE_MODULEDATA_DTOR: (
            cmug.COST_MODIFIER_UPGRADE_MODULEDATA_DTOR_BYTES
        ),
        cmug.COST_MODIFIER_UPGRADE_FIELD_TABLE_REF: (
            cmug.COST_MODIFIER_UPGRADE_FIELD_TABLE_REF_BYTES
        ),
        cmug.PLAYER_ADD_UPGRADE_DISCOUNT_RECORD: cmug.PLAYER_ADD_UPGRADE_DISCOUNT_RECORD_BYTES,
        cmug.PLAYER_REMOVE_UPGRADE_DISCOUNT_RECORD: (
            cmug.PLAYER_REMOVE_UPGRADE_DISCOUNT_RECORD_BYTES
        ),
        cmug.COST_MODIFIER_PALANTIR_UPGRADE_QUERY: (
            cmug.COST_MODIFIER_PALANTIR_UPGRADE_QUERY_BYTES
        ),
        **{va: blob for va, blob, _what in cmug._ANCHORS},
    }
    if extra:
        planted.update(extra)
    return _sparse_image(planted)


def ai_flag_capture_gate_image() -> bytearray:
    """A stand-in carrying the flag picker's ownership test, everything the cave jumps to, and the
    `AIFlagCaptureSquad` vtable slot the patch checks dispatch through.

    Sparse for the usual reason: the picker and its two edges sit in one page of the tactic, the
    constructor's name push is a page below them, and the vtable is three megabytes away in
    `.rdata`. Everything not planted reads as zero, so a hook aimed one instruction to either side
    of the five-byte test would find nothing there.
    """
    slot = ad.AI_FLAG_CAPTURE_SQUAD_VTABLE + ad.AI_FLAG_CAPTURE_SQUAD_UPDATE_SLOT
    return _sparse_image(
        {
            ad.AI_FLAG_CAPTURE_RELATIONSHIP_TEST: ad.AI_FLAG_CAPTURE_RELATIONSHIP_TEST_BYTES,
            slot: struct.pack("<I", ad.AI_FLAG_CAPTURE_SQUAD_UPDATE),
            **afc.ANCHORS,
        }
    )


#: How many `ArmyDefinition` rows the stand-in plants ahead of `HeroBuildOrder`, so that
#: `entries_before` has the same number to count as it does in the real table. Only the row the
#: patch repoints carries real contents; the rest exist to be counted and skipped by name.
_ARMY_DEFINITION_ROWS = 29


def ai_hero_build_delay_image() -> bytearray:
    """A stand-in carrying the AI hero builder's gate site and the `ArmyDefinition` field table
    whose `HeroBuildOrder` row the patch repoints.

    Sparse, and for a reason the other AI stand-ins do not have: the two halves of this patch are
    three megabytes apart - the gate is in the skirmish AI's hero builder, and the table is in
    `.rdata`, reached through two instructions in the block parser a megabyte below it. The row is
    located **by name**, so the table's name strings are planted too, on the page below it.
    """
    table = ad.ARMY_DEFINITION_FIELD_TABLE
    strings_va = table & ~0xFFF
    names = [f"Field{index}" for index in range(_ARMY_DEFINITION_ROWS)] + [ahbd.KEYWORD]

    strings, pointers = bytearray(), []
    for name in names:
        pointers.append(strings_va + len(strings))
        strings += name.encode("ascii") + b"\x00"

    rows = bytearray()
    for index, pointer in enumerate(pointers):
        hero = index == _ARMY_DEFINITION_ROWS
        parse = ad.INI_PARSE_STRING_LIST if hero else ad.INI_PARSE_REAL
        offset = ad.ARMY_DEFINITION_HERO_BUILD_ORDER if hero else index * 4
        rows += struct.pack("<IIII", pointer, parse, 0, offset)
    rows += bytes(16)  # the NULL name the reader walks to

    getter, call = ad.ARMY_DEFINITION_FIELD_TABLE_REFS
    return _sparse_image(
        {
            strings_va: bytes(strings),
            table: bytes(rows),
            getter: b"\xb8" + struct.pack("<I", table),  # mov eax, <table>
            call: b"\x68" + struct.pack("<I", table),  # push <table>
            ad.AI_HERO_NAME_RESOLVED: ad.AI_HERO_NAME_RESOLVED_BYTES,
            **ahbd.ANCHORS,
        }
    )


#: The rows of the stand-in `ArmyDefinition` table `ai_farm_kill_gate_image` plants, `Side` first
#: as in the real one.
ARMY_DEFINITION_STAND_IN_ROWS = ("Side", "PhaseDuration_Rush", "HeroBuildOrder")


#: The rows of the stand-in `ArmyMemberDefinition` table: the real one, whole.
ARMY_MEMBER_DEFINITION_STAND_IN_ROWS = (
    "Unit",
    "PercentageOfArmyPhase1",
    "PercentageOfArmyPhase2",
    "PercentageOfArmyPhase3",
)


def ai_farm_kill_gate_image() -> bytearray:
    """A stand-in carrying everything `ai-farm-kill-gate` rewrites or reads: `AIFarmKillSquad`'s
    vtable, the recruiter's two calls to its object test, the `ArmyMemberDefinition` allocation,
    the anchors, and both field tables for the patch to rebuild.

    The tables end the way the real ones do: with no terminator of their own, the last row running
    straight into pointers that are not names. One such row is planted after each, aimed at bytes
    no keyword could spell, so a rebuild that copied it would be visible.
    """
    army = ad.ARMY_DEFINITION_FIELD_TABLE
    member = ad.ARMY_MEMBER_DEFINITION_FIELD_TABLE
    strings_va = army & ~0xFFF
    strings = bytearray()

    def rows_for(names: tuple[str, ...]) -> bytes:
        rows = bytearray()
        for index, name in enumerate(names):
            rows += struct.pack("<IIII", strings_va + len(strings), ad.INI_PARSE_REAL, 0, index * 4)
            strings.extend(name.encode("ascii") + b"\x00")
        rows += struct.pack("<IIII", strings_va + len(strings), 0x0063F3BF, 0x005B4B9A, 0x0063F3BF)
        strings.extend(b"\x83\xec\x10\x00")
        return bytes(rows)

    army_rows = rows_for(ARMY_DEFINITION_STAND_IN_ROWS)
    member_rows = rows_for(ARMY_MEMBER_DEFINITION_STAND_IN_ROWS)
    assert strings_va + len(strings) <= member, "the names would run into the member table"

    def call(from_va: int, to_va: int) -> bytes:
        return b"\xe8" + struct.pack("<i", to_va - (from_va + 5))

    planted = {
        strings_va: bytes(strings),
        army: army_rows,
        member: member_rows,
        ad.ARMY_MEMBER_DEFINITION_ALLOC: ad.ARMY_MEMBER_DEFINITION_ALLOC_BYTES,
        **afk.ANCHORS,
    }
    for refs, opcodes, table in (
        (ad.ARMY_DEFINITION_FIELD_TABLE_REFS, ad.ARMY_DEFINITION_FIELD_TABLE_REF_OPCODES, army),
        (
            ad.ARMY_MEMBER_DEFINITION_FIELD_TABLE_REFS,
            ad.ARMY_MEMBER_DEFINITION_FIELD_TABLE_REF_OPCODES,
            member,
        ),
    ):
        for ref, opcode in zip(refs, opcodes, strict=True):
            planted[ref] = bytes([opcode]) + struct.pack("<I", table)
    for slot, routine in (
        (ad.AI_FARM_KILL_SQUAD_RUN_GATE_SLOT, ad.AI_FARM_KILL_SQUAD_RUN_GATE),
        (ad.AI_FARM_KILL_SQUAD_RESET_SLOT, ad.AI_FARM_KILL_SQUAD_RESET),
        (ad.AI_FARM_KILL_SQUAD_BUILD_SLOT, ad.AI_FARM_KILL_SQUAD_BUILD),
    ):
        planted[ad.AI_FARM_KILL_SQUAD_VTABLE + slot] = struct.pack("<I", routine)
    for site in ad.AI_TEAM_RECRUIT_ACCEPT_CALLS:
        # The second call's last byte is the first of the next page, so it is planted in two parts.
        blob = call(site, ad.AI_TEAM_RECRUIT_ACCEPT)
        head = min(len(blob), 0x1000 - (site & 0xFFF))
        planted[site] = blob[:head]
        if blob[head:]:
            planted[site + head] = blob[head:]
    return _sparse_image(planted)


def give_upgrade_all_image() -> bytearray:
    """A stand-in carrying the porter's four delivery windows and every anchor the cave reads.

    Sparse: `canGiveTo` and the auto-deliver's filter capture share a page, the trigger's pick is a
    page past them, and the search filter's predicate is 2.4 MB below all three. Everything not
    planted reads as zero, so a hook aimed one instruction to either side - at the `push eax` that
    precedes the trigger's pick, say - would find nothing there.
    """
    return _sparse_image(
        {
            ad.GIVE_UPGRADE_CAN_GIVE: ad.GIVE_UPGRADE_CAN_GIVE_ENTRY,
            ad.GIVE_UPGRADE_TRIGGER_PICK: ad.GIVE_UPGRADE_TRIGGER_PICK_BYTES,
            ad.GIVE_UPGRADE_SEARCH_FILTER_OWNER: ad.GIVE_UPGRADE_SEARCH_FILTER_OWNER_BYTES,
            ad.UPGRADE_FILTER_PREDICATE: ad.UPGRADE_FILTER_PREDICATE_ENTRY,
            **gua.ANCHORS,
        }
    )


def scenario_player_factions_image() -> bytearray:
    """A stand-in carrying the four `call Scenario::isFactionEnabled` sites and every anchor that
    says the local each trampoline reads is a lobby slot index.

    Sparse for the usual reason: the four calls are spread over two pages of the game-setup screen
    and the function they reach is 0.7 MB above them. Everything not planted reads as zero, so a
    call redirected one instruction to either side of where it claims to be would find nothing
    there - which matters more here than usual, because the patch's whole claim is about which
    `ebp` displacement holds a slot, and the anchors are the only thing that can refuse a build
    where it holds something else.
    """
    sites = {va: original for va, original, _ in ad.SCENARIO_FACTION_CALL_SITES}
    return _sparse_image({**sites, **spf.ANCHORS})


def quiet_exit_image() -> bytearray:
    """A stand-in carrying the unhandled-exception filter's `call writeMiniDump`, the one site
    `quiet-exit` rewrites.

    The smallest stand-in here: the patch reads and edits exactly one five-byte call, and its cave
    reads `TheGameEngine` only at crash time, never at apply time - so nothing else has to exist.
    Everything not planted reads as zero, which is what makes the image negative as well: a hook
    aimed one instruction to either side of the call finds nothing there.
    """
    return _sparse_image({ad.WRITE_MINI_DUMP_CALL_FILTER: ad.WRITE_MINI_DUMP_CALL_FILTER_BYTES})


def passive_aura_revive_image() -> bytearray:
    """A stand-in carrying both aura updates and the anchors that identify each of them.

    Sparse, and the pages are what the patch's claim rests on: each update's own body is one page,
    its module constructor and `getModuleName` a page below it, and the update vtables and the
    module-name strings live in `.rdata` almost four megabytes away. Everything not planted reads as
    zero, so a patch aimed one instruction to either side of a dead arm - or at the same bytes in
    some other module's update - finds nothing there.

    `AttributeModifierAuraUpdate`'s sentinel is planted like any other anchor rather than as a
    patch site, because the patch deliberately leaves it stock: it is still the right answer for an
    aura waiting on its `TriggeredBy` upgrade. So are the passive module's construction gate, which
    the cave transcribes, and the two routines that transcription calls.
    """
    return _sparse_image(
        {
            ad.PASSIVE_AREA_EFFECT_DEAD_SLEEP: ad.PASSIVE_AREA_EFFECT_DEAD_SLEEP_BYTES,
            **ad.PASSIVE_AREA_EFFECT_ANCHORS,
            ad.ATTRIBUTE_MODIFIER_AURA_GATES: ad.ATTRIBUTE_MODIFIER_AURA_GATES_BYTES,
            **ad.ATTRIBUTE_MODIFIER_AURA_ANCHORS,
        }
    )


def _stage_site_calls() -> dict[int, bytes]:
    """The `call` at each of the thirty stage sites, which the patch now checks by address.

    The cave keys on the return address, so `STAGE_SITES` is load-bearing data and `apply` refuses
    a build where one of those addresses is not the byte after a call to the constructor. An image
    the patch is applied to therefore has to carry them, or it is testing the refusal rather than
    the patch.
    """
    return {
        site - 5: b"\xe8" + struct.pack("<i", ad.PERF_SCOPE_CTOR - site) for site in psr.STAGE_SITES
    }


def perf_stage_readout_image() -> bytearray:
    """A stand-in carrying the render-scope class, its two D3DPERF wrappers and every stage site.

    Sparse, and deliberately so: the constructor and destructor share a page, the two wrappers sit
    a page below them, and `UpdateShadowMap`'s call sequence is most of half a megabyte away in the
    frame's draw. That last page is the one that matters - it is what says the arguments reach the
    constructor on the stack, which is the whole reason the hook is on the constructor and not on
    the wrapper the name has already been copied for.

    The other twenty-nine sites are planted as bare calls, since what the patch checks of them is
    that they are calls to the constructor.
    """
    return _sparse_image({**_stage_site_calls(), **psr.ANCHORS})


def perf_scope_skip_image() -> bytearray:
    """A stand-in carrying **both** render-scope patches' sites, because the pairing is the point.

    `perf-scope-skip` hooks the constructor's null-name `je` and the tail of the D3DPERF resolve
    half a megabyte away; `perf-stage-readout` hooks the constructor's first six bytes and the
    destructor. The four sites in the scope class tile contiguously from `0x00517690`, which is
    what makes an image carrying all of them the only honest test of "neither reads bytes the
    other writes" - plant them apart and the overlap that would break composition is invisible.
    """
    return _sparse_image({**_stage_site_calls(), **pss.ANCHORS, **psr.ANCHORS})


def accel_module_image() -> bytearray:
    """A stand-in carrying the `Direct3DCreate9` resolve **and** both render-scope patches' sites.

    `accel-module` hooks the resolve ninety bytes before `perf-scope-skip`'s D3DPERF hook, in the
    same function, so the image carries both to make composition checkable rather than assumed.
    """
    return _sparse_image({**_stage_site_calls(), **pss.ANCHORS, **psr.ANCHORS, **accel.ANCHORS})


def contained_horde_respawn_image() -> bytearray:
    """A stand-in carrying `AutoHealBehavior::update` and everything the cave transcribes or calls.

    Sparse, and the spread is the claim: the update's body and its constructor sit in one page, the
    four routines the cave calls are spread over four megabytes below them, and the update vtable
    and the module-name string live in `.rdata` almost four megabytes above. Everything not planted
    reads as zero, so a hook aimed one instruction to either side of the `AffectsContained` arm's
    exit - or at the same five bytes in some other module - finds nothing there.

    The whole stock respawn block is planted even though the patch never jumps to it: it is what
    the cave reproduces, so a build that encoded it differently is a build the cave is not a copy
    of.
    """
    return _sparse_image(
        {
            ad.AUTO_HEAL_CONTAINED_EXIT: ad.AUTO_HEAL_CONTAINED_EXIT_BYTES,
            **ad.AUTO_HEAL_ANCHORS,
        }
    )


def construction_initial_health_image() -> bytearray:
    """A stand-in carrying every site `construction-initial-health` hooks, in its stock form.

    Sparse: the eight sites span 1.4 MB. Everything not planted reads as zero, so a hook aimed one
    instruction to either side of the call it means to displace finds nothing there - which is the
    check that matters here, because four of the eight are byte-identical sequences and only their
    address tells them apart.
    """
    return _sparse_image(
        {
            **ad.CONSTRUCTION_INITIAL_HEALTH_ANCHORS,
            ad.CONSTRUCTION_RAMP_ANCHOR: ad.CONSTRUCTION_RAMP_ANCHOR_BYTES,
            ad.SELF_BUILD_HEAL_ANCHOR: ad.SELF_BUILD_HEAL_ANCHOR_BYTES,
            **ad.CONSTRUCTION_PERCENT_FROM_RATIO_ANCHORS,
        }
    )


def description_timers_image() -> bytearray:
    """A stand-in carrying the tooltip builder's two windows and every routine the cave reaches.

    Sparse for the usual reason: the builder's prologue and its tail are one page apart, and the
    seven engine routines the cave calls or compares against are spread over five megabytes below
    them. Everything not planted reads as zero, so a window aimed one instruction to either side of
    where it claims to be would find nothing there.

    The `RECHARGE_FORMULA_ANCHORS` and `INTERFACE_LAYOUT_ANCHORS` are planted too, even though the
    patch never jumps to them: they are the instructions the cooldown transcription copies and the
    two `isReady` windows that say where each recharge flavour keeps its fields, and a build that
    encoded either differently would be a build whose formula the cave is not reproducing or whose
    interface it is reading at the wrong offsets.
    """
    return _sparse_image(
        {
            ad.DESCRIPTION_BUTTON_CAPTURE: ad.DESCRIPTION_BUTTON_CAPTURE_BYTES,
            ad.DESCRIPTION_TAIL: ad.DESCRIPTION_TAIL_BYTES,
            **dt.ANCHORS,
            **dt.RECHARGE_FORMULA_ANCHORS,
            **dt.INTERFACE_LAYOUT_ANCHORS,
        }
    )


def upgrade_description_image() -> bytearray:
    """A stand-in carrying both of the tooltip builder's status-message cases and the three
    `UnicodeString` methods plus two wide literals the cave reaches.

    Sparse for the usual reason: the two cases sit together in one page, and `operator=`, both
    `concat` forms and the separators are spread over four megabytes below them. Everything not
    planted reads as zero, so a window aimed one instruction to either side of where it claims to
    be would find nothing there - and the two cases are planted adjacently, as they are in the real
    binary, which is what makes "the wrong case" a reachable failure rather than a walk into
    zeroes.
    """
    return _sparse_image(
        {
            ad.DESCRIPTION_PURCHASED_RUN: ad.DESCRIPTION_PURCHASED_RUN_BYTES,
            ad.DESCRIPTION_BLOCKED_RUN: ad.DESCRIPTION_BLOCKED_RUN_BYTES,
            **ud.ANCHORS,
        }
    )


def campaign_select_image() -> bytearray:
    """A stand-in carrying the shell's campaign callback and the three sites the patch reads.

    Sparse for the usual reason: the callback, the start thunk's static bind and
    `AsciiString::set` span most of five megabytes between them and the patch touches four pages
    of it. Everything else reads as zero, so a check that looked one instruction to either side of
    where it claims to would find nothing there.
    """
    return _sparse_image(
        {
            ad.MAIN_MENU_CAMPAIGN_HANDLER: ad.MAIN_MENU_CAMPAIGN_HANDLER_BYTES,
            **cs.ANCHORS,
        }
    )


def battle_school_image() -> bytearray:
    """A stand-in carrying the Battle School handler and every site `battle-school` reads.

    Sparse, and spread wide: the handler and the `CreditsExit` tail it is modelled on share one
    page in the shell, the two registration blocks share another, and the four engine routines the
    cave calls are between one and five megabytes away from them. Everything else reads as zero, so
    a cave calling one instruction to either side of a routine would call into nothing.
    """
    return _sparse_image(
        {
            ad.BATTLE_SCHOOL_HANDLER: ad.BATTLE_SCHOOL_HANDLER_BYTES,
            ad.SCRIPT_IS_DUE_CALL: ad.SCRIPT_IS_DUE_CALL_BYTES,
            **bs.ANCHORS,
        }
    )


def hero_army_carryover_image() -> bytearray:
    """A stand-in carrying the four sites `hero-army-carryover` touches.

    Sparse, and spread over three modules: the `ArmyEntry` sub-table lives in `.rdata`, its parse
    call and the table's `push` are a megabyte away in the living-world INI code, and the two
    battle hooks are another two megabytes below that in `GameLogic`'s living-world bridge.
    Everything else is zero, so a hook aimed one instruction to either side finds no call.
    """
    return _sparse_image(
        {
            ad.ARMY_ENTRY_DEFAULT_TABLE: ad.ARMY_ENTRY_DEFAULT_TABLE_BYTES,
            ad.ARMY_ENTRY_DEFAULT_TABLE_PUSH: ad.ARMY_ENTRY_DEFAULT_TABLE_PUSH_BYTES,
            ad.ARMY_ENTRY_PARSE_FIELDS_CALL: ad.ARMY_ENTRY_PARSE_FIELDS_CALL_BYTES,
            ad.LIVING_WORLD_BATTLE_SETUP_CALL: ad.LIVING_WORLD_BATTLE_SETUP_CALL_BYTES,
            ad.LIVING_WORLD_BATTLE_HARVEST_CALL: ad.LIVING_WORLD_BATTLE_HARVEST_CALL_BYTES,
        }
    )


def campaign_army_verbs_image() -> bytearray:
    """A stand-in carrying the two field tables and the seven sites `campaign-army-verbs` rewrites.

    Sparse: the tables live in `.rdata` and the hooks are spread over the `SpawnArmy` parser, the
    act runner's second and third passes and the runner itself. Everything else reads as zero, so
    a patch that relocated the wrong bytes would copy nothing recognisable.
    """
    return _sparse_image(
        {
            ad.ACT_VERB_TABLE: ad.ACT_VERB_TABLE_BYTES,
            ad.ACT_VERB_TABLE_PUSH_SITE: ad.ACT_VERB_TABLE_PUSH_SITE_BYTES,
            ad.ACT_RUN_PASS9_CALL: ad.ACT_RUN_PASS9_CALL_BYTES,
            ad.SPAWN_ARMY_FIELD_TABLE: ad.SPAWN_ARMY_FIELD_TABLE_BYTES,
            ad.ACT_SPAWN_ARMY_TABLE_PUSH_SITE: ad.ACT_SPAWN_ARMY_TABLE_PUSH_SITE_BYTES,
            ad.ACT_SPAWN_ARMY_PARSE_FIELDS_CALL: ad.ACT_SPAWN_ARMY_PARSE_FIELDS_CALL_BYTES,
            ad.ACT_SPAWN_ARMY_AT_POSITION_CALL: ad.ACT_SPAWN_ARMY_AT_POSITION_CALL_BYTES,
            ad.ACT_FORCE_BATTLE_REGION_CALL: ad.ACT_FORCE_BATTLE_REGION_CALL_BYTES,
            ad.ACT_FORCE_BATTLE_POSITION_CALL: ad.ACT_FORCE_BATTLE_POSITION_CALL_BYTES,
        }
    )


def hero_bar_slots_image() -> bytearray:
    """A stand-in carrying every site `hero-bar-slots` rewrites, in its stock 16-slot form.

    Driven off the patch's own tables, so what it exercises is the arithmetic and the
    apply/verify/detect machinery rather than the addresses - which a stand-in restating them
    could only ever confirm against itself. The addresses are derived in
    `docs/hero-bar-slots.md` and checked against the real binary by `TestInstalledBinary`.
    """
    planted: dict[int, bytes] = {
        hbs.CLASS_SIZE_SITE: hbs.CLASS_SIZE_OPCODE + struct.pack("<I", hbs.STOCK_CLASS_SIZE)
    }
    for count_site in hbs.COUNT_SITES:
        planted[count_site.va] = count_site.encode(hbs.STOCK_SLOTS)
    for field_site in hbs.FIELD_SITES:
        planted[field_site.va] = bytes.fromhex(field_site.original)
    return _sparse_image(planted)


#: Where the `infantry-lighting` stand-in parks the kindof name strings: a page in the same region
#: as the table that points at them, and one nothing else in that image uses.
KINDOF_STRINGS_VA = 0x00DA4000

#: The stock kindof names in mask bits 8..15 - the lane `infantry-lighting` can name. Test data
#: rather than patch data, deliberately: the patch resolves names through the image's *own* table
#: and hardcodes none of them, so a stand-in has to carry the real ones for a name to resolve at
#: all - and the check that `HERO` (bit 90) is refused needs a table where 90 really is `HERO`,
#: which :data:`kind_of.TABLE_FINGERPRINT` already supplies.
INFANTRY_LIGHTING_LANE = {
    8: "INFANTRY",
    9: "CAVALRY",
    10: "MONSTER",
    11: "MACHINE",
    12: "AIRCRAFT",
    13: "HUGE_VEHICLE",
    14: "DOZER",
    15: "SWARM_DOZER",
}


def infantry_lighting_image() -> bytearray:
    """A stand-in carrying both lighting gates in their stock form, plus the whole kindof name
    table the patch resolves names against.

    Sparse for the usual reason: the two gates, the render loop that reads the flag back and the
    kindof table are spread over most of ten megabytes, and the patch touches a dozen pages of it.
    Everything not planted reads as zero, so a gate aimed one instruction to either side of where
    it claims to be would find nothing there.

    The table is planted one pointer at a time rather than as one blob because it crosses a page
    boundary, which `_sparse_image` refuses per write.
    """
    planted: dict[int, bytes] = {}

    strings_va = KINDOF_STRINGS_VA
    for index in range(ko.STOCK_KIND_COUNT):
        name = INFANTRY_LIGHTING_LANE.get(index, stock_kindof_name(index))
        blob = name.encode("ascii") + b"\x00"
        if (strings_va & 0xFFF) + len(blob) > 0x1000:  # never let one name straddle a page
            strings_va = (strings_va & ~0xFFF) + 0x1000
        planted[strings_va] = blob
        planted[ko.NAME_TABLE_VA + index * 4] = struct.pack("<I", strings_va)
        strings_va += len(blob)
    planted[ko.NAME_TABLE_VA + ko.STOCK_KIND_COUNT * 4] = struct.pack("<I", 0)  # the terminator

    for va in ko.TABLE_REF_VAS:
        planted[va] = struct.pack("<I", ko.NAME_TABLE_VA)
    for va, prefix in ko.COUNT_SITES:
        planted[va] = prefix + struct.pack("<I", ko.STOCK_KIND_COUNT)

    planted.update(il.FINGERPRINT)
    for site in il.SITES:
        planted[site.va] = site.stock
    return _sparse_image(planted)


def standalone_launcher_image() -> bytearray:
    """A stand-in for `lotrbfme2ep1.exe` carrying the token site in its stock form plus every
    site `standalone-launcher` reads.

    Sparse for the usual reason: the key derivation, the Blowfish schedule, the `gi.dat` accessor
    and `strcpy` are spread over 0x45000 bytes and the patch touches four pages of it. The clamp
    anchor sits immediately *before* the site, so a patch that started one instruction early would
    collide with real bytes here rather than with zeroes.
    """
    return _sparse_image({sl.TOKEN_SITE: sl.TOKEN_SITE_STOCK, **sl.ANCHORS})


def instance_guard_image(patch: mi._MutexGuardPatch) -> bytearray:
    """A stand-in for whichever binary ``patch`` targets, carrying its fingerprint sites and its
    guards in their stock, unpatched form.

    Driving it off the patch's own tables rather than a second hardcoded copy of the addresses is
    deliberate: what these tests check is the apply/verify machinery and the shape of the edit, and
    a stand-in that restated the VAs would only ever agree with itself. The bytes themselves are
    checked against the real binaries in `docs/multi-instance.md`.
    """
    planted = dict(patch.fingerprint)
    for guard in patch.guards:
        planted[guard.va] = guard.stock
    return _sparse_image(planted)


#: Where the `production-split` stand-in parks the modifier-type name strings. Any mapped address
#: works - the patch reaches them through the table's own pointers - so this is simply a page
#: nothing else in that image uses.
MODIFIER_STRINGS_VA = 0x00DA4800


def stock_modifier_name(index: int) -> str:
    """The name the synthetic modifier-type table carries at ``index``: the real one where the
    patch fingerprints it, an index-derived placeholder everywhere else."""
    return ps.TABLE_FINGERPRINT.get(index, f"MODTYPE_{index}")


#: Where `binary_attest_image` plants what the loader reads: the entry point, the import
#: descriptors and their two address tables (back to back, so they merge), the load config and the
#: security cookie it names. The stock build's own addresses, to keep the stand-in recognisable.
ATTEST_ENTRY_VA = 0x00A3D082
ATTEST_IMPORTS_VA = 0x00EC6000
ATTEST_IAT_VA = 0x00BD0000
ATTEST_LOAD_CONFIG_VA = 0x00D0C548
ATTEST_COOKIE_VA = 0x00DBDB40


def binary_attest_image() -> bytearray:
    """A stand-in carrying the sites `binary-attest` and its hook-slot users read, an entry point,
    two imports and a load config with a security cookie.

    Sparse: the patch hashes whatever sections the image has, so the property under test - one
    changed byte anywhere moves the value, the loader's ranges do not - holds for a few pages as
    well as for the whole binary, and the live probe test covers the real one.
    """
    planted = {
        ad.LOGIC_CRC_EMIT: ad.LOGIC_CRC_EMIT_BYTES,
        ad.LOGIC_CRC_SHROUD_XFER: ad.LOGIC_CRC_SHROUD_XFER_BYTES,
        ad.NETWORK_VTABLE + ad.NETWORK_SEND_CHAT_SLOT: struct.pack("<I", ad.NETWORK_SEND_CHAT),
        ad.UNICODE_STRING_FROM_WIDE: bytes.fromhex("56578b7c240c"),
        ad.PROCESS_CHAT_TEXT: ad.PROCESS_CHAT_TEXT_BYTES,
        ATTEST_ENTRY_VA: bytes.fromhex("e8d1640000"),
        # Two descriptors (OriginalFirstThunk, TimeDateStamp, ForwarderChain, Name, FirstThunk)
        # and the terminator. The names are never read, only tested for zero.
        ATTEST_IMPORTS_VA: struct.pack(
            "<5I5I5I",
            *(0, 0, 0, 0x10, ATTEST_IAT_VA - IMAGE_BASE),
            *(0, 0, 0, 0x20, ATTEST_IAT_VA + 0xC - IMAGE_BASE),
            *(0, 0, 0, 0, 0),
        ),
        ATTEST_IAT_VA: struct.pack("<IIIIII", 0x100, 0x200, 0, 0x300, 0, 0),
        ATTEST_LOAD_CONFIG_VA: struct.pack("<I", 0x48)
        + bytes(0x38)
        + struct.pack("<I", ATTEST_COOKIE_VA)
        + bytes(8),
        ATTEST_COOKIE_VA: struct.pack("<I", 0xBB40E64E),
    }
    # Filler in the last 256 bytes of every page, so a fold over it is a real mixing test -
    # FNV-1a's `xor` is a no-op on zeros and would hide a swapped operand.
    assert all((va & 0xFFF) + len(blob) <= 0xF00 for va, blob in planted.items())
    image = _sparse_image(planted)
    e_lfanew = struct.unpack_from("<I", image, 0x3C)[0]
    opt = e_lfanew + 24
    struct.pack_into("<I", image, opt + 16, ATTEST_ENTRY_VA - IMAGE_BASE)
    struct.pack_into("<II", image, opt + 96 + 8 * 1, ATTEST_IMPORTS_VA - IMAGE_BASE, 0x3C)
    struct.pack_into("<II", image, opt + 96 + 8 * 10, ATTEST_LOAD_CONFIG_VA - IMAGE_BASE, 0x48)
    count = struct.unpack_from("<H", image, e_lfanew + 6)[0]
    for index in range(count):
        header = opt + 0xE0 + index * 40
        raw_offset = struct.unpack_from("<I", image, header + 20)[0]
        for at in range(raw_offset + 0xF00, raw_offset + 0x1000, 4):
            struct.pack_into("<I", image, at, (at * 2654435761) & 0xFFFFFFFF)
    return image


#: Where the `lifetime-fields` stand-in parks the five field-name strings: a page in the
#: same region as the table that points at them, and one nothing else in that image uses.
LIFETIME_STRINGS_VA = 0x00C32800


def lifetime_fields_image() -> bytearray:
    """A stand-in carrying every site `lifetime-fields` reads or rewrites.

    Sparse for the usual reason: the module's three functions, its factory thunk, the two mask
    predicates, the sleepy-update driver, the client's timer widget and the mount toggle's swap and
    retire are spread over most of five megabytes and the patch touches a dozen pages of it.
    Everything not planted reads as zero, so a hook aimed one instruction to either side of where
    it claims to be would find nothing there.

    The field table is built here from the patch's own `STOCK_FIELDS` rather than pasted as a hex
    blob, because what the table has to survive is being *copied* - the test that matters is that
    the five rows come out of the cave unchanged, and a blob would only ever agree with itself.
    """
    strings = bytearray()
    rows = bytearray()
    for name, offset in ad.LIFETIME_STOCK_FIELDS:
        name_va = LIFETIME_STRINGS_VA + len(strings)
        strings += name.encode("ascii") + b"\x00"
        # `parse` and `userData` are not read by the patch (the rows are copied verbatim), so a
        # recognisable filler stands in for everything but the offset the fingerprint checks.
        rows += struct.pack("<IIII", name_va, 0x00730000 + offset, 0, offset)
    rows += bytes(16)  # the terminator the patch requires before it will copy anything

    return _sparse_image(
        {
            **ad.LIFETIME_ANCHORS,
            ad.LIFETIME_ALLOC: ad.LIFETIME_ALLOC_BYTES,
            ad.LIFETIME_ARM: ad.LIFETIME_ARM_BYTES,
            ad.LIFETIME_UPDATE: ad.LIFETIME_UPDATE_BYTES,
            ad.LIFETIME_EXPIRE: ad.LIFETIME_EXPIRE_BYTES,
            ad.LIFETIME_LATCH_DEFAULT: ad.LIFETIME_LATCH_DEFAULT_BYTES,
            # `buildFieldParse`, whose one imm32 is the table's only reference in the image
            0x007A7DFA: bytes.fromhex("8b4c24046a00")
            + b"\x68"
            + struct.pack("<I", ad.LIFETIME_FIELD_TABLE)
            + bytes.fromhex("e8cd3ac8ffc3"),
            ad.LIFETIME_FIELD_TABLE: bytes(rows),
            LIFETIME_STRINGS_VA: bytes(strings),
        }
    )


def production_death_no_refund_image() -> bytearray:
    """A stand-in carrying the `onDie` vtable slot, the stock thunk it names, the slot-16 routine
    and cancel-all the thunk reaches, and both refund runs the patch hooks."""
    return _sparse_image(
        {
            **pdnr.ANCHORS,
            ad.PRODUCTION_ON_DIE_SLOT: struct.pack("<I", ad.PRODUCTION_ON_DIE),
            ad.PRODUCTION_CANCEL_UPGRADE_REFUND: ad.PRODUCTION_CANCEL_UPGRADE_REFUND_BYTES,
            ad.PRODUCTION_CANCEL_UNIT_REFUND: ad.PRODUCTION_CANCEL_UNIT_REFUND_BYTES,
        }
    )


def production_split_image() -> bytearray:
    """A stand-in carrying every site `production-split` reads or rewrites, plus the
    modifier-type name table and the strings its pointers reach.

    Sparse for the usual reason: the eight modifier sites, the name walk and the two callees are
    spread over most of a megabyte and the patch touches a dozen pages of it. The AI windows are
    planted whether or not the test hooks them, so the opt-in and the default run against the
    same image.

    The table is built here rather than copied as a hex blob so that the placeholder names differ
    from the four the patch fingerprints - a check that read the wrong index would find
    ``MODTYPE_13`` where it expected ``PRODUCTION``.
    """
    strings = bytearray()
    pointers = []
    for index in range(ps.STOCK_TYPE_COUNT):
        pointers.append(MODIFIER_STRINGS_VA + len(strings))
        strings += stock_modifier_name(index).encode("ascii") + b"\x00"
    return _sparse_image(
        {
            **ps.ANCHORS,
            **ps.AI_ANCHORS,
            MODIFIER_STRINGS_VA: bytes(strings),
            ps.TYPE_TABLE_VA: struct.pack(f"<{len(pointers) + 1}I", *pointers, 0),
        }
    )


def _modifier_table_bytes() -> tuple[bytes, bytes]:
    """``(the name strings, the pointer table)`` for a stock modifier-type table.

    Built here rather than copied as a hex blob so that the placeholder names differ from the four
    the patches fingerprint - a check that read the wrong index would find ``MODTYPE_13`` where it
    expected ``PRODUCTION``."""
    strings = bytearray()
    pointers = []
    for index in range(ps.STOCK_TYPE_COUNT):
        pointers.append(MODIFIER_STRINGS_VA + len(strings))
        strings += stock_modifier_name(index).encode("ascii") + b"\x00"
    return bytes(strings), struct.pack(f"<{len(pointers) + 1}I", *pointers, 0)


def healing_received_image() -> bytearray:
    """A stand-in carrying every site `healing-received` reads or rewrites, plus the
    modifier-type name table and the strings its pointers reach.

    Sparse for the usual reason: `ActiveBody::attemptHealing`, `Object::attemptHealing`, the name
    walk and the two query thunks are spread over more than two megabytes and the patch touches
    five bytes of it. Everything not planted reads as zero, so a hook aimed one instruction to
    either side of where it claims to be would find nothing there.
    """
    strings, table = _modifier_table_bytes()
    return _sparse_image(
        {
            **hr.ANCHORS,
            MODIFIER_STRINGS_VA: strings,
            hr.modifier_types.NAME_TABLE_VA: table,
        }
    )


def experience_award_image() -> bytearray:
    """A stand-in carrying every site `experience-award` reads or rewrites, plus the
    modifier-type name table and the strings its pointers reach.

    Sparse for the usual reason: `getExperienceValue`, its two callers, the name walk and the two
    query thunks are spread over more than a megabyte and the patch touches ten bytes of it.
    `healing-received`'s windows are planted too, so the pair can be applied to one image.
    """
    strings, table = _modifier_table_bytes()
    return _sparse_image(
        {
            **xa.ANCHORS,
            **hr.ANCHORS,
            MODIFIER_STRINGS_VA: strings,
            xa.modifier_types.NAME_TABLE_VA: table,
        }
    )


def modifier_type_image() -> bytearray:
    """A stand-in carrying every site **both** modifier-type-appending patches read or rewrite.

    `production-split` and `healing-received` share one name table and have to compose in either
    order, which needs an image where both can actually be applied - neither patch's own stand-in
    carries the other's hook windows.
    """
    strings, table = _modifier_table_bytes()
    return _sparse_image(
        {
            **ps.ANCHORS,
            **ps.AI_ANCHORS,
            **hr.ANCHORS,
            MODIFIER_STRINGS_VA: strings,
            ps.TYPE_TABLE_VA: table,
        }
    )


def recharge_rescale_image() -> bytearray:
    """A stand-in carrying every site `recharge-rescale` reads or rewrites.

    Sparse for the usual reason: the hooked frame gate in `GameLogic::update`, both
    `startPowerRecharge` implementations, the three readers that pin the interface layout and the
    six callees the cave calls are spread over most of four megabytes, and the patch touches a
    dozen pages of it. Everything not planted reads as zero, so a hook aimed one instruction to
    either side of where it claims to be would find nothing there.

    Driven straight off the patch's own anchor table, because that table *is* what the patch reads:
    a second hardcoded copy here could only ever agree with it. Whether those addresses hold those
    bytes in the real build is what `TestInstalledBinary` answers.
    """
    return _sparse_image({**rr.ANCHORS, rr.DISCOUNT_FOLD_VA: rr.DISCOUNT_FOLD_STOCK})


#: Where the `trigger-recharge-list` stand-in parks the 35 field-name strings: a page below the
#: table that points at them, and one nothing else in that image uses.
TRIGGER_RECHARGE_STRINGS_VA = 0x00C63000

#: `SpecialAbilityUpdate`'s field-parse table as `(name, ModuleData offset)`, in **table order** -
#: which is neither alphabetical nor offset order, and is what makes the patch's index meaningful.
#: Planted in full so that a patch reading the wrong entry finds a real keyword there rather than
#: zeroes, and so `AttributeModifier` - the other `AsciiString` field in the table, holding the
#: same stock parse function - stands where a repoint aimed one entry short would land.
SPECIAL_ABILITY_FIELDS = (
    ("SpecialPowerTemplate", 0x08),
    ("UpdateModuleStartsAttack", 0x0C),
    ("StartsPaused", 0x0D),
    ("InitiateSound", 0x10),
    ("ReEnableAntiCategory", 0x42),
    ("AntiCategory", 0x34),
    ("AntiFX", 0x4C),
    ("AttributeModifier", 0x18),
    ("AttributeModifierRange", 0x1C),
    ("AttributeModifierAffectsSelf", 0x20),
    ("AttributeModifierAffects", 0x24),
    ("AttributeModifierFX", 0x28),
    ("AttributeModifierWeatherBased", 0x2C),
    ("WeatherDuration", 0x30),
    ("RequirementsFilterMPSkirmish", 0x38),
    ("RequirementsFilterStrategic", 0x3C),
    ("TargetEnemy", 0x40),
    ("TargetAllSides", 0x41),
    ("InitiateFX", 0x44),
    ("TriggerFX", 0x48),
    ("SetModelCondition", 0x50),
    ("SetModelConditionTime", 0x54),
    ("GiveLevels", 0x58),
    ("DisableDuringAnimDuration", 0x5C),
    ("IdleWhenStartingPower", 0x5D),
    ("AffectGood", 0x5E),
    ("AffectEvil", 0x5F),
    ("AffectAllies", 0x60),
    ("AvailableAtStart", 0x61),
    ("ChangeWeather", 0x64),
    ("AdjustVictim", 0x68),
    ("OnTriggerRechargeSpecialPower", 0x6C),
    ("BurnDecayModifier", 0x70),
    ("UseDistanceFromCommandCenter", 0x74),
    ("DistanceFromCommandCenter", 0x78),
)


def trigger_recharge_list_image() -> bytearray:
    """A stand-in carrying `SpecialAbilityUpdate`'s field-parse table and the module walk that
    reads the field it repoints.

    Sparse for the usual reason: the table and the walk are three megabytes apart. The table is
    built here from names and offsets rather than pasted as a hex blob, because what the patch
    does to it is find *one* entry among 35 identically shaped ones - a blob would only ever agree
    with itself about which.

    Both `AsciiString` entries carry the real stock parse function, so "repointed the right entry"
    is a check the image can actually fail.
    """
    strings = bytearray()
    rows = bytearray()
    for name, offset in SPECIAL_ABILITY_FIELDS:
        name_va = TRIGGER_RECHARGE_STRINGS_VA + len(strings)
        strings += name.encode("ascii") + b"\x00"
        stock_ascii = name in ("AttributeModifier", trl.FIELD_NAME)
        parse = tl.STOCK_ASCII_STRING_PARSER if stock_ascii else 0x00730000 + offset
        rows += struct.pack("<IIII", name_va, parse, 0, offset)
    rows += bytes(trl.FIELD_ENTRY_SIZE)  # the terminator

    return _sparse_image(
        {
            **{va: blob for va, blob, _what in trl.ANCHORS},
            trl.MATCH_CALL_VA: b"\xe8"
            + struct.pack("<i", trl.ASCII_STRING_COMPARE - (trl.MATCH_CALL_VA + 5)),
            trl.FIELD_TABLE_VA: bytes(rows),
            # `buildFieldParse`, whose one imm32 is the table's only reference in the image
            trl.FIELD_TABLE_REF_VA: b"h" + struct.pack("<I", trl.FIELD_TABLE_VA),
            TRIGGER_RECHARGE_STRINGS_VA: bytes(strings),
        }
    )


#: Where the `upgrade-grant-lists` stand-in parks the eleven field-name strings: a page below the
#: table that points at them, and one nothing else in that image uses.
UPGRADE_LIST_STRINGS_VA = 0x00C6D000

#: `ObjectCreationUpgrade`'s field-parse table as `(name, ModuleData offset)`, in table order.
#: Planted in full so that a patch reading the wrong entry finds a real keyword there rather than
#: zeroes - and in particular so `ThingToSpawn`, the third `AsciiString` in the table and the one
#: this patch must **not** touch, stands right beside the two it does.
OBJECT_CREATION_UPGRADE_FIELDS = (
    ("UpgradeObject", 0x008),
    ("Delay", 0x00C),
    ("RemoveUpgrade", 0x140),
    ("GrantUpgrade", 0x144),
    ("ThingToSpawn", 0x148),
    ("Offset", 0x14C),
    ("Angle", 0x158),
    ("DestroyWhenSold", 0x15C),
    ("DeathAnimAndDuration", 0x160),
    ("FadeInTime", 0x16C),
    ("UseBuildingProduction", 0x170),
)

#: Which of those rows carry the stock `AsciiString` parser in the real build - the three the
#: patch has to tell apart by name.
_UPGRADE_LIST_ASCII_FIELDS = ("RemoveUpgrade", "GrantUpgrade", "ThingToSpawn")


def upgrade_grant_lists_image() -> bytearray:
    """A stand-in carrying `ObjectCreationUpgrade`'s field-parse table and the upgrade step that
    reads the two fields it re-types.

    Sparse for the usual reason: the table, the module's code and the interface search the object
    argument depends on are spread over two and a half megabytes. The table is built here from
    names and offsets rather than pasted as a hex blob, because what the patch does to it is find
    two rows among eleven identically shaped ones.
    """
    strings = bytearray()
    rows = bytearray()
    for name, offset in OBJECT_CREATION_UPGRADE_FIELDS:
        name_va = UPGRADE_LIST_STRINGS_VA + len(strings)
        strings += name.encode("ascii") + b"\x00"
        stock_ascii = name in _UPGRADE_LIST_ASCII_FIELDS
        parse = tl.STOCK_ASCII_STRING_PARSER if stock_ascii else 0x00730000 + offset
        rows += struct.pack("<IIII", name_va, parse, 0, offset)
    rows += bytes(16)  # the terminator

    def call(from_va: int, to_va: int) -> bytes:
        return b"\xe8" + struct.pack("<i", to_va - (from_va + 5))

    return _sparse_image(
        {
            **{va: blob for va, blob, _what in ugl.ANCHORS},
            ugl.GRANT_CALL_VA: call(ugl.GRANT_CALL_VA, ugl.FIND_UPGRADE),
            ugl.REMOVE_CALL_VA: call(ugl.REMOVE_CALL_VA, ugl.FIND_UPGRADE),
            # the stock give and remove, which the patch reads only to point its caves at them
            ugl.GRANT_CALL_VA + 13: call(ugl.GRANT_CALL_VA + 13, ugl.OBJECT_GIVE_UPGRADE),
            ugl.REMOVE_CALL_VA + 13: call(ugl.REMOVE_CALL_VA + 13, ugl.OBJECT_REMOVE_UPGRADE),
            # `buildFieldParse`, whose one imm32 is the table's only reference in the image
            ugl.FIELD_TABLE_REF_VA: b"\x68" + struct.pack("<I", ugl.FIELD_TABLE_VA),
            ugl.FIELD_TABLE_VA: bytes(rows),
            UPGRADE_LIST_STRINGS_VA: bytes(strings),
        }
    )


def worldbuilder_mod_image() -> bytearray:
    """A stand-in for `Worldbuilder.exe` carrying `worldbuilder-mod`'s hook and every anchor.

    The hook window and the INI read it has to precede are planted at their real offsets from one
    another, so a patch that hooked *after* the read - which would arm the mod directory too late
    to override anything - would have to name a different address to pass here.
    """
    planted = {wbm.HOOK_VA: wbm._HOOK_BYTES}
    planted.update(wbm.ANCHORS)
    return _sparse_image(planted)


def mod_load_order_image() -> bytearray:
    """A stand-in carrying `GameEngine::init`'s startup and everything the `.modord` cave calls.

    The two rewritten sites and the ten anchors span `GameEngine::init`, the command-line module,
    the file system, the startup switch table and one dword of `GlobalData`'s vtable - roughly
    8 MB apart end to end - so this is sparse for the same reason the other wide patches'
    stand-ins are. Planting the argument setup and the `add esp, 0x1c` beside the hook is what
    makes the cave's ``[esp+0x18]`` and its `argc`/`argv` frame reads checkable here: a patch that
    read a different stack slot would still apply, but against bytes that no longer say the
    registration takes seven arguments.
    """
    planted = dict(mlo.ANCHORS)
    planted[mlo.GLOBAL_DATA_CALL] = mlo.GLOBAL_DATA_CALL_ORIGINAL
    # The whole mount block, not just the six bytes the jump replaces: the cave is a transcription
    # of it, so the bytes it was transcribed from have to be here to be compared against.
    planted[mlo.MOD_MOUNT_BLOCK] = mlo.MOD_MOUNT_BLOCK_ORIGINAL
    return _sparse_image(planted)


def multi_mod_image() -> bytearray:
    """A stand-in carrying the `-mod` handler's store and the four file-system mod branches.

    `multi-mod` rewrites five windows spread over 2.5 MB, and reads three CRT thunks, a vtable
    slot and a `.rdata` format string on top of that, so this is sparse for the same reason the
    other wide patches' stand-ins are. Each block is planted whole rather than only the five bytes
    the `call` replaces: the patch nop-pads out to the block's length, so the length it believes
    the block has is exactly what has to be checkable here.
    """
    planted = dict(mm.ANCHORS)
    planted.update(mm.SITES)
    return _sparse_image(planted)


def multi_mod_and_mod_load_order_image() -> bytearray:
    """One stand-in carrying both mod patches' sites, for the tests that apply them together.

    They are the only two patches that reach into the same pipeline, and the claim that they
    compose is the one thing neither patch's own tests can establish: each is checked against an
    image that maps only its own sites, so a collision would simply be unmapped. Here both are
    mapped at once, and `MOD_MOUNT_DIRECTORY` - the one window both anchor - is planted from
    `mod-load-order`'s longer reading, of which `multi-mod`'s is a prefix.
    """
    planted = {**mm.ANCHORS, **mm.SITES, **mlo.ANCHORS}
    planted[mlo.GLOBAL_DATA_CALL] = mlo.GLOBAL_DATA_CALL_ORIGINAL
    planted[mlo.MOD_MOUNT_BLOCK] = mlo.MOD_MOUNT_BLOCK_ORIGINAL
    return _sparse_image(planted)


def worldbuilder_object_typeahead_image() -> bytearray:
    """A stand-in for `Worldbuilder.exe` carrying the object picker's dialog resource and map.

    `worldbuilder-object-typeahead` reaches across the whole image - the class's code in `.text`,
    its `AFX_MSGMAP` in `.rdata` and `IDD` 190's template 5 MB further on in `.rsrc` - so this is
    sparse for the same reason the other Worldbuilder stand-ins are. The template is planted whole,
    because the patch rewrites it in place and to the same length: a patch that grew it would have
    to move the resource, and would fail here rather than silently repointing a directory entry.
    """
    planted = dict(wbt.ANCHORS)
    planted[wbt.TEMPLATE_VA] = wbt.STOCK_TEMPLATE
    for va in wbt.MESSAGE_MAP_SITES:
        planted[va] = struct.pack("<BI", 0xB8, wbt._STOCK_MESSAGE_MAP)  # mov eax, <AFX_MSGMAP>
    return _sparse_image(planted)


def smart_rally_image() -> bytearray:
    """A stand-in carrying every site `smart-rally` rewrites, and every window it asserts first.

    Its sites run from `GameLogic::findObjectByID` to the `ExitInterface` vtable in `.rdata`, most
    of eight megabytes apart, so a sparse image maps six pages rather than the whole span. The four
    hooks and the allocation size all live in `ANCHORS`, which is what makes the image negative as
    well as positive: everything not planted reads as zero, so a hook aimed one instruction to
    either side of where the patch says it is finds nothing there.
    """
    return _sparse_image(dict(sr.ANCHORS))


def render_rate_image() -> bytearray:
    """A stand-in carrying every site `render-rate` rewrites, and every window it asserts first.

    Sparse for the usual reason: the particle gate, the sub-frame arithmetic, the two rates in
    `.data` and Edain's latch divisor are spread over nine megabytes, so this maps five pages
    rather than the whole span. Everything the patch touches lives in `ANCHORS`, including the two
    addresses its cave jumps to and the predicate shape it refuses a non-Edain build on - so the
    image is negative as well as positive: an edit aimed one instruction to either side of where
    the patch says it is finds zeroes.
    """
    return _sparse_image(dict(rrate.ANCHORS))


def render_only_frames_image() -> bytearray:
    """A stand-in carrying the physics call and its answer test, the five `DrawableLocoInfo`
    allocations, and the camera rotation's conversions and step - nothing else, so an edit aimed
    one instruction off finds zeroes."""
    return _sparse_image(dict(rof.ANCHORS))


def spell_store_deferral_image() -> bytearray:
    """A stand-in carrying the spell store's two hook windows and the handler code each routine
    rejoins - nothing else, so a hook aimed one instruction off finds zeroes."""
    return _sparse_image(dict(ssd.ANCHORS))


COMMAND_BUTTON_UPGRADE_STRINGS_VA = 0x00C6D000


def commandset_button_upgrade_image() -> bytearray:
    """A stand-in carrying `CommandSetUpgrade`'s one-row field table and every site the button
    overlay rewrites or reads.

    Sparse for the usual reason: the table, the module's two implementations, the `ModuleData`
    constructor and destructor, `Object::getCommandSetString` and `setCommandButton`'s slot guard
    are spread over seven megabytes, so this maps eight pages rather than the whole span.
    Everything not planted reads as zero, which is what makes the image negative as well: a hook
    aimed one instruction to either side of where the patch says it is finds nothing there.

    The one anchor that straddles a page boundary (the destructor's ``lea``, four bytes short of
    `0x00656000`) is planted in two pieces, because `_sparse_image` maps one page per entry.
    """
    name_va = COMMAND_BUTTON_UPGRADE_STRINGS_VA
    rows = struct.pack("<IIII", name_va, tl.STOCK_ASCII_STRING_PARSER, 0, cbu.COMMAND_SET_OFFSET)
    rows += bytes(16)  # the terminator

    def call(from_va: int, to_va: int) -> bytes:
        return b"\xe8" + struct.pack("<i", to_va - (from_va + 5))

    planted: dict[int, bytes] = {
        cbu.FIELD_TABLE_REF_VA: b"\x68" + struct.pack("<I", cbu.FIELD_TABLE_VA),
        cbu.FIELD_TABLE_VA: rows,
        name_va: b"CommandSet\x00",
        cbu.MODULE_DATA_SIZE_VA: b"\x68" + struct.pack("<I", cbu.MODULE_DATA_SIZE),
        cbu.CTOR_ASSIGN_CALL_VA: call(cbu.CTOR_ASSIGN_CALL_VA, cbu.ASCII_STRING_ASSIGN),
        cbu.DTOR_DTOR_CALL_VA: call(cbu.DTOR_DTOR_CALL_VA, tl.ASCII_STRING_DTOR),
        cbu.UPGRADE_IMPL_VA: cbu.UPGRADE_IMPL_BYTES,
        cbu.UNUPGRADE_IMPL_VA: cbu.UNUPGRADE_IMPL_BYTES,
        # the slot guard's immediate, which the cave reads at run time rather than at apply time
        cbu.SET_BUTTON_BOUND_IMM8_VA: bytes([33]),
    }
    for va, blob, _what in cbu.ANCHORS:
        end = (va & ~0xFFF) + 0x1000
        if va + len(blob) <= end:
            planted.setdefault(va, blob)
            continue
        planted.setdefault(va, blob[: end - va])
        planted.setdefault(end, blob[end - va :])
    return _sparse_image(planted)


def deploy_before_attack_image() -> bytearray:
    """A stand-in carrying `DeployStyleAIUpdate`'s command-source test and every anchor around it.

    Sparse for the usual reason: the module's `aiDoCommand`, its `MustDeployToAttack` getter and
    the `READY_TO_MOVE` arm of its `update` sit within two pages of each other and nothing else in
    the image matters. Everything not planted reads as zero, so a hook aimed one instruction to
    either side of the ten-byte branch would find nothing there.
    """
    return _sparse_image({dba.HOOK_VA: dba.HOOK_ORIGINAL, **dba.ANCHORS})


def command_line_skirmish_image() -> bytearray:
    """A stand-in carrying both sites `command-line-skirmish` edits, and every anchor its cave
    branches to.

    Sparse because the two are two megabytes apart: the auto-start's nine-byte tail sits in
    `GameEngine::init` and the progress update it null-guards is in the loading screen, with only
    the two resume points and the two call targets between them mattering. Everything not planted
    reads as zero, so a hook aimed one instruction to either side of either site finds nothing.
    """
    return _sparse_image(
        {
            ad.COMMAND_LINE_SKIRMISH_SETUP: ad.COMMAND_LINE_SKIRMISH_SETUP_BYTES,
            ad.LOADING_SCREEN_PROGRESS: ad.LOADING_SCREEN_PROGRESS_BYTES,
            **cls.ANCHORS,
        }
    )


def interpolation_alpha_image() -> bytearray:
    """A stand-in carrying `GameEngine::recomputeAlpha`, the catch-up escape that is the patch's
    whole premise, and the 1.0f the cave subtracts and clamps against.

    Sparse for the usual reason: the alpha routine and the catch-up loop are in the same page of
    the pacing block but the float constant is 5.7 MB away in `.rdata`. Everything not planted
    reads as zero, which makes the image negative too - a `comiss` against a constant one dword to
    either side would be comparing against 0.0 rather than 1.0, and the anchor refuses it.

    The escape is planted in its **always-runs** form, because that is the build this patch
    corrects. `TestItRefusesAStockCatchUpLoop` re-plants the stock bytes to check the refusal.
    """
    return _sparse_image(
        {
            ad.ALPHA_RECOMPUTE: ad.ALPHA_RECOMPUTE_ENTRY + ad.ALPHA_RECOMPUTE_BODY_BYTES,
            **ia.ANCHORS,
        }
    )


def script_debug_window_image() -> bytearray:
    """A stand-in for `DebugWindowLite.dll`, mapping only the pages `script-debug-window` reads.

    Built at the DLL's own `0x10000000`, and sparse for the usual reason: the append method and
    the two exports that call it sit in one page, while the import-using instructions that
    identify the `GetDlgItem` and `SendMessageA` slots are up to 0xD000 away."""
    return _sparse_image({**sdw.ANCHORS, sdw.HOOK_VA: sdw.HOOK_ORIGINAL}, image_base=0x10000000)


def map_transition_image() -> bytearray:
    """A stand-in carrying both sites `map-transition` takes over, and the two it returns into.

    Sparse: the hooked `GameLogic::update` entry, the script-action jump-table slot that must
    still hold the shared epilogue, the epilogue itself, and the vtable slot the patch checks
    before hooking, and the action-template initializer the script action framework's host takes
    over. The stolen prologue and the instruction the cave returns to are contiguous,
    so they are planted as one blob.
    """
    return _sparse_image(
        {
            **script_actions.GAME_HOST_STOCK,
            mtr.HOOK_VA: mtr.HOOK_ORIGINAL + mtr.ANCHORS[mtr.HOOK_RETURN_VA],
            mtr.TABLE_SLOT_VA: mtr.TABLE_SLOT_STOCK,
            ad.SCRIPT_ACTION_EPILOGUE: mtr.ANCHORS[ad.SCRIPT_ACTION_EPILOGUE],
            ad.GAME_LOGIC_UPDATE_VTABLE_SLOT: struct.pack("<I", mtr.HOOK_VA),
        }
    )


#: Where `map_list_symbols_image` parks the 24 `MapCache` keyword strings the copied field-table
#: rows point at - a page of its own, so a row whose name pointer was rebuilt rather than copied
#: would read as zero rather than as the right string by accident.
MAP_CACHE_STRINGS_VA = 0x00C7E100


def map_list_symbols_image() -> bytearray:
    """A stand-in carrying every site `map-list-symbols` reads or rewrites.

    Sparse for the usual reason: the `MapCache` field table, the block parser that walks it, the
    entry's assignment operator, the lobby's two fill passes and the mapped-image lookup are
    spread over four megabytes and the patch touches five pages of it. Everything not planted
    reads as zero, so a hook aimed one instruction to either side of where it claims to be would
    find nothing there.

    The three code hooks are planted **with the bytes they return into**, contiguously, because
    each one's correctness is partly a claim about where it rejoins: pass 1's per-entry preamble
    is followed by the branch whose flags it must not disturb, pass 1's tail by the pointer bump,
    and pass 2's ladder entry by the two instructions a declined row still needs run.

    The field table is built here from the patch's own `STOCK_FIELDS` rather than pasted as a hex
    blob, because what the table has to survive is being *copied* - the test that matters is that
    the 24 rows come out of the cave unchanged, and a blob would only ever agree with itself.
    """
    strings = bytearray()
    rows = bytearray()
    for name, offset in ad.MAP_CACHE_STOCK_FIELDS:
        name_va = MAP_CACHE_STRINGS_VA + len(strings)
        strings += name.encode("ascii") + bytes(1)
        # `parse` and `userData` are not read by the patch (the rows are copied verbatim), so a
        # recognisable filler stands in for everything but the offset the fingerprint checks.
        rows += struct.pack("<IIII", name_va, 0x0042E000 + offset, 0, offset)
    rows += bytes(16)  # the terminator the patch requires before it will copy anything

    return _sparse_image(
        {
            **ad.MAP_LIST_ANCHORS,
            # the comparator's key delta, with the `and dword [ebp+0xc], 0` it returns into, so a
            # `--sort-by-symbol` hook that displaced one byte too many would overwrite the resume
            ad.MAP_LIST_COMPARE_KEY: ad.MAP_LIST_COMPARE_KEY_BYTES + bytes.fromhex("83650c00"),
            ad.MAP_CACHE_FIELD_TABLE: bytes(rows),
            MAP_CACHE_STRINGS_VA: bytes(strings),
            # the getter, whose imm32 is one of the table's two references
            ad.MAP_CACHE_FIELD_TABLE_GETTER_REF - 1: bytes.fromhex("b8")
            + struct.pack("<I", ad.MAP_CACHE_FIELD_TABLE)
            + bytes.fromhex("c3"),
            # the parse call site: the other reference, the `store` argument between them, and the
            # `call INI_PARSE_FIELDS` the patch redirects
            ad.MAP_CACHE_FIELD_TABLE_PARSE_REF - 1: bytes.fromhex("68")
            + struct.pack("<I", ad.MAP_CACHE_FIELD_TABLE)
            + bytes.fromhex("8d8594fdffff50")
            + ad.MAP_CACHE_PARSE_FIELDS_BYTES,
            ad.MAP_CACHE_ASSIGN_CALL: ad.MAP_CACHE_ASSIGN_CALL_BYTES,
            ad.MAP_LIST_RESOLVE: ad.MAP_LIST_RESOLVE_BYTES,
            # `cmp dword [ebp-0x10], 0` sets the flags the save hook has to carry across itself,
            # and `je` two bytes past the hook is what consumes them
            ad.MAP_LIST_SAVE_KEY - 4: bytes.fromhex("837df000")
            + ad.MAP_LIST_SAVE_KEY_BYTES
            + bytes.fromhex("0f843b010000"),
            ad.MAP_LIST_OFFICIAL_BIT: ad.MAP_LIST_OFFICIAL_BIT_BYTES + bytes.fromhex("83450804"),
            ad.MAP_LIST_ICON_LADDER: ad.MAP_LIST_ICON_LADDER_BYTES + bytes.fromhex("8b4dcc894d08"),
        }
    )


def ranged_stand_off_image() -> bytearray:
    """A stand-in carrying the attack-approach may-stop gate and every site it is read against.

    Sparse for the usual reason: the gate, the `MeleeWeapon` clear that has to keep running after
    it, the two range exits it unblocks and `computePath`'s `call setGoalObject` sit within two
    pages of each other, and the `setGoalObject` stamp that makes the flag one is a megabyte below.
    Everything not planted reads as zero, so a patch aimed one instruction to either side of the
    three-byte `sete` would find nothing there.
    """
    return _sparse_image({rso.MAY_STOP_SETE_VA: rso.STOCK_BYTES, **rso.ANCHORS})


def summon_carryover_image() -> bytearray:
    """A stand-in carrying the harvest's army-id load and every site around it the patch asserts.

    Sparse for the usual reason: the filter chain, the lookup that makes the id a destination and
    the post-battle handler's `push [edi + 0xac]` are two megabytes apart. Everything not planted
    reads as zero, so a hook aimed one instruction to either side of the six-byte load would find
    nothing there.
    """
    return _sparse_image(
        {
            ad.LIVING_WORLD_HARVEST_ARMY_ID_TEST: sc.HOOK_BYTES,
            ad.LIVING_WORLD_BATTLE_HARVEST: bytes.fromhex("b8cd9fb900"),
            **sc.ANCHORS,
        }
    )


#: Where the Create-A-Hero faction stand-in parks its nine stock name strings: a page nothing else
#: in that image uses. The patch reaches them through the table's own pointers, never by address.
WB_SIDE_STRINGS_VA = 0x01E79000


def cah_factions_worldbuilder_image() -> bytearray:
    """A stand-in for `Worldbuilder.exe`, mapping the pages `cah-factions-wb` touches.

    Sparse for the usual reason: the editor's `UsableFactions` parse path, its `getSideIndex` and
    the five inlined `BitFlags<9,FactionType>::test` readers are spread over eleven megabytes.

    The code copy of the table straddles a page boundary in the real binary - it starts at
    `0x02231FEC`, twenty bytes short of the end of its page - so it is planted as two blobs. The
    two pages come out adjacent in the file, which is what lets the table be read as one run.
    """
    stock_vas = []
    strings = bytearray()
    for name in cf.STOCK_SIDES:
        stock_vas.append(WB_SIDE_STRINGS_VA + len(strings))
        strings += name.encode("ascii") + b"\x00"
    table = struct.pack(f"<{len(stock_vas) + 1}I", *stock_vas, 0)

    split = 0x1000 - (cf.WORLDBUILDER_TABLE_VA & 0xFFF)
    planted: dict[int, bytes] = {
        WB_SIDE_STRINGS_VA: bytes(strings),
        cf.WORLDBUILDER_TABLE_VA: table[:split],
        cf.WORLDBUILDER_TABLE_VA + split: table[split:],
        cf.WORLDBUILDER_INI_TABLE_VA: table,
        cf.WORLDBUILDER_DEFAULT_FACTION_USERDATA_VA: struct.pack(
            "<I", cf.WORLDBUILDER_INI_TABLE_VA
        ),
    }
    for va, prefix in cf.WORLDBUILDER_TABLE_REF_SITES:
        planted[va] = prefix + struct.pack("<I", cf.WORLDBUILDER_TABLE_VA)
    for va, prefix in cf.WORLDBUILDER_BOUND_SITES:
        planted[va] = prefix + bytes([len(cf.STOCK_SIDES)])
    terminator_va, terminator_prefix = cf.WORLDBUILDER_TERMINATOR_SITE
    planted[terminator_va] = terminator_prefix + struct.pack("<I", cf.WORLDBUILDER_TERMINATOR_VA)
    return _sparse_image(planted)


def shared_control_on_leave_image() -> bytearray:
    """A stand-in carrying the leave order's transfer arm, the order filter, the client's
    ownership predicate, the `VictoryConditions` vtable slots and the entry of everything the cave
    calls. Sparse because they span five megabytes."""
    return _sparse_image(dict(scl.ANCHORS))


def call_in_reinforcements_image() -> bytearray:
    """A stand-in carrying action 543's jump-table slot, still a stub, the epilogue it dispatches
    to, and the entry of both routines the cave calls. Sparse because they span 1.6 MB."""
    return _sparse_image({**cir.ANCHORS, cir.TABLE_SLOT_VA: cir.TABLE_SLOT_STOCK})
