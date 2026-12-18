# Spell-store upgrade selection

Engine build `2.01.2614.37001`. Addresses are VAs (ImageBase `0x400000`). Implemented by
[`patches/commandbar/spell_store_upgrade.py`](../patches/commandbar/spell_store_upgrade.py).

## INI surface

Add one or more mappings to a `PlayerTemplate` block. Each mapping explicitly names the template
whose players may use it:

```ini
PlayerTemplate FactionGondor
    PurchaseScienceCommandSetUpgrade = FactionGondor Upgrade_SubFactionA GondorSpellStore_SubFactionA
    PurchaseScienceCommandSetUpgrade = FactionGondor Upgrade_SubFactionB GondorSpellStore_SubFactionB
End
```

Each value is exactly three names: `PlayerTemplate Upgrade CommandSet`. The field may repeat. The
template must be named explicitly because the `PlayerTemplate` object handed to a field parser is
temporary on two load paths and does not receive its stable name key until after its fields have
been parsed. The explicit name is converted to that same stable key at parse time. The containing
block does not add a second ownership rule; only the explicit first value controls which players
may use a mapping, so the entries may still be collected in one convenient PlayerTemplate block.

The old two-name form is deliberately no longer accepted: its first token would be interpreted as
a PlayerTemplate and its incomplete row is consumed and ignored. This removes the former global
mapping semantics, under which upgrades inherited from another faction could select a foreign and
unusable SpellStore.

Selection is deterministic:

1. mappings are tested in declaration order;
2. mappings for a different current PlayerTemplate are skipped;
3. the first remaining mapping whose upgrade is complete and whose CommandSet exists wins;
4. declaring the same PlayerTemplate/upgrade pair again replaces its CommandSet without changing
   its priority;
5. no match, an unknown template/upgrade, an out-of-range index, or an unknown CommandSet falls through to
   stock `PurchaseScienceCommandSet` / `PurchaseScienceCommandSetMP` selection.

The table holds 128 distinct PlayerTemplate/upgrade mappings. A line beyond that limit is consumed
and ignored. The SpellStore must be closed and opened to re-run `initializeSpellSlots`; no observer
or cached player state is installed.

## Hook scope

The patch redirects one call only:

```asm
00822ACF  E8 5F CE EF FF  call 0071F933
```

It becomes `call selector` in the appended `.ssupgr` section. The shared function at `0x0071F933`
is not changed and is the selector's tail-call fallback, so every non-SpellStore caller keeps stock
behaviour. The other engine edit is data plumbing: the one `push imm32` that names the
`PlayerTemplate` field table is repointed at a rebuilt table containing the new field.

The call receiver is preserved byte-for-byte into both paths. Existing pySAGE work identifies
`0x0071EFA2` as `CommandSetStore::findCommandSet(const AsciiString *)`; earlier ControlBar-focused
notes named both routines as ControlBar helpers. The class name is less important than the tested
ABI: thiscall receiver in `ecx`, one callee-cleaned argument, `CommandSet *` in `eax`.

## Runtime path

The parser stores the template's `NameKeyType` and two ref-counted `AsciiString`s per row. It does
not resolve the upgrade while INI
files are loading, because the upgrade definition may not have loaded yet. At SpellStore open:

```text
mapping.upgrade name
    -> require mapping.playerTemplate == Player.playerTemplate.nameKey (+0x10)
    -> TheUpgradeCenter::findUpgrade (0x0066F5E5)
    -> UpgradeTemplate::upgradeIndex (+0x38)
    -> reject index >= 36 * 32
    -> Player.completedUpgradeMask[index >> 5] (+0x14C)
       test bit (index & 31)
    -> CommandSetStore::findCommandSet (0x0071EFA2)
```

Before the walk, `Player+0x34` is required to contain a `PlayerTemplate *`. The selector does not
read `PlayerTemplate+0x138/+0x13C` itself: the untouched `0x0071F933` fallback owns the SP/MP choice
and therefore remains the single source of stock behaviour.

## Evidence status

| Fact | Status | Evidence |
|---|---|---|
| `AptSpellStore::initializeSpellSlots` `0x00822A98` | **CONFIRMED** | traced call path; reopening reinitializes slots |
| SpellStore-only callsite `0x00822ACF` and stock bytes | **CONFIRMED** | `E8 5F CE EF FF` targets `0x0071F933`; patch asserts all five bytes |
| `Player::playerTemplate +0x34` | **CONFIRMED** | existing pySAGE layout and prior live work |
| completed upgrade mask `Player+0x14C`, 36 DWORDs | **CONFIRMED** | prior mask tracing and successful index-149 prototype |
| `UpgradeTemplate::upgradeIndex +0x38` | **CONFIRMED** | prior index-149 prototype |
| `PlayerTemplate` purchase fields `+0x138/+0x13C` | **CONFIRMED** | verified from the live `PlayerTemplate` field table before patching |
| `0x0071F933` purchase-science selector ABI | **HIGH** | original call plus successful prototype/fallback convention |
| `0x0071EFA2` CommandSet lookup ABI | **HIGH** | reused by existing pySAGE patches and the successful prototype |
| explicit-template parser, selector and 128-row table | **HIGH** | exact-image apply/verify, disassembly and emulated selector tests; the new scope is not yet played |
| upgrade classification (`PLAYER_UPGRADE` vs `OBJECT_UPGRADE`) | **OPEN** | no type offset is known; an object-only upgrade simply has no completed bit in this player mask |

The hardcoded index-149 prototype has been observed switching the SpellStore in play.
The earlier two-value version of the patch has been tested in game. Its core SpellStore behaviour
was confirmed as follows; the new explicit PlayerTemplate scoping has emulator and binary coverage
but still needs an in-game inheritance test:
- Switching the CommandSet upon researching the referenced Player-Upgrade
- Non-Existing Upgrades/CommandSets are ignored (no crash)
- At least 3 PurchaseScienceCommandSetUpgrade Parameters are possible
- The SpellStore CommandSet can be changed repeatedly upon researching new Player-Upgrades
- Multiple entries with the same explicit PlayerTemplate and trigger upgrade but differing
  CommandSets result in the last declared CommandSet being used
- Several identical Entries are possible
- The UI updates the Cost of the Sciences to the new ones accordingly
- Tested with CommandPointUpkeep Patch, as well as several other patches
- Sciences can be bought without problem from the new spellstore, also after buying from another one before

## Static safety and composition

- The patch refuses a build whose callsite is not the exact stock `call 0x0071F933`.
- It fingerprints both purchase-science fields by name and offset in the live field table.
- Its PE section is allocated after every existing section and found by name during verification.
- The live `PlayerTemplate` field table is copied rather than the stock address assumed, so field
  extensions such as `command-point-upkeep` compose in either order.
- Invalid data cannot make the mask read run past 36 DWORDs: the resolved index is bounded before
  the word and bit are computed.
- The selector preserves `ebx`, `esi`, `edi`, `ebp`, the original receiver, and the stock `ret 4`
  stack contract.
