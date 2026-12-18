# ModelConditionModifierUpdate

`model-condition-modifier` adds a simulation-side object behavior to RotWK
2.01.2614.37001. It uses the engine's existing `ModifierList` definitions.

```sh
sage-patch apply model-condition-modifier --in game.dat.backup --out game.dat
sage-patch verify model-condition-modifier game.dat
```

```ini
Behavior = ModelConditionModifierUpdate ModuleTag_RunningMomentum
    ModelCondition = MOVING CHARGING
    Modifier = RunningMomentumBase 0
    Modifier = RunningMomentumBoost 2000

    TriggeredBy = Upgrade_RunningMomentum
    ConflictsWith = Upgrade_RunningMomentumDisabled
    RequiresAllTriggers = No
    RequiresAllConflictingTriggers = No
End

ModifierList RunningMomentumBase
    Category = SPELL
    Modifier = SPEED 110%
    Duration = 0
End

ModifierList RunningMomentumBoost
    Category = SPELL
    Modifier = SPEED 120%
    Duration = 25000
End
```

## Behavior

- `ModelCondition` is a list of logic-side model-condition flags. Any listed flag
  opens the model-condition gate. An empty list keeps it closed. A direct switch
  between listed flags keeps the same activation start time.
- Each `Modifier = <ModifierList> <delay-ms>` row schedules one named list after
  that much uninterrupted time with the gate open. Declare each list once per
  behavior. The delay must be a nonnegative decimal integer. A zero delay applies
  on the first eligible simulation tick. Positive delays round up to a logic
  tick, which is 200 ms at the stock simulation rate. The render rate is
  independent.
- Once applied, a list is held while the gate is open. When the gate closes, its
  own `Duration` starts. A zero duration removes the list immediately. A
  positive duration uses the pool's native expiration and end FX. Pending
  applications are discarded when the gate closes.
- A new activation starts the configured delays again. A previous tail continues
  independently until it expires or the same stage is reached again. Reacquiring
  a still-present entry returns it to the held state.
- Missing `TriggeredBy` leaves the upgrade requirement open. A held
  `ConflictsWith` match closes it. Both `RequiresAll*` switches default to `No`.
  Like the gate in `LargeGroupBonusUpdate`, the checks consider the object's and
  controlling player's upgrade masks separately, including for all-of matching.
  Losing a trigger, gaining a conflict or becoming effectively dead closes the
  same gate and starts the same duration rules.

The example applies the base speed bonus immediately and adds the second after
two seconds of continuous movement. When movement stops the base bonus ends and
the second lasts up to another 25 seconds. If both lists contribute, the
locomotor's native multiplicative fold yields `1.10 × 1.20 = 1.32`.

Use dedicated `ModifierList` names for the behavior. The pool has one entry per
name on an object. The patch checks its recorded expiration before changing that
entry, so another source's entry can be distinguished only when its expiration
differs. Native category suppression and `ReplaceInCategoryIfLongest` still apply.
A held entry compares as indefinite while those category rules are evaluated.
Choose trigger flags independently of flags granted by the modifier itself if
the effect should drop when the original activity ends.

On a horde the condition is read on the container. Eligible stages reach the
container, its current members and its linked objects through the same recipient
layout used by `HordeContain`. A newly added member can receive stages that have
already reached their delay. A departing member starts the tail for its held
stages. Native category 6 is applied to the container alone.

## Implementation

- Wraps the `ModelConditionSpecialAbilityUpdate` module registration at
  `0x00659631` and registers a separate update type. The original factory arguments
  are replayed. A private instance and ModuleData vtable carry the parser, update
  and snapshot callbacks. The entry points and fingerprints are grouped by
  subsystem in `sage_patch/addresses`.
- Tests the 19-word mask at `Object+0x10C` using the native any-bit test. The two
  upgrade masks use the stock upgrade-mask parser and predicates.
- Resolves interned ModifierList names at use time. Each newly eligible target
  adds the list to its existing modifier holder once. Recording recipients by
  ObjectID avoids retaining pointers to members that may be destroyed or
  replaced. Objects without a modifier holder cannot receive a list.
- Uses the native duration override `0` for the held state. Closing the gate either
  removes the list through native cleanup or changes its pool entry's expiration
  and reschedules the holder. Changing an expiration directly avoids the start
  FX replay from applying an existing list again. The native add/remove calls
  are paired with command-point accounting, including when application is refused.
- The module snapshot stores the activation frame and tracked recipient entries.
  The stock holder snapshot stores the modifier entries themselves. Save/load
  and multiplayer peers require the same patch and modifier configuration.

Relevant engine derivations are documented in
[production-model-condition](production-model-condition.md),
[large-group-bonus](large-group-bonus.md),
[banner-carrier-modifier](banner-carrier-modifier.md) and
[command-point-leak](command-point-leak.md).

The patch is experimental. It has structural verification against the RotWK
binary and x86 tests for the parser and update lifecycle. A live match and engine
save/load round trip still need coverage.

## Worldbuilder

Apply the editor companion to a RotWK 2.01 `Worldbuilder.exe` to open maps and
object templates that declare the new behavior.

```sh
sage-patch apply model-condition-modifier-wb --in Worldbuilder.exe --out Worldbuilder_patched.exe
sage-patch verify model-condition-modifier-wb Worldbuilder_patched.exe
```

The editor accepts the same six fields, including repeated
`Modifier = <ModifierList> <delay-ms>` rows. The companion uses the native
Worldbuilder parsers for model conditions, upgrade masks and booleans. It
shares the game's modifier-row validation and stores the original milliseconds
in the editor's module data. The editor's update callback sleeps indefinitely.
The game patch supplies the simulation behavior.

The cave wraps the editor's `ModelConditionSpecialAbilityUpdate` registration
at `0x00C73A9B`, replays that registration and adds the new module. The stock
`AutoFindHealingUpdate` factory supplies the editor's update-module layout.
The patch gives the new module its own name, update callback and parser table.
Editor code addresses and fingerprints are in `sage_patch/addresses/worldbuilder.py`.

The companion has been structurally verified on the original and installed
editor binaries. Registration, field layout, repeated rows and cleanup are
covered by x86 emulation. Opening a map in the running editor still needs a
live check.
