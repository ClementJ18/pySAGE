# Archers walk far inside their weapon range

Engine build `2.01.2614.37001`. Addresses are VAs (ImageBase `0x400000`, no ASLR); the file offset
is `VA - 0x400000`. Read from a clean `game.dat` (11,346,944 bytes).

**Status: static reading, plus the patched gate run under Unicorn. Not confirmed in a running
game.**

## The short answer

Order a group of archer hordes to attack one target and some of them stop far closer to it than
their range needs. Two things combine:

1. The attack-path search gives each unit a firing cell that no ally has claimed. Once the cells at
   the edge of the range are taken, the next cheapest free one is usually straight ahead, not to
   the side, because the search is pulled all the way to the victim.
2. The approach state then walks to that cell without testing range on the way.

`ranged-stand-off` changes the second for `KindOf ARCHER`: the horde stops once it is in range.

## How the firing cell is picked

`computePath` (`0x00749A3E`) calls `requestAttackPath` (`0x00663802`, named by its trace string),
which stamps `AIUpdate+0x3B2` with 1. `doPathfind` tests that byte at `0x00669049` and runs
`computeAttackPath` (`0x006668CA`), which does nothing if the unit is already in range with a clear
line of fire, and otherwise calls one of two searches through the pathfinder's vtable:

| search | vtable | for | cell budget |
|---|---|---|---|
| `0x006FC18E` | `+0x08` | everything but ships | `MaxCellsFindAttackPath` (`GlobalData+0x1214`) |
| `0x006FDE38` | `+0x0C` | `KindOf SHIP` | `MaxCellsFindAttackPathSideways` (`+0x1218`) |

The search takes cells in cost order and accepts the first that is in weapon range (`0x006CC07C`),
free (`0x006F1584`) and has a clear view of the target (`0x006F4557`). It prefers no depth.

The order comes from `0x006F9850`, which prices a cell as cost so far plus remaining distance. The
remaining distance (`0x006F1F0D`) runs to the victim's cell, 10 per cell and 14 per diagonal. The
attack distance is passed in, but only decides whether an ally-claimed cell costs 30 more
(`0x006F9D94`). So inside the range a step towards the enemy stays free and a step sideways costs.

`0x006F1584` measures "free" with the unit's footprint. `KindOf LARGE_RECTANGLE_PATHFIND` (186,
tested at `0x006F17EC`) uses the whole `Geometry` rectangle. Without it the footprint is a square of
at most 5 cells for a horde, or `PathfindDiameter` when set (`0x006EAF79`).

## The state

| | |
|---|---|
| class name string | `0x00C28CB8` `"AIAttackApproachTargetState"`, returned by the getter at `0x007443BA` |
| vtable | `0x00C28C70`, installed by the constructor at `0x00744328` |
| `update` (vtable `+0x18`) | `0x0074A29F`, a wrapper around `updateInternal` |
| `updateInternal` | `0x00749D46` |
| `computePath` (vtable `+0x44`) | `0x00749A3E` |
| `onEnter` (vtable `+0x10`) | `0x0074E6CE` |

`computePath` is named by its own debug trace, `"CritterDesync: ComputePath10"` at `0x00C28770`,
pushed at `0x00749A5C`.

Instance layout, read from the two functions above:

| offset | what |
|---|---|
| `+0x20` | the goal position handed to the pathfinder |
| `+0x4C` | the victim's position when the path was last computed |
| `+0x58` | the unit's own position when the path was last computed |
| `+0x64` | the frame `computePath` last ran |
| `+0x68` | the frame a blocked unit may retry on |
| `+0x6E` | may this state end because the target is in range |
| `+0x71` | the unit is blocked and waiting |

## Return codes

`updateInternal` returns `-1`, `-2`, or a non-negative sleep count. `-1` is success: the debug
string `"%i AIAttackApproachTargetState success [3]"` (`0x00C2A02C`) is printed at `0x0074A100`
immediately before `jmp 0x00749F12`, and `0x00749F12` is `or eax, 0xffffffff`. `-2` is the failure
arm — it is what the state returns when the victim is gone (`0x00749D7B`), when the victim carries
object status `0x33` (`0x00749DE3`), and when the target has run past `StopChaseDistance`
(`0x0074A0DF`). Non-negative values are frame counts to sleep.

So there are exactly two ways for the approach to succeed, both returning `-1`.

## Exit one: the target is in range

`0x00749F1A`. It needs all six of:

1. `[state+0x6E]` — the goal is a position, or the unit is in its blocked wait.
2. a current weapon (`0x0068B58C` at `0x00749DA5`).
3. `[ebp-2]`, the in-range answer. For a target facing away it comes from `0x006CC07C` against a
   position led by `victimSpeed * 4.0` (`0x00BD88C0`); otherwise from `WEAPON_TARGET_IN_RANGE`
   (`0x006CC653`) at `0x00749EDB`.
4. the `AIUpdate` virtual at `+0x224` (`0x00749F31`): the unit moves on the ground (`0x00667144`
   for `HordeAIUpdate`).
5. `0x0070C55D` on the victim answering false: it is not well above the terrain.
6. `[ebp-3]`, from `hasClearLineOfFire` at `0x00744AAA`.

Term 1 fails for every attack path. Term 6 is a near-tautology: `0x00744AAA` returns true
immediately unless the attacker has KindOf `ATTACK_NEEDS_LINE_OF_SIGHT` (`[template+0x10F] & 8`)
or KindOf `CAN_SHOOT_OVER_WALLS` (`[template+0x122] & 0x40`), so most units skip the trace at `0x006616AC` entirely.

`[state+0x6E]` is forced **off** for melee, which is correct and is the only place the engine
distinguishes the two:

```
00749dbe  mov  ecx, dword ptr [eax+4]   ; the WeaponTemplate
00749dc1  call 0x00441b59               ; return template->[+0x125], i.e. MeleeWeapon
00749dc6  test al, al
00749dc8  je   0x00749dce
00749dca  mov  byte ptr [esi+0x6e], 0
```

`WeaponTemplate+0x125` is `MeleeWeapon`, from the weapon field table at `0x00C16DD8` row 45.

`[state+0x6E]` is forced **on** in one case, `[state+0x71] != 0` - the blocked wait.

## Exit two: `computePath` returns false

`0x0074A0E9` calls the vtable `+0x44` slot; false there is the "success [3]" path. `computePath`
returns false in exactly one place, `0x00749BA7`, which needs `0x00746058` to answer true. That
function is not a range test. It reads:

```
007460e9  ...            ; A = the attacker's locomotor max speed  (0x006624C9)
007460f7  ...            ; B = the victim's current speed          (0x0068B34C)
00746107  fcompi st(1)
0074610b  jae  0x00746164 ; B >= A            -> false
00746112  mulss xmm0, dword ptr [0xbd83d4]    ; A * 0.1
0074611a  comiss xmm0, dword ptr [ebp-8]
0074611e  ja   0x00746164 ; A*0.1 > B         -> false
00746120  ...            ; dot(victim facing, victim - self)
00746162  jbe  0x00746168 ; dot >= 0          -> true
```

True means: *the target is moving away from me, at between 10% and 100% of my own top speed.* It is
a don't-chase-a-runner rule. Against a stationary target — the case the player complains about — it
is false, and `computePath` keeps returning true frame after frame.

## The knobs that exist, and what they actually do

`updateInternal` reads exactly two `AIUpdate` module fields, both from the module field table at
`0x00C0F530`:

| field | offset | where it is read | effect |
|---|---|---|---|
| `StopChaseDistance` | `ModuleData+0x20` | `0x0074A036` | if the straight-line distance to the victim exceeds it, return `-2` and stop |
| `StandGround` | `ModuleData+0x24` | `0x00749F6B` | with a ground/rubble locomotor surface and the target out of range, set the blocked wait instead of moving |

`StopChaseDistance` is scaled by the unit's mood before the comparison, and only for
player-controlled units:

```
0074a08d  test al, 1                       ; the controller bit from 0x00664D7E
0074a08f  jne  0x0074a0d6                  ; AI-controlled -> no scaling
0074a091  and  eax, 0x1f00                 ; the mood bits
0074a096  cmp  eax, 0x100                  ; sleep      -> 0.0
0074a09d  cmp  eax, 0x800                  ; alert      -> AIData AlertRangeModifier      (+0x4C)
0074a0a4  cmp  eax, 0x1000                 ; aggressive -> AIData AggressiveRangeModifier (+0x50)
```

Neither field shortens the approach. `StopChaseDistance` only aborts it, and it aborts the whole
attack rather than converting it into a shot. `StandGround` is the closest thing the data offers to
"stop and shoot", and it works by refusing to move at all.

`ContinueAttackRange` and `MinimumAttackRange` (weapon table `0x00C16DD8`, offsets `0x148` and
`0x18`) are read elsewhere in the weapon code and play no part in this state.

## The fix

`ranged-stand-off`, in [`patches/experimental/ranged_stand_off.py`](../patches/experimental/ranged_stand_off.py),
hooks the `sete al` at `0x00749D8A` and the `cmp` after it. The cave sets `al` to 1 when the
attacker (`[edi+8]`) has `KindOf ARCHER` (133, `template+0x118` bit `0x20`) and leaves the stock
answer for everyone else.

- An archer horde stops where it first comes into range with a clear line of fire, on top of an ally
  if one stands there.
- The `MeleeWeapon` clear at `0x00749DCA` still runs afterwards, so an archer horde switched to a
  melee weapon walks to contact. Its melee weapon must say `MeleeWeapon = Yes`: the default is `No`.
- The KindOf is read on the unit that runs the state, which is the horde object for a horde.

Alternatives: dropping `LARGE_RECTANGLE_PATHFIND` from the hordes packs them closer with INI alone,
but the flag is read in about a dozen places. Charging the search for depth inside the range would
spread the hordes in an arc, but wide groups can then run out of cells.

## Open questions

- `0x009188EB` is `xor al, al; ret` and is called on a `WeaponTemplate` at `0x00749F03`,
  `0x00749BCD` and `0x00744AD4`, making three branches statically unreachable. Whether that is a
  folded `return FALSE` accessor or a feature switched off before shipping is unknown.
- `AIAttackPursueTargetState` (vtable `0x00C28D90`, `update` `0x0074AF91`, `computePath`
  `0x00746C69`) sets a **position** goal and never reads `+0x3B2`, so the patch does not touch it.

## Addresses

| VA | what |
|---|---|
| `0x00C28C70` | `AIAttackApproachTargetState` vtable |
| `0x00749D46` | its `updateInternal` |
| `0x00749A3E` | its `computePath`, the vtable `+0x44` slot |
| `0x00749D83` | the `sete` that decides whether the state may stop at range |
| `0x00663802` | `AIUpdateInterface::requestAttackPath(id, pos)` (`setGoalObject` in `addresses`) — sets `+0x3B2` |
| `0x006668CA` | `AIUpdateInterface::computeAttackPath` |
| `0x006FC18E` / `0x006FDE38` | the attack-path search, and the ships' version |
| `0x006F9850` | prices the neighbours of a cell |
| `0x006F1584` | is a cell free for this unit's footprint |
| `0x00667ED1` | `AIUpdateInterface::setGoalPosition(pos, flag)` — clears `+0x3B2` |
| `0x00746058` | the don't-chase-a-runner test |
| `0x00744AAA` | `hasClearLineOfFire(self, victim, weapon)` |
| `0x00441B59` | `WeaponTemplate::isMeleeWeapon`, the byte at `+0x125` |
| `0x006FB754` | the pathfinder's weapon-range ring probe |
| `0x0066C536` | `aiAttackObject`, what a group order issues per member |
| `0x00DE4B40` | `TheAI`; `+0x10` the pathfinder, `+0x18` the `AIData` |
