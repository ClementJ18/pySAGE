# Adding script actions

How a patch adds a new script action to RotWK 2.01: a template the editor offers, a template the
engine parses, and a body the engine runs. The machinery is
[`patches/utils/script_actions.py`](../patches/utils/script_actions.py); `castle-prefab` and
`map-transition` are built on it.

**Static only.** Everything here is read from `game.dat` 2.01.2614.37001 and the stock
`Worldbuilder.exe`, and tested by running the generated caves under Unicorn against stand-ins for
the engine. The registration host reuses the hook `castle-prefab` already used; neither has been
seen working in a running editor or game through the framework yet.

## 1. Three places, one action

| place | what it is | why it matters |
|---|---|---|
| `game.dat` template table | 600 action records of `0x80` bytes at `owner + 0x20 + id*0x80`, filled by `0x007D5270` | the map loader and Lua resolve an action through it: internal name, parameter count and types |
| `game.dat` dispatch | the 600-word jump table at `0x007CF857` of `ScriptActions::executeAction` | decides what runs; a slot holding `0x007CF846` (the epilogue) is a stub |
| `Worldbuilder.exe` template table | the same records at the same offsets, filled by `0x00FE0AF0` | the New action tree, the sentence, the parameter dialogs, and the name a saved map stores |

Record layout, both binaries ([`worldbuilder-script-templates.md`](worldbuilder-script-templates.md)
§1):

| offset | field |
|---|---|
| `+0x00` | flags: bit 0 ordinary maps, bit 1 Living World script maps |
| `+0x04` | UI name, the `/`-separated menu path ending with the label |
| `+0x0C` | internal name |
| `+0x14` | fragment count; fragments at `+0x18`, 12 at most |
| `+0x48` | parameter count; types at `+0x4C`, 12 at most |
| `+0x7C` | help text, an AsciiString |

## 2. Why an action takes an existing id

Both template tables are 600 action records with the 200 condition records straight after them,
and the dispatcher's bound is a fixed `cmp eax, 0x257` at `0x007CAFCA`. Adding id 600 would mean
moving both tables, every routine that indexes them and the dispatch bound, in two binaries. That
is not done.

What is done is to take the id of an action that **never runs**: one whose dispatch slot is the
epilogue and which the script engine's first stage (`0x0060C211`) does not handle either
([`living-campaign/dead-script-actions.md`](living-campaign/dead-script-actions.md)). There are 34;
the six that maps in the Edain corpus use (69, 130, 148, 365, 497, 553) are left alone. The other
28 are `ACTION_POOL`:

```
89 95 131 143 220 227 248 254 258 259 260 263 264 283 284 289 324 343
362 364 382 430 495 539 540 541 542 543
```

227, 343 and 382 have no stock template. The rest have one that WorldBuilder offers and the engine
ignores. 480 is unfilled in the editor but dispatches to a live body, so it is not in the pool.

The patch then rewrites that record **whole** - internal name, menu path, sentence, parameter types
- in both binaries. That is the difference from hijacking: a hijacked action keeps the stock
template, so the mapper picks "Assimilates player with an army by name." and types a map name into
the army slot. A framework action has its own name, its own folder, its own sentence and dialogs
that ask for what it reads.

`ACTION_CLAIMS` records which patch in this repository owns which id:

| id | owner |
|---|---|
| 227, 343 | `castle-prefab` |
| 540 | `map-transition` |
| 543 | `call-in-reinforcements` (gives the stock template a body; no rename) |

A spec naming a claimed id from another patch is refused. Two patches that pick the same unclaimed
id still fail at apply time, since the second finds the dispatch slot no longer a stub.

## 3. Registration: one host, many registrars

The templates are built by code, not data, so a new record has to be written after the stock
initializer fills the table and before anything reads it. Both initializers end in one string
assignment followed by the epilogue:

| binary | hook | stock bytes | then |
|---|---|---|---|
| `game.dat` | `0x007E478F` | `call 0x0040618C` | `5f 5e 5d 5b c3` |
| `Worldbuilder.exe` | `0x00FF336E` | `call 0x00405191` | `8b e5 5d c3` |

Only one patch can own that call. So the first action patch applied installs a **host** there
(`.sahost` in the game, `.sahostw` in the editor):

```asm
push dword [esp+4]        ; forward the literal the displaced call was given
call <setter>             ; replay the assignment; ecx is still the destination
pushfd
pushad
mov esi, [ebp-8]          ; editor only: the debug frame's `this`. The game keeps it in esi
nop dword [eax+eax*1]     ; slot 0  -> call <registrar of the first action patch>
nop dword [eax+eax*1]     ; slot 1  -> call <registrar of the second>
...                       ; 32 slots
popad
popfd
ret 4                     ; the setter's own cleanup
```

Every action patch, the first included, then writes its own **registrar** into its own cave and
overwrites the next free slot's `nop` with a `call` to it. The registrar is `pushad`, a run of
`mov dword [esi+record+field], value` and `push string; lea ecx, [esi+record+field]; call setter`,
then `popad; ret`.

This keeps `sage_patch`'s composition rules: no two patches write the same bytes (the host's hook is
written once, each slot once), and any subset of action patches applies in any order. The order
decides only which slot a registrar sits in, and registrars touch disjoint records. Up to 32
action patches fit in one build; a patch can register any number of actions with one slot.

`flags` is written only when a spec sets it. Left alone, a record keeps the 1 the record
constructor writes (`0x007B44F7`: `mov dword [esi], 1`), which is what every ordinary stock action
holds - so the open question in
[`worldbuilder-script-templates.md`](worldbuilder-script-templates.md) §4 is answered for
`game.dat`: the default is 1. `castle-prefab` writes 3, as it did before the framework.

## 4. Dispatch and the guard

Each action's jump-table slot is repointed from the epilogue to its entry. A body runs as a case of
`executeAction`:

- `esi` = the `ScriptAction`, `edi` = the `ScriptActions` object, `ebp` = the dispatcher's frame;
- any register may be used;
- leave through `jmp 0x007CF846` with `esp` as found.

By default the framework puts a **guard** in front of the body:

```asm
cmp  dword [esi+8], <n>          ; parameter count
jne  reject
mov  eax, [esi+0xC+i*4]          ; for each parameter
test eax, eax
je   reject
cmp  dword [eax], <type>         ; each tag the spec accepts
jne  reject
...
jmp  <body>
reject:
jmp  0x007CF846
```

**The map loader resolves actions by name, not by id.** `ScriptAction`'s parser walks every
template for the stored name key and takes the id that matches; a name no template carries becomes
`NO_OP` with no parameters:

```asm
007b69e2  xor  edi, edi
007b69e4  mov  ecx, [0x00DE3BAC]          ; TheScriptEngine
007b69eb  call 0x00603270                 ; getActionTemplate(edi)
007b69f3  cmp  ecx, [eax+0x10]            ; stored name key == template key?
007b69f9  je   0x007B6A78                 ;   -> mov [esi+4], edi: the type is this id
007b69fc  cmp  edi, 0x258                 ; all 600
007b6a04  and  dword [esi+8], 0           ; none: no parameters
007b6a08  mov  dword [esi+4], 5           ;       and NO_OP
```

So renaming a stub is safe by itself: a map saved against the old name loads as `NO_OP` rather
than reaching the new body. It also means a map that placed the old name keeps nothing - such a
map has to place the new action again. The guard covers what can still reach a body with the
wrong arguments: a map saved under the same name against an earlier parameter list.

A parameter may accept more than one tag: `(10, 2)` records TEXT_STRING in the template and lets
SCRIPT_NAME through at run time, which some external editors store for a string. A body that does
its own validation sets `guard=False`; both ported patches do, to keep their tested bodies as they
were.

## 5. Writing an action patch

```python
from sage_patch.addresses import SCRIPT_ACTION_EPILOGUE
from sage_patch.asm import Asm
from sage_patch.patches.utils.script_actions import (
    ScriptActionPatch,
    ScriptActionSpec,
    ScriptActionWorldbuilderPatch,
)

SPEC = ScriptActionSpec(
    action_id=382,  # from ACTION_POOL; claim it in ACTION_CLAIMS
    name="UNIT_DO_THE_THING",  # what maps store
    ui_name="Unit_/Do the thing to a unit.",
    sentence=("Have ", " do the thing ", " times."),
    parameters=(14, 0),  # UNIT_NAME, INT
    body="body",
    owner="unit-do-the-thing",
)


class UnitDoTheThingPatch(ScriptActionPatch):
    name = "unit-do-the-thing"
    section_name = ".dothing"
    actions = (SPEC,)

    def emit_bodies(self, a: Asm) -> None:
        a.label("body")
        a.emit(0x8B, 0x46, 0x0C)  # mov eax, [esi+0xc] ; Parameter *0, checked by the guard
        ...
        a.jmp_absolute(SCRIPT_ACTION_EPILOGUE)


class UnitDoTheThingWorldbuilderPatch(ScriptActionWorldbuilderPatch):
    name = "unit-do-the-thing-wb"
    section_name = ".dothngw"
    actions = (SPEC,)
```

`emit_bodies` is laid out first in the cave, so state the patch keeps at a fixed offset from the
cave's base stays there; the guards, the registrar and the strings follow. A patch that also hooks
other engine code calls `install_actions` / `verify_actions` from its own `apply` / `verify`
instead, passing its other hooks' stock bytes as `anchors` so every check runs before the first
write, and points those hooks at labels of the `Asm` it gets back. `castle-prefab` and
`map-transition` are the worked examples.

For tests, `GAME_HOST_STOCK` and `WORLDBUILDER_HOST_STOCK` are the bytes a stand-in image must plant
for the host. `tests/sage_patch/test_script_actions.py` covers install, verify and composition;
`test_script_actions_emulated.py` runs the host, two registrars and the guard as x86.

pySAGE's own editor reads the actions from the patches themselves. `Patch.script_templates()`
returns rows in the shape of `sage_worldbuilder/script_templates.json` (the stock extraction);
`ScriptActionPatch` returns `ScriptActionSpec.catalogue_row()` for each of its `actions`, and a
patch that adds actions without the base class overrides it the same way (`castle-prefab`,
`map-transition`). When a project names a `.sagepatch`, `GameContext.apply_engine` rebuilds its
patches and lays their rows over the stock catalogue (`sage_worldbuilder.templates.use_patches`): a
row at a stock id replaces that template, a new id adds one. Stored actions resolve by name, as
the game's loader does, so a map naming a replaced stock action shows it as unknown.

## 6. Open

- **Runtime.** Neither binary has run the host. The hook site and both register assumptions (`esi`
  is the owner in the game, `[ebp-8]` in the editor) are the ones `castle-prefab` relied on before
  the framework; they are static readings.
- **More than 600 actions.** §7.

## 7. Beyond 600: what extending the table takes

Read from `game.dat` 2.01.2614.37001. `Worldbuilder.exe` has not been surveyed for this.

### Where the tables live

The templates are not a separate allocation. The initializer is called with `TheScriptEngine` in
`ecx` (`0x006057C3`), so both arrays are **members of the `ScriptEngine` object**:

| `ScriptEngine` offset | what | count |
|---|---|---|
| `+0x00020` | action templates | 600 (`0x258`) |
| `+0x12C20` | condition templates | **203** (`0xCB`) |
| `+0x191A0` | the counter map (`SCRIPT_ENGINE_COUNTER_MAP`), straight after the last condition | |

Nothing can grow in place. New records have to live outside the object, in a cave, and every
reader has to be taught to find them there.

### Every reader of the action table

| site | what it does | change for ids 600 and up |
|---|---|---|
| `0x00603270` `getActionTemplate(id)` | `id < 0x258 ? this+0x20+id*0x80 : record 0` | hook: route `600 <= id < 600+N` to the cave array |
| `0x007B69FC` map parser, name lookup (above) | loops `id < 0x258` through the getter | raise the immediate to `600+N` |
| `0x00735D50` Lua's action-by-name lookup | `stricmp` over `id < 0x258` through the getter | raise the immediate |
| `0x007CAFCA` `executeAction` | `cmp eax, 0x257; ja epilogue; jmp [table+eax*4]` | hook: `600 <= id < 600+N` jumps through a cave table |
| `0x006047D5` name-key pass | walks the embedded records by pointer, `< 0x258` | none: the registrar computes the cave records' keys itself (`NAME_KEY_FROM_STRING`; the pass runs right after the initializer, so the generator is up) |
| `0x00605586` per-name UI-text override | walks the embedded records, `< 0x258` | none: new actions just take no override |
| `0x00607DB4`, `0x0060A116` `ScriptEngine` construction and destruction | vector ctor/dtor over the embedded 600 | none: a zeroed static record is a valid one (null AsciiStrings, keys 0); the registrar writes flags 1 itself. Its strings are never freed, once per process |

The other `cmp ..., 0x258` hits in the image (`0x004757D5`, `0x009B5457`, `0x009B9E93`,
`0x00ACF6A4`) are unrelated numbers, and the other `shl ..., 7` sites index unrelated 0x80-byte
vectors. The parser's per-type fixups after the lookup (`0x007B6A84`, a switch on the type) only
name specific stock ids, so a new id falls through them.

Conditions have the same shape: getter `0x0060328B` (bound `0xCB`), parser loop `0x007B77E2`, Lua
`0x00735BF4`, key pass `0x0060489A`, override `0x00605610`, and their own evaluation switch, not yet
located.

### Why it is feasible

Because the loader resolves by name, **an action's id is not part of the map format**. A map stores
`TRANSITION_TO_MAP`, not 540. So new actions can take ids from 600 up without colliding with
anything a map holds, and those ids need not even be stable between builds - only names must be.
Save games are not checked: if a save stores parsed actions by id, a build must keep its new ids
stable across a save and its load.

### The cost

`game.dat`: two hooks (the getter, the dispatch bound), two four-byte immediate edits, and the
framework's registrar writing into the cave array and computing keys - perhaps a day, all of it
inside sites this document already names. The framework's API does not change: `ACTION_POOL` grows
by `600..600+N`.

`Worldbuilder.exe` is the unknown half. It has its own getter (`0x00B40960`, per
`worldbuilder-script-templates.md`), `EditAction::OnInitDialog`'s walk of ids `0` to `0x258`
(`0x004EC780`), and its own parser and map writer. Each needs the same survey as above before the
editor can offer an id past 599. Until it is done, an action at 600+ would run in the game but
could not be placed in the editor.
