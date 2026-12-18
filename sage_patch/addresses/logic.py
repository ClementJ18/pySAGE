"""Game logic and session plumbing: the main loop, game info, messages, CRC, recording."""

from __future__ import annotations

from .runtime import INI_NEXT_TOKEN_OR_NULL, NAME_KEY_FROM_CSTR

__all__ = [
    "MODEL_CONDITION_MODIFIER_LOGIC_ANCHORS",
    "CONTROL_BAR_EXECUTE_COMMAND_BUTTON",
    "CASTLE_COMMAND_SENDER",
    "CASTLE_COMMAND_SENDER_STOCK_RESUME",
    "CASTLE_COMMAND_SENDER_FACTORY",
    "CASTLE_COMMAND_SENDER_EXIT",
    "GAME_LOGIC_DISPATCH_MESSAGE",
    "CASTLE_COMMAND_RECEIVER",
    "CASTLE_COMMAND_RECEIVER_STOCK",
    "CASTLE_COMMAND_RECEIVER_FAIL",
    "CASTLE_COMMAND_RECEIVER_RESUME",
    "CANCEL_CONSTRUCT_OWNER_CHECK",
    "CANCEL_CONSTRUCT_OWNER_CHECK_BYTES",
    "CANCEL_CONSTRUCT_OWNER_CHECK_RESUME",
    "CASTLE_COMMAND_ANCHORS",
    "GAME_MESSAGE_GET_ARGUMENT_DATA",
    "GAME_MESSAGE_GET_ARGUMENT_TYPE",
    "GAME_MESSAGE_COPY_CTOR",
    "GAME_MESSAGE_ARGUMENT_COUNT",
    "GAME_STATE_SAVE_CATCH",
    "GAME_STATE_SAVE_CATCH_CLOSE",
    "GAME_STATE_SAVE_CATCH_CLOSE_RESUME",
    "GAME_STATE_SAVE_CATCH_CLOSE_RESUME_BYTES",
    "GAME_STATE_SAVE_CLOSE_BYTES",
    "GAME_STATE_SAVE_DONE_CLOSE",
    "GAME_STATE_SAVE_DONE_CLOSE_RESUME",
    "GAME_STATE_SAVE_DONE_CLOSE_RESUME_BYTES",
    "GAME_STATE_SAVE_FILE_STORE",
    "GAME_STATE_SAVE_FILE_STORE_BYTES",
    "GAME_STATE_SAVE_FILE_TYPE",
    "GAME_STATE_SAVE_GAME",
    "GAME_STATE_SAVE_OPEN_CALL",
    "GAME_STATE_SAVE_OPEN_CALL_BYTES",
    "GAME_STATE_SAVE_OPEN_CATCH",
    "GAME_STATE_SAVE_OPEN_CATCH_RESUME",
    "GAME_STATE_SAVE_OPEN_CATCH_RESUME_BYTES",
    "GAME_STATE_XFER_SAVE_DATA",
    "LOCAL_FILE_SYSTEM_OPEN_WIDE",
    "LOCAL_FILE_SYSTEM_OPEN_WIDE_ENTRY",
    "MSG_CASTLE_UNPACK",
    "MSG_CASTLE_PACK",
    "MSG_CASTLE_UNPACK_EXPLICIT_OBJECT",
    "APPEND_MESSAGE_VTABLE_SLOT",
    "ARG_APPENDERS",
    "BUILD",
    "CATCHUP_ESCAPE",
    "CATCHUP_ESCAPE_ALWAYS_RUNS",
    "CLEAR_GAME_DATA",
    "CRC_EXCLUDE_SHROUD_FLAG",
    "CRC_LITE_FLAG",
    "DESYNC_DECLARE",
    "DESYNC_DECLARED_OFFSET",
    "DESYNC_DEEP_CRC_FLAG",
    "DESYNC_FILE_WRITER",
    "DESYNC_FOCUS_FRAME",
    "DESYNC_FOCUS_FRAME_FILTER_FLAG",
    "DESYNC_FOCUS_FRAME_GATE",
    "DESYNC_FOCUS_FRAME_UNSET",
    "DESYNC_VERIFY_CLIENT_CRC_FLAG",
    "GAME_CLIENT_DRAW",
    "GAME_CLIENT_DRAW_BYTES",
    "GAME_DATA_ASCIISTRING_PARSER",
    "GAME_DATA_BOOL_PARSER",
    "GAME_DATA_SHELL_MAP_NAME_ROW",
    "GAME_ENGINE",
    "GAME_ENGINE_ALPHA",
    "GAME_ENGINE_INIT",
    "GAME_ENGINE_INIT_GLOBAL_DATA_CALL",
    "GAME_ENGINE_INIT_GLOBAL_DATA_CALL_BYTES",
    "GAME_ENGINE_INIT_MOD_CALL",
    "GAME_ENGINE_INIT_MOD_CALL_BYTES",
    "GAME_ENGINE_MAX_FPS",
    "GAME_ENGINE_QUITTING",
    "GAME_ENGINE_SET_FPS_SLOT",
    "GAME_ENGINE_SUB_FRAME",
    "GAME_ENGINE_SUB_FRAME_RATIO",
    "GAME_INFO_COMMAND_POINT_FACTOR",
    "GAME_INFO_GAME_TYPE",
    "GAME_INFO_GET_SLOT",
    "GAME_INFO_GSID",
    "GAME_INFO_MAP",
    "GAME_INFO_MAP_CONTENTS_MASK",
    "GAME_INFO_MAP_CRC",
    "GAME_INFO_MAP_SIZE",
    "GAME_INFO_OPTIONS",
    "GAME_INFO_PARSE",
    "GAME_INFO_PARSE_ENTRY",
    "GAME_INFO_PARSE_KEYS",
    "GAME_INFO_PARSE_KEYS_BYTES",
    "GAME_INFO_PARSE_RULES_COPIED",
    "GAME_INFO_PARSE_RULES_COPIED_BYTES",
    "GAME_INFO_PARSE_RULES_COPIED_RESUME",
    "GAME_INFO_PARSE_TEMPLATE_CHECKS",
    "GAME_INFO_RULES",
    "GAME_INFO_RULES_COUNT",
    "GAME_INFO_RULE_CLAN_GAME",
    "GAME_INFO_SEED",
    "GAME_INFO_SET_MAP",
    "GAME_INFO_SET_MAP_CRC",
    "GAME_INFO_SET_MAP_SIZE",
    "GAME_INFO_SI",
    "GAME_INFO_SIZE",
    "GAME_INFO_SLOT_ARRAY",
    "GAME_INFO_SLOT_COUNT",
    "GAME_INFO_SLOT_DATA",
    "GAME_INFO_STARTING_RESOURCES",
    "GAME_LOGIC_BUILD_WORLD",
    "GAME_LOGIC_CREATE_OBJECT",
    "GAME_LOGIC_FIND_OBJECT_BY_ID",
    "GAME_LOGIC_FIND_OBJECT_BY_ID_ENTRY",
    "GAME_LOGIC_FRAME",
    "GAME_LOGIC_GAME_MODE",
    "GAME_LOGIC_IS_IN_GAME",
    "GAME_LOGIC_LIVING_WORLD_TYPE",
    "GAME_LOGIC_LIVING_WORLD_TYPE_MP_BATTLE",
    "GAME_LOGIC_LOAD_MAP",
    "GAME_LOGIC_OBJECT_BUCKETS_BEGIN",
    "GAME_LOGIC_OBJECT_BUCKETS_END",
    "GAME_LOGIC_OBJECT_HASH_WALK",
    "GAME_LOGIC_OBJECT_HASH_WALK_BYTES",
    "GAME_LOGIC_RANDOM_VALUE",
    "GAME_LOGIC_SOURCE_FILE",
    "GAME_LOGIC_START_NEW_GAME",
    "GAME_LOGIC_UPDATE",
    "GAME_LOGIC_UPDATE_ENTRY",
    "GAME_LOGIC_UPDATE_VTABLE_SLOT",
    "GAME_MAIN",
    "GAME_MAIN_ARGC",
    "GAME_MAIN_ARGV",
    "GAME_MAIN_BYTES",
    "GAME_MESSAGE_APPEND_INTEGER",
    "GAME_MODE_SKIRMISH",
    "GAME_RULES_CLAN_GAME_HIDE",
    "GAME_RULES_CLAN_GAME_HIDE_BYTES",
    "GAME_RULES_CLAN_GAME_LABEL",
    "GAME_RULES_COMBOS_MP",
    "GAME_RULES_COMMAND_POINT_FACTOR",
    "GAME_RULES_COMMAND_POINT_FACTOR_BYTES",
    "GAME_RULES_COMMAND_POINT_FACTOR_COUNT",
    "GAME_RULES_COMMAND_POINT_FACTOR_OPTIONS",
    "GAME_RULES_COMMAND_POINT_FACTOR_OPTIONS_BYTES",
    "GAME_RULES_NAMES",
    "GAME_RULES_POPULATE",
    "GAME_RULES_STARTING_RESOURCES",
    "GAME_RULES_STARTING_RESOURCES_BYTES",
    "GAME_RULES_STARTING_RESOURCES_COUNT",
    "GAME_RULES_STARTING_RESOURCES_OPTIONS",
    "GAME_RULES_STARTING_RESOURCES_OPTIONS_BYTES",
    "GAME_RULES_VALUE_LABEL",
    "GAME_SLOT_ACCEPTED",
    "GAME_SLOT_COLOR",
    "GAME_SLOT_IS_OCCUPIED",
    "GAME_SLOT_LIVING_WORLD_PLAYER_ID",
    "GAME_SLOT_MAP_PLAYER",
    "GAME_SLOT_NAME",
    "GAME_SLOT_OBSERVER_TEMPLATE",
    "GAME_SLOT_ORIGINAL_COLOR",
    "GAME_SLOT_ORIGINAL_PLAYER_TEMPLATE",
    "GAME_SLOT_ORIGINAL_START_POS",
    "GAME_SLOT_PLAYER_TEMPLATE",
    "GAME_SLOT_SET_IS_OCCUPIED",
    "GAME_SLOT_SET_PLAYER_TEMPLATE",
    "GAME_SLOT_REQUEST_TEMPLATE_CHECK",
    "GAME_SLOT_SET_TEMPLATE_OBSERVER_JG",
    "GAME_SLOT_SIZE",
    "GAME_SLOT_START_POS",
    "GAME_SLOT_START_POS_GRANTED",
    "GAME_SLOT_STATE",
    "GAME_SLOT_STATE_BRUTAL_AI",
    "GAME_SLOT_STATE_CLOSED",
    "GAME_SLOT_STATE_EASY_AI",
    "GAME_SLOT_STATE_HARD_AI",
    "GAME_SLOT_STATE_LOCAL_HUMAN",
    "GAME_SLOT_STATE_MEDIUM_AI",
    "GAME_SLOT_STATE_OPEN",
    "GAME_SLOT_TEAM",
    "GAME_SLOT_TEMPLATE_BOUNDS",
    "GAME_START_RANDOM_ASSIGN",
    "GAME_START_RANDOM_ASSIGN_BYTES",
    "GAME_START_RANDOM_ASSIGN_RESUME",
    "GAME_START_RANDOM_CANDIDATES_EBP",
    "GAME_START_RANDOM_DRAW",
    "GAME_START_RANDOM_DRAW_BYTES",
    "GAME_START_RANDOM_DRAW_RESUME",
    "GAME_START_RANDOM_POOL",
    "GAME_START_RANDOM_POOL_BYTES",
    "GAME_START_RANDOM_POOL_INDEX_EBP",
    "GAME_START_RANDOM_POOL_RESUME",
    "GAME_START_RANDOM_POOL_SKIP",
    "GAME_START_RANDOM_SLOT_EBP",
    "GAME_START_SLOT_TEMPLATE",
    "GAME_START_SLOT_TEMPLATE_BYTES",
    "GAME_START_SLOT_TEMPLATE_RESUME",
    "GAME_STATE_REGISTER_SNAPSHOT",
    "GAME_TEXT_FORMAT_SLOT",
    "IMAGE_BASE",
    "IS_MULTIPLAYER_GAME",
    "IS_MULTIPLAYER_OR_ITS_REPLAY",
    "IS_MULTIPLAYER_OR_ITS_REPLAY_BYTES",
    "IS_MULTIPLAYER_OR_SKIRMISH_OR_ITS_REPLAY",
    "IS_MULTIPLAYER_OR_SKIRMISH_OR_ITS_REPLAY_BYTES",
    "KEY_PLAYER_AI_TYPE",
    "KEY_PLAYER_AI_TYPE_BYTES",
    "LAN_FACTION_READ_AI",
    "LAN_FACTION_READ_AI_BYTES",
    "LAN_FACTION_READ_HUMAN",
    "LAN_FACTION_READ_HUMAN_BYTES",
    "LAN_FACTION_READ_NEXT_AI",
    "LAN_FACTION_READ_NEXT_AI_BYTES",
    "LAN_FACTION_SET_TEMPLATE_AI",
    "LAN_FACTION_SET_TEMPLATE_AI_BYTES",
    "LAN_FACTION_SET_TEMPLATE_HUMAN",
    "LAN_FACTION_SET_TEMPLATE_HUMAN_BYTES",
    "LAN_FACTION_READ_NEXT_HUMAN",
    "LAN_FACTION_READ_NEXT_HUMAN_BYTES",
    "LAN_FACTION_WRITE_AI",
    "LAN_FACTION_WRITE_AI_BYTES",
    "LAN_FACTION_WRITE_HUMAN",
    "LAN_FACTION_WRITE_HUMAN_BYTES",
    "LAN_GAME_INFO_PACK",
    "LAN_GAME_INFO_PARSE",
    "LAN_PACK_NIBBLES",
    "LAN_PACK_NIBBLES_BYTES",
    "LAN_PARSE_CURSOR_EBP",
    "LAN_PARSE_END_EBP",
    "LAN_REQUEST_JOIN_DENY_GONE",
    "LAN_REQUEST_JOIN_HANDLER",
    "LAN_REQUEST_JOIN_IGNORE",
    "LAN_REQUEST_JOIN_NOT_HOSTING",
    "LAN_REQUEST_JOIN_TARGET_TEST",
    "LAN_REQUEST_JOIN_TARGET_TEST_BYTES",
    "LAN_UNPACK_NIBBLES",
    "LAN_UNPACK_NIBBLES_BYTES",
    "LAN_WRITE_BYTE",
    "LAN_WRITE_BYTE_BYTES",
    "LOADING_SCREEN_PROGRESS",
    "LOADING_SCREEN_PROGRESS_BYTES",
    "LOADING_SCREEN_PROGRESS_REPORT",
    "LOADING_SCREEN_PROGRESS_RESUME",
    "LOADING_SCREEN_PROGRESS_SINK",
    "LOADING_SCREEN_PROGRESS_WINDOW",
    "LOGIC_CRC_EMIT",
    "LOGIC_CRC_EMIT_BYTES",
    "LOGIC_CRC_EMIT_RESUME",
    "LOGIC_CRC_SHROUD_XFER",
    "LOGIC_CRC_SHROUD_XFER_BYTES",
    "LOGIC_FRAMES_PER_SECOND",
    "MAP_CACHE_ASSIGN_CALL",
    "MAP_CACHE_ASSIGN_CALL_BYTES",
    "MAP_CACHE_FIELD_TABLE",
    "MAP_CACHE_FIELD_TABLE_GETTER_REF",
    "MAP_CACHE_FIELD_TABLE_PARSE_REF",
    "MAP_CACHE_PARSE_FIELDS",
    "MAP_CACHE_PARSE_FIELDS_BYTES",
    "MAP_CACHE_STOCK_FIELDS",
    "MAP_META_DATA_ASSIGN",
    "MAP_META_DATA_IS_OFFICIAL",
    "MAP_META_DATA_SORT_KEY",
    "MAP_PATH_FORMAT",
    "MAP_PREVIEW_OBSERVER_SKIPS",
    "MAX_PLAYER_COUNT",
    "MSG_CLEAR_GAME_DATA",
    "MSG_NEW_GAME",
    "NETWORK_GAME_MODES",
    "NET_CRC_INTERVAL",
    "NET_CRC_INTERVAL_GAME_INFO_CTOR",
    "NET_CRC_INTERVAL_GAME_INFO_OFFSET",
    "NET_CRC_INTERVAL_HEARTBEAT_GATE",
    "NET_CRC_INTERVAL_REPLAY_HEADER",
    "NET_CRC_INTERVAL_SKIRMISH_CLAMP",
    "NET_CRC_INTERVAL_STOCK",
    "OBJECT_HASH_ENTRY_NEXT",
    "OBJECT_HASH_ENTRY_OBJECT",
    "OVERRIDABLE_DELETE_OVERRIDES",
    "OVERRIDABLE_IS_OVERRIDE",
    "OVERRIDABLE_NEXT_OVERRIDE",
    "PLAYBACK_INSTALLS_OBSERVER",
    "RECORDER_END_BRANCH",
    "RECORDER_END_BRANCH_BYTES",
    "RECORDER_END_STOP_CALL",
    "RECORDER_END_STOP_CALL_BYTES",
    "RECORDER_END_STOP_SETUP",
    "RECORDER_END_STOP_SETUP_BYTES",
    "RECORDER_END_WRITE_CALL",
    "RECORDER_END_WRITE_CALL_BYTES",
    "RECORDER_FILE",
    "RECORDER_PLAYBACK_PATH",
    "RECORDER_GAME_MODE",
    "RECORDER_GAME_MODE_RESET",
    "RECORDER_LAST_REPLAY_NAME",
    "RECORDER_LOCAL_PLAYER_INDEX",
    "RECORDER_MODE",
    "RECORDER_MODE_GATE",
    "RECORDER_MODE_GATE_ACCEPT",
    "RECORDER_MODE_GATE_BYTES",
    "RECORDER_MODE_GATE_REJECT",
    "RECORDER_MODE_PLAYBACK",
    "RECORDER_MODE_RECORD",
    "RECORDER_NAME_CALL",
    "RECORDER_NAME_CALL_BYTES",
    "RECORDER_NAME_CALL_FINGERPRINT",
    "RECORDER_NEW_GAME_BRANCH",
    "RECORDER_NEW_GAME_BRANCH_BYTES",
    "RECORDER_RECORDED_MODES",
    "RECORDER_RESET_WRITES_GAME_MODE",
    "RECORDER_STOP_RECORDING",
    "RECORDER_WRITE_TO_FILE",
    "SIDES_INFO_DICT",
    "SIDES_INFO_SCRIPT_LIST",
    "SIDES_INFO_STRIDE",
    "SIDES_LIST_GET_SIDE_INFO",
    "SIDES_LIST_GET_SIDE_INFO_BYTES",
    "SIDES_LIST_LOAD_AI_LIBRARY_FOR_SIDE",
    "SIDES_LIST_LOAD_AI_LIBRARY_FOR_SIDE_BYTES",
    "SIDES_LIST_SIDES",
    "SIDES_LIST_SIDE_COUNT",
    "START_RECORDING",
    "START_RECORDING_MODE_ARG",
    "START_RECORDING_REPLAY_DIR",
    "STD_MAP_INT_FIND",
    "STD_MAP_ITERATOR_INCREMENT",
    "STD_MAP_NODE_VALUE",
    "TERRAIN_LOGIC_GET_GROUND_HEIGHT_SLOT",
    "TERRAIN_LOGIC_MAP_PATH",
    "THE_BUILD_ASSISTANT",
    "THE_COMMAND_SET_STORE",
    "THE_GAME_INFO",
    "THE_GAME_LOGIC",
    "THE_GAME_STATE",
    "THE_MESSAGE_STREAM",
    "THE_NETWORK",
    "NETWORK_VTABLE",
    "NETWORK_SEND_CHAT_SLOT",
    "NETWORK_SEND_CHAT",
    "NETWORK_CHAT_EVERYONE",
    "PROCESS_CHAT_TEXT",
    "PROCESS_CHAT_TEXT_BYTES",
    "PROCESS_CHAT_TEXT_RESUME",
    "PROCESS_FILE_ANNOUNCE",
    "PROCESS_FILE_ANNOUNCE_ZERO",
    "PROCESS_FILE_ANNOUNCE_ZERO_BYTES",
    "THE_NAME_KEY_GENERATOR",
    "THE_RECORDER",
    "THE_SIDES_LIST",
    "THE_SIDES_LIST_LOAD",
    "THE_SIDES_LIST_LOAD_BYTES",
    "THE_SKIRMISH_GAME_INFO",
    "THE_TERRAIN_LOGIC",
    "THE_VICTORY_CONDITIONS",
    "AIGROUP_REMOVE_NOT_OWNED_BY",
    "AIGROUP_REMOVE_NOT_OWNED_BY_BYTES",
    "AIGROUP_REMOVE_NOT_OWNED_BY_OWNER_CALL",
    "AIGROUP_REMOVE_NOT_OWNED_BY_SENDER_ESP",
    "SELF_DESTRUCT_DONE",
    "SELF_DESTRUCT_DONE_BYTES",
    "SELF_DESTRUCT_LEAVER_EBP",
    "SELF_DESTRUCT_SCRATCH_EBP",
    "SELF_DESTRUCT_TRANSFER_ARM",
    "SELF_DESTRUCT_TRANSFER_ARM_BYTES",
    "THING_FACTORY_RESET",
    "THING_FACTORY_TEMPLATE_LIST",
    "THING_TEMPLATE_NAME",
    "THING_TEMPLATE_NEXT",
    "XFER_OBJECT_COUNT_MAP",
    "XFER_OBJECT_COUNT_MAP_COUNT",
    "XFER_OBJECT_COUNT_MAP_COUNT_BYTES",
    "XFER_OBJECT_COUNT_MAP_COUNT_RESUME",
    "XFER_OBJECT_COUNT_MAP_COUNT_RESUME_BYTES",
    "XFER_OBJECT_COUNT_MAP_DONE",
    "XFER_OBJECT_COUNT_MAP_DONE_BYTES",
    "XFER_OBJECT_COUNT_MAP_KEY_NAME",
    "XFER_OBJECT_COUNT_MAP_KEY_NAME_BYTES",
    "XFER_OBJECT_COUNT_MAP_KEY_NAME_RESUME",
    "XFER_OBJECT_COUNT_MAP_KEY_NAME_RESUME_BYTES",
    "XFER_OBJECT_COUNT_MAP_LOAD_COMPARE",
    "XFER_OBJECT_COUNT_MAP_LOAD_COMPARE_BYTES",
    "XFER_OBJECT_COUNT_MAP_LOAD_INT",
    "XFER_OBJECT_COUNT_MAP_LOAD_INT_BYTES",
    "XFER_OBJECT_COUNT_MAP_LOAD_NEXT",
    "XFER_OBJECT_COUNT_MAP_LOAD_NEXT_BYTES",
    "XFER_OBJECT_COUNT_MAP_NEXT",
    "XFER_OBJECT_COUNT_MAP_NEXT_BYTES",
    "XFER_OBJECT_COUNT_MAP_UNKNOWN_BRANCH",
    "XFER_OBJECT_COUNT_MAP_UNKNOWN_BRANCH_BYTES",
    "XFER_OBJECT_COUNT_MAP_UNKNOWN_THROW",
    "XFER_OBJECT_COUNT_MAP_UNKNOWN_THROW_BYTES",
    "XFER_SAVE_VTABLE",
    "GAME_LOGIC_PAUSED",
    "GAME_LOGIC_SCHEDULE_UPDATE",
    "GAME_LOGIC_SCHEDULE_ABSOLUTE_CANDIDATE",
]

BUILD = "RotWK 2.01.2614.37001"
IMAGE_BASE = 0x00400000
# The `MSG_LOGIC_CRC` emitter in `GameLogic::update`, per `docs/message-stream.md` section 1. Two
# paths compute the frame CRC into `edi` (`0x0062E7CE` and `0x0062E7F4`) and both converge here,
# so a hook at this join sees the value on every route to it. `0x0062E7E2` jumps to exactly this
# address and nothing in the function targets the five bytes after it, so the six displaced bytes
# can be taken whole.
LOGIC_CRC_EMIT = 0x0062E7FD
LOGIC_CRC_EMIT_BYTES = bytes.fromhex("8b0d9863de00")  # mov ecx, [TheMessageStream]
LOGIC_CRC_EMIT_RESUME = 0x0062E803
# `mov eax, [TheShroudManager]` in the CRC producer (`0x00625886`): fog of war is already in the
# sync hash, so `binary-attest` only has to cover clients whose code, not state, differs.
LOGIC_CRC_SHROUD_XFER = 0x00625983
LOGIC_CRC_SHROUD_XFER_BYTES = bytes.fromhex("a15843de00")
CRC_EXCLUDE_SHROUD_FLAG = 0x00DE87BF
# `GameLogic`'s out-of-sync declaration and the byte it latches (0 until declared at `0x00629106`,
# never cleared) - what an observer polls. See `docs/desync-detection.md`.
DESYNC_DECLARE = 0x006290C7
DESYNC_DECLARED_OFFSET = 0x1BC
# The per-frame CRC self-check that writes `CLIENT_DESYNC_<name>.txt`. Unreachable on a retail
# build: its gate's only writer is an orphaned command-line handler (`docs/headless.md` section 5).
DESYNC_FILE_WRITER = 0x006CF681
DESYNC_VERIFY_CLIENT_CRC_FLAG = 0x00DE87C5
# `NetCRCInterval`, the `MSG_LOGIC_CRC` heartbeat cadence: 100 on retail, since only an orphaned
# handler writes it. Three sites read it, so changing the initialiser is enough. See
# `docs/desync-debug.md`.
NET_CRC_INTERVAL = 0x00DA1880
NET_CRC_INTERVAL_STOCK = 100
# `mov eax, [TheGameInfo]` / `mov ecx, [eax+0xC]` / `div ecx` in `GameLogic::update`: the frame is
# divided by the interval and the heartbeat goes out on a zero remainder. **There is no zero
# guard** - an interval of 0 faults on the logic thread on the first frame - which is the reason
# `desync-debug` refuses one.
NET_CRC_INTERVAL_HEARTBEAT_GATE = 0x0062E714
# Where `GameInfo::+0xC` (the per-match copy the gate above divides by) comes from: the constructor
# at `0x00801AE1`, unclamped, and the skirmish re-seed at `0x0077ED5D`, which clamps to at most
# 100. Both read `NET_CRC_INTERVAL`.
NET_CRC_INTERVAL_GAME_INFO_CTOR = 0x00801AE1
NET_CRC_INTERVAL_GAME_INFO_OFFSET = 0x0C
NET_CRC_INTERVAL_SKIRMISH_CLAMP = 0x0077ED5D
# `mov ecx, [NetCRCInterval]` in the recorder's header writer, stored to `recorder+0xEC0` - the
# `crc_interval` field of a `.rep`. A recording made by a patched build carries the patched
# cadence here, which is how `sage_replay` sees it.
NET_CRC_INTERVAL_REPLAY_HEADER = 0x0077D260
# The desync focus frame: -1 when unset, else a heartbeat on every frame of the window ending on it.
# See `docs/desync-debug.md` section 3.
DESYNC_FOCUS_FRAME = 0x00DA62EC
DESYNC_FOCUS_FRAME_UNSET = 0xFFFFFFFF
DESYNC_FOCUS_FRAME_GATE = 0x0062E736
# The declaration filter. When set, `DESYNC_DECLARE` reports a desync **only** if it happens on
# exactly `DESYNC_FOCUS_FRAME` - a filter, not a trigger. Left at 0 the message box and the latch
# behave normally, which is what a focus frame used only to steer the heartbeat wants.
DESYNC_FOCUS_FRAME_FILTER_FLAG = 0x00DE87CA
# `-deepCRC`: a second route through the emitter (`0x0062E774`) that logs the CRC's constituents
# into a named sink. **The sink is a growable heap buffer, not a file** - written by `0x00A15F27`,
# opened against the `Debug` named-channel registry at `[0x00DF1F40]` that no shipping config
# drains - so enabling this buys a per-frame allocation and no log. Recorded so the next reader
# does not re-derive that; see `docs/desync-debug.md` section 4.
DESYNC_DEEP_CRC_FLAG = 0x00DE87C6
# `-liteCRC`: while it is set (the plain emitter sets it per call) the nine `-x<Subsystem>CRC`
# exclusions are ignored, which is why they are inert on retail. See `docs/desync-debug.md` section
# 5.
CRC_LITE_FLAG = 0x00DE87C7
# Subsystem singletons. Each address holds a *pointer to* the object, not the object; they are
# registered by name at startup, which is how they were found (see `docs/engine-globals.md`
# for the full 88).
THE_GAME_LOGIC = 0x00DE412C
THE_MESSAGE_STREAM = 0x00DE6398
THE_NAME_KEY_GENERATOR = 0x00DD90E4
THE_COMMAND_SET_STORE = 0x00DE7744
THE_GAME_STATE = 0x00DE4AD4
THE_RECORDER = 0x00DE7CD8
# The network singleton, null in single-player and in replays (`docs/render-rate.md`). Created at
# `0x0065E1B0`; its constructor (`0x0065D86D`) stores `NETWORK_VTABLE`. `sendChat` is the slot
# the in-game chat box's Send handler calls (`0x008ED215`): thiscall `(UnicodeString text, Int
# playerMask)`, `ret 8`, the string taken by value and destroyed by the callee. The mask has one
# bit per `GameInfo` slot; the message is relayed to every connection and each client shows it
# when its own bit is set, the sender included (`ConnectionManager::sendChat`, `0x008D5BA5`).
THE_NETWORK = 0x00DE4468
NETWORK_VTABLE = 0x00C0C1F8
NETWORK_SEND_CHAT_SLOT = 0x68
NETWORK_SEND_CHAT = 0x0065DF98
NETWORK_CHAT_EVERYONE = 0xFF
# `ConnectionManager::processChat` (`0x008D54D1`), which every chat line goes through - remote ones
# from the network command switch (`0x008D742D`), the sender's own from `sendChat`. Here the
# command's text has just been copied out (`call 0x008DA4CB`, the `UnicodeString *` in `eax`); next
# it is formatted as `[%ls] %ls` with the sender's name and shown. Five bytes, no branch into them.
PROCESS_CHAT_TEXT = 0x008D54F9
PROCESS_CHAT_TEXT_BYTES = bytes.fromhex("8bf8ff760c")  # mov edi, eax / push [esi+0xc]
PROCESS_CHAT_TEXT_RESUME = 0x008D54FE
# `ConnectionManager::processFileAnnounce` (`0x008D7019`), the lobby map transfer's announce:
# stores the file's name and recipient mask by file ID, then for each of the eight slots writes
# that slot's progress for the file - 0 when the slot is in the mask, 100 when not. The progress
# maps (`+0x12150`, one `std::map<UnsignedShort, Int>` per slot, 0xC apart) are also written by
# `processFile` (`0x008D6EA1`, the receiver's own entry to 100) and `processFileProgress`
# (`0x008D6BDD`, the maximum of the old and reported value). `ZERO` is the masked branch's store
# through the `operator[]` result (`0x008D6A70`, which inserts new keys at 0); the host runs the
# handler on itself inside `sendFileAnnounce` (`0x008D70F5`) before anything is sent.
PROCESS_FILE_ANNOUNCE = 0x008D7019
PROCESS_FILE_ANNOUNCE_ZERO = 0x008D70BD
PROCESS_FILE_ANNOUNCE_ZERO_BYTES = bytes.fromhex("832000")  # and dword ptr [eax], 0
THE_BUILD_ASSISTANT = 0x00DE8200
THE_VICTORY_CONDITIONS = 0x00DE89AC
# The lobby description of the running game (`TheGameInfo`, whichever flavour is live) and the
# skirmish menu's own, which the skirmish screen also assigns to the first (`0x006309BF`).
THE_GAME_INFO = 0x00DE892C
THE_SKIRMISH_GAME_INFO = 0x00DE8930
# `GameInfo::m_map`, an `AsciiString` holding the map path as it appears in the metadata `M=`
# field (`maps/map mp westfold`). `getMap` (`0x00627692`) is a plain copy of it, and `setMap`
# (`0x00801C46`) writes it, so a cave can read the member instead of constructing a copy it
# would then have to destroy. An `AsciiString` is one pointer; the characters begin at `+8`,
# and a null pointer is the empty string.
GAME_INFO_MAP = 0x40
# `GameInfo`'s remaining layout and `GameSlot`, recovered in `docs/game-info.md`. The slot array
# is eight pointers into the object's own tail (`0xDC + i * 0x1B8`, which runs exactly to the end
# of the object), and the options block is what the skirmish menu fills and what a `-file`
# auto-start leaves at -1 - including the starting resources, whose unset value leaves every
# player one short of a fortress.
GAME_INFO_SIZE = 0xE9C
GAME_INFO_SLOT_ARRAY = 0x18
GAME_INFO_SLOT_COUNT = 8
GAME_INFO_SLOT_DATA = 0xDC
GAME_INFO_MAP_CRC = 0x44
GAME_INFO_MAP_SIZE = 0x48
GAME_INFO_OPTIONS = 0x5C
GAME_INFO_STARTING_RESOURCES = 0x70
# The header fields `ParseAsciiStringToGameInfo` commits, named by the key each is parsed from
# (`docs/game-info.md` §7). `GAME_TYPE` (`GT`) is the first dword of what §4 calls the options
# block - its setter re-seeds the rules from it - and `RULES` (`GR`) is the ten dwords after it,
# copied in with one `memcpy`, so `GAME_INFO_STARTING_RESOURCES` is rule 4. `MAP_CONTENTS_MASK`
# is the hex prefix of `M=`, and `SI`'s meaning is unknown: -1 in every replay.
GAME_INFO_MAP_CONTENTS_MASK = 0x4C
GAME_INFO_SEED = 0x50
GAME_INFO_SI = 0x58
GAME_INFO_GAME_TYPE = 0x5C
GAME_INFO_RULES = 0x60
GAME_INFO_RULES_COUNT = 10
#: Rule 1, the lobby's `RULE:ClanGame` checkbox (default 0). Only an online clan match shows it:
#: `MpGameSetup`'s constructor hides it everywhere else (`GAME_RULES_CLAN_GAME_HIDE`), and no
#: simulation code reads it - a scan of every `[TheGameInfo]` load followed by a `+0x60..+0x70`
#: access finds rules 2, 3 and 4 and the stats string's rule 0, never this one. It travels with the
#: other rules: the `GR` string, so `Skirmish.ini`, the LAN game info and replay headers.
GAME_INFO_RULE_CLAN_GAME = 0x64
#: Rule 3, the lobby's `RULE:CommandPointFactor` (default 100): a percentage the command-point
#: hard cap is scaled by in `COMMAND_POINTS_INIT_FACTOR`, and nothing else in the simulation reads
#: it. Edain relabels its seven values as game modes. See `docs/command-point-override.md`.
GAME_INFO_COMMAND_POINT_FACTOR = 0x6C
GAME_INFO_GSID = 0x88
#: The lobby's rule-combo tables, read by `AptMpGameRules`. `0x00960A10(ruleSet)` answers a
#: NULL-padded array of descriptors - `GAME_RULES_COMBOS_MP` for rule set 0 (skirmish, LAN, online),
#: whose length `0x00960A46` hard-codes as 2. A descriptor is `{Int rule, {const char *label, Int
#: value} *options, Int count, Int defaultIndex}`. The combo is built from it at
#: `GAME_RULES_POPULATE` (label, value as item data), and a value maps back to a selection by
#: matching item data, so the option list is the only place the choices exist.
GAME_RULES_COMBOS_MP = 0x00DB77BC
GAME_RULES_COMMAND_POINT_FACTOR = 0x00C82578
GAME_RULES_COMMAND_POINT_FACTOR_BYTES = bytes.fromhex(
    "03000000"  # rule 3
    "4025c800"  # options -> GAME_RULES_COMMAND_POINT_FACTOR_OPTIONS
    "07000000"  # count
    "02000000"  # default index (100)
)
GAME_RULES_COMMAND_POINT_FACTOR_OPTIONS = 0x00C82540
#: The seven `{label, value}` pairs: ThirdX 33, HalfX 50, 1X 100, 2X 200, 4X 400, 8X 800, 100X
#: 10000. A label is a string-table key, fetched with the value as its format argument, and the
#: default entry gets `VALUE:Default` appended.
GAME_RULES_COMMAND_POINT_FACTOR_OPTIONS_BYTES = bytes.fromhex(
    "5828c80021000000"
    "4c28c80032000000"
    "4028c80064000000"
    "3428c800c8000000"
    "2828c80090010000"
    "1c28c80020030000"
    "1028c80010270000"
)
GAME_RULES_COMMAND_POINT_FACTOR_COUNT = 7
#: Rule set 0's first combo, `RULE:InitialResources`: the starting money `Player::init` gives every
#: player from `GAME_INFO_STARTING_RESOURCES`, unclamped (`TheGlobalData`'s `DefaultStartingCash`
#: only when there is no `TheGameInfo`). `MultiplayerSettings`' `InitialCredits*` fields play no
#: part in it.
GAME_RULES_STARTING_RESOURCES = 0x00C825E0
GAME_RULES_STARTING_RESOURCES_BYTES = bytes.fromhex(
    "04000000"  # rule 4
    "8825c800"  # options -> GAME_RULES_STARTING_RESOURCES_OPTIONS
    "0b000000"  # count
    "02000000"  # default index (1000)
)
GAME_RULES_STARTING_RESOURCES_OPTIONS = 0x00C82588
#: The eleven `{label, value}` pairs, all labelled `GAME_RULES_VALUE_LABEL`: 500, 750, 1000, 1200,
#: 1400, 1600, 1800, 2000, 2500, 3000, 4000.
GAME_RULES_STARTING_RESOURCES_OPTIONS_BYTES = bytes.fromhex(
    "0428c800f4010000"
    "0428c800ee020000"
    "0428c800e8030000"
    "0428c800b0040000"
    "0428c80078050000"
    "0428c80040060000"
    "0428c80008070000"
    "0428c800d0070000"
    "0428c800c4090000"
    "0428c800b80b0000"
    "0428c800a00f0000"
)
GAME_RULES_STARTING_RESOURCES_COUNT = 11
#: `"VALUE:Value"` in `.rdata`, the string-table key Initial Resources labels its entries with.
GAME_RULES_VALUE_LABEL = 0x00C82804
GAME_RULES_POPULATE = 0x00986B1C
#: The rules' string-table labels, ten `const char *` by rule (`0x00960B14` reads a checkbox's or
#: combo's title here): `RULE:AllowCustomHeroes`, `RULE:ClanGame` (`GAME_RULES_CLAN_GAME_LABEL`),
#: `RULE:AllowRingHeroes`, `RULE:CommandPointFactor`, ... The checkboxes of rule set 0 are
#: `{Int rule, Bool default}` at `0x00C82528` (rule 0, 1), `0x00C82530` (rule 2, 1) and
#: `0x00C82538` (rule 1, 0), bound in that order to the movie's `RuleCheckBox_0..2`.
GAME_RULES_NAMES = 0x00DB7794
GAME_RULES_CLAN_GAME_LABEL = 0x00C82904
#: In `MpGameSetup`'s constructor: `test byte [ebx+0x3a4], 0x40` / `jne` over `push 3` / `push 1` /
#: `call 0x00986A5C` - every screen but an online clan one sets rule 1's checkbox state to 3, which
#: the binder (`0x00986873`) skips, so the gadget is left hidden. The `jne`.
GAME_RULES_CLAN_GAME_HIDE = 0x0084532C
GAME_RULES_CLAN_GAME_HIDE_BYTES = bytes.fromhex("750f")
# `ParseAsciiStringToGameInfo(GameInfo *, AsciiString, bool keepNames)`, cdecl; the string is passed
# by value and destroyed by the callee. Nothing is committed unless the whole string parses.
GAME_INFO_PARSE = 0x00802DBA
GAME_INFO_PARSE_ENTRY = bytes.fromhex("b8ca90b900")
#: The parser's key strings, in the order they sit in `.rdata` - which is also how a build whose
#: parser moved is refused, since nothing else references this run.
GAME_INFO_PARSE_KEYS = 0x00C4E73C
#: Right after the parser's commit copies `GR`'s ten ints into the `GameInfo` (`memcpy(info+0x60,
#: local, 0x28)` at `0x00803B57`): `add esp, 0xc` / `jmp` to the shared tail. `esi` points at the
#: rules here, so `[esi + 4*rule]` is a rule. Every `GR` source - `Skirmish.ini`, a lobby string, a
#: replay header - passes this point. Eight bytes, two whole instructions, nothing branches in.
GAME_INFO_PARSE_RULES_COPIED = 0x00803B5C
GAME_INFO_PARSE_RULES_COPIED_BYTES = bytes.fromhex("83c40ce958ffffff")
GAME_INFO_PARSE_RULES_COPIED_RESUME = 0x00803ABC
GAME_INFO_PARSE_KEYS_BYTES = (
    b"SI\x00\x00GT\x00\x00GSID\x00\x00\x00\x00GR\x00\x00SD\x00\x00MS\x00\x00%X\x00\x00MC\x00\x00"
)
# The three map setters, each `__thiscall` with one stack argument and `ret 4`; `setMap`'s is an
# `AsciiString` by value, which it destroys. `setMapCRC` and `setMapSize` store the value and then
# consult `TheMapCache`, so a cave restoring them calls the setter rather than writing the field.
GAME_INFO_SET_MAP = 0x00801C46
GAME_INFO_SET_MAP_CRC = 0x0080298E
GAME_INFO_SET_MAP_SIZE = 0x00802A49
# `GameSlot`, `0x1B8` bytes. The three `ORIGINAL_` fields mirror their counterparts - the lobby's
# requested-versus-granted pair - and every sample taken has them equal. `MAP_PLAYER` is an
# `AsciiString` reading `Player_<START_POS + 1>`: it binds a seat to the map-side player that owns
# the pre-placed objects at that start position, and it follows the start position rather than the
# slot index.
GAME_SLOT_SIZE = 0x1B8
GAME_SLOT_STATE = 0x04
GAME_SLOT_ACCEPTED = 0x08
GAME_SLOT_COLOR = 0x0C
GAME_SLOT_START_POS = 0x10
GAME_SLOT_START_POS_GRANTED = 0x14
GAME_SLOT_PLAYER_TEMPLATE = 0x18
GAME_SLOT_TEAM = 0x1C
GAME_SLOT_ORIGINAL_COLOR = 0x24
GAME_SLOT_ORIGINAL_START_POS = 0x28
GAME_SLOT_ORIGINAL_PLAYER_TEMPLATE = 0x2C
GAME_SLOT_NAME = 0x30
GAME_SLOT_MAP_PLAYER = 0x34
# The `LivingWorldPlayer` id this seat plays in a War of the Ring session, in the unidentified
# span `docs/game-info.md` leaves at `+0x4C`-`+0x9F`. `GameLogic::buildSidesFromGameInfo`
# (`0x00627C82`) and the living-world message router (`0x006BE766`) both hand it to
# `LIVING_WORLD_FIND_PLAYER_BY_ID`, which is what identifies it. -1 in a game with no living
# world, where that lookup returns NULL immediately.
GAME_SLOT_LIVING_WORLD_PLAYER_ID = 0x4C
# `GameSlot::m_isOccupied` and its setter. A seat at 0 gets no side or player from
# `buildSidesFromGameInfo`; 1 is an ordinary value (`0x006277A4` sets all eight slots).
GAME_SLOT_IS_OCCUPIED = 0x1AC
GAME_SLOT_SET_IS_OCCUPIED = 0x00625171
# `GameSlot::m_playerTemplate` is negative for a seat that is not playing a faction, and
# `buildSidesFromGameInfo` keys the whole observer path off that sign: the side is named
# `Observer_%d` (`0x00627C74`) and built with `FactionObserver` (`0x00627E25`) rather than an
# indexed `PlayerTemplate`. -2 specifically is what `GameLogic::startNewGame` tests at
# `0x0062FE9C` before granting full-map vision.
GAME_SLOT_OBSERVER_TEMPLATE = -2
# `GameInfo::getSlot(i)` - `__thiscall`, one stack argument, `ret 4`. Bounds-checked to
# 0..`GAME_INFO_SLOT_COUNT`-1 and returns NULL outside it, so a cave can walk the array without
# its own guard.
GAME_INFO_GET_SLOT = 0x00800B55
# The LAN lobby's binary `GameInfo` - the payload of `MSG_GAME_OPTIONS_PACKED` (type 0x13, the
# host's broadcast, sent at `0x0084C4D8`) and of the game announce (type 1, `0x00989E20`). Both
# are written by `LAN_GAME_INFO_PACK(GameInfo*, buf, 0x186)` and read back by
# `LAN_GAME_INFO_PARSE`. Each seat's colour and template share one byte, through
# `LAN_PACK_NIBBLES` - `((a - c) << 4) - d + b`, called as `(colour, template, -1, -2)` - and
# `LAN_UNPACK_NIBBLES(byte, -1, -2, &colour, &template)`, both cdecl. So the wire holds 16
# templates, -2..13, and a larger index carries into the colour nibble. Derived in
# `docs/lobby-faction-byte.md`.
LAN_GAME_INFO_PACK = 0x0084A976
LAN_GAME_INFO_PARSE = 0x0084B0EC
LAN_PACK_NIBBLES = 0x009738A5
LAN_PACK_NIBBLES_BYTES = bytes.fromhex("8a4424042a44240cc0e0042a44241002442408c3")
LAN_UNPACK_NIBBLES = 0x009738B9
LAN_UNPACK_NIBBLES_BYTES = bytes.fromhex(
    "558bec8a45088b4d148ad0c0ea0488118b5518240f88028a450c00018a451000025dc3"
)
#: The packer's one-byte writer, `(cursor, byte, end) -> cursor`, cdecl: it appends the low byte
#: of its second argument when it fits before `end` and returns the cursor unchanged when not.
LAN_WRITE_BYTE = 0x0084A537
LAN_WRITE_BYTE_BYTES = bytes.fromhex("ff74240c8d44240c6a0150ff742410e86affffff83c410c3")
#: The packer's two seat arms, human then AI, each from `mov ecx, [esi+0xc]` (the colour) to the
#: `call LAN_WRITE_BYTE` that writes the packed byte; that call is the last five bytes. The seat
#: is `esi` throughout and `edi` is the buffer end.
LAN_FACTION_WRITE_HUMAN = 0x0084AB40
LAN_FACTION_WRITE_HUMAN_BYTES = bytes.fromhex(
    "8b4e0c6afe89450c8b46186aff5051e8518d12008845dc57ff75dcff750ce8d4f9ffff"
)
LAN_FACTION_WRITE_AI = 0x0084ABEE
LAN_FACTION_WRITE_AI_BYTES = bytes.fromhex(
    "8b4e0c6afe89450c8b46186aff5051e8a38c12008845d457ff75d4ff750ce826f9ffff"
)
#: The parser's two seat arms, human then AI, each from the `mov ebx, eax` that takes the cursor
#: past the packed byte to the `call LAN_UNPACK_NIBBLES`, the last five bytes. `ebx` is the
#: cursor, `[ebp+LAN_PARSE_CURSOR_EBP]` its last checked value and `[ebp+LAN_PARSE_END_EBP]` the
#: end of the payload; the colour and template land in two signed bytes the code after the call
#: range-checks with `movsx`.
LAN_FACTION_READ_HUMAN = 0x0084B44A
LAN_FACTION_READ_HUMAN_BYTES = bytes.fromhex(
    "8bd883c40c3b5dec0f865d0500003b5df00f87540500008d45e6508d45e4506afe6affff7598895dece841841200"
)
LAN_FACTION_READ_AI = 0x0084B741
LAN_FACTION_READ_AI_BYTES = bytes.fromhex(
    "8bd883c40c3b5dec0f86660200003b5df00f875d0200008d45e5508d45e3506afe6affff759c895dece84a811200"
)
#: The next field each arm reads (the start position), from `ebx` and checked against the cursor
#: slot - which is why advancing both past a second byte is all the parser needs.
LAN_FACTION_READ_NEXT_HUMAN = 0x0084B4DB
LAN_FACTION_READ_NEXT_HUMAN_BYTES = bytes.fromhex("ff75f08d45e85053e858f1ffff")
LAN_FACTION_READ_NEXT_AI = 0x0084B7D2
LAN_FACTION_READ_NEXT_AI_BYTES = bytes.fromhex("ff75f08d45cc5053e861eeffff")
#: Each parser arm handing the seat its template, once both bounds have passed:
#: `push edi` (the template byte, sign-extended) / `mov ecx, esi` (the seat) /
#: `call GAME_SLOT_SET_PLAYER_TEMPLATE`. The call is the last five bytes.
LAN_FACTION_SET_TEMPLATE_HUMAN = 0x0084B4D3
LAN_FACTION_SET_TEMPLATE_HUMAN_BYTES = bytes.fromhex("578bcee87f77fbff")
LAN_FACTION_SET_TEMPLATE_AI = 0x0084B7CA
LAN_FACTION_SET_TEMPLATE_AI_BYTES = bytes.fromhex("578bcee88874fbff")
LAN_PARSE_CURSOR_EBP = -0x14
LAN_PARSE_END_EBP = -0x10
#: The host's `MSG_REQUEST_JOIN` handler (`LANAPI` method, `ret 8`; derived in
#: `docs/multi-instance.md`). It takes a request as addressed to it when the request's target
#: (`msg+0x1E`) equals its own address's **IP** (`LAN_REQUEST_JOIN_TARGET_TEST`, `jne` to
#: `LAN_REQUEST_JOIN_IGNORE`). It then denies with reason 8 (`LAN:ErrorGameGone`, "Game has already
#: started") at `LAN_REQUEST_JOIN_DENY_GONE` if it is not hosting: in the LAN lobby (`lan+0x41`), no
#: game (`lan+0x44`), or slot 0 not itself. Each `LAN_REQUEST_JOIN_NOT_HOSTING` entry is
#: `(VA of the test, its bytes ending in that jcc rel32)`.
LAN_REQUEST_JOIN_HANDLER = 0x0098A7F1
LAN_REQUEST_JOIN_TARGET_TEST = 0x0098A81C
LAN_REQUEST_JOIN_TARGET_TEST_BYTES = bytes.fromhex("8b4d088b491e3b080f85f3060000")
LAN_REQUEST_JOIN_IGNORE = 0x0098AF1D
LAN_REQUEST_JOIN_DENY_GONE = 0x0098AE92
LAN_REQUEST_JOIN_NOT_HOSTING = (
    (0x0098A83B, bytes.fromhex("807e41000f854d060000")),  # cmp byte [esi+0x41], 0 / jne
    (0x0098A845, bytes.fromhex("8b464485c00f8442060000")),  # mov eax, [esi+0x44] / test / je
    (0x0098A863, bytes.fromhex("e814e1cbff84c00f8422060000")),  # call <slot 0 is me> / test / je
)
#: `GameLogic::startNewGame`'s Random-faction pool: a loop over every template index that
#: collects the playable ones (`cmp byte [esi+0x151], 0` / `je <next>`, index in `[ebp-0x10]`),
#: which each Random slot then draws from after its start position's restrictions filter it.
#: `..._RESUME` is the push onto the pool, `..._SKIP` the loop's next-index edge.
GAME_START_RANDOM_POOL = 0x0062D4D4
GAME_START_RANDOM_POOL_BYTES = bytes.fromhex("80be5101000000740c")
GAME_START_RANDOM_POOL_RESUME = 0x0062D4DD
GAME_START_RANDOM_POOL_SKIP = 0x0062D4E9
GAME_START_RANDOM_POOL_INDEX_EBP = -0x10
#: Where `startNewGame` gives a Random slot the template it drew - `push esi` / `mov ecx, ebx` /
#: `call GameSlot::setPlayerTemplate` - with the slot in `ebx` and the template in `esi`, which
#: the code after it keeps using. The slot's own template is still the Random sentinel here.
GAME_START_RANDOM_ASSIGN = 0x0062D71C
GAME_START_RANDOM_ASSIGN_BYTES = bytes.fromhex("568bcbe836551d00")
GAME_START_RANDOM_ASSIGN_RESUME = 0x0062D724
#: Where `startNewGame` reads each occupied slot's template into `esi` - `mov esi, [ebx+0x18]` /
#: `jmp <the Random pass>` - with the slot in `ebx`. Anything still negative there but Observer is
#: drawn by the Random pass that follows.
GAME_START_SLOT_TEMPLATE = 0x0062D52C
GAME_START_SLOT_TEMPLATE_BYTES = bytes.fromhex("8b7318e906020000")
GAME_START_SLOT_TEMPLATE_RESUME = 0x0062D73A
#: The Random draw itself, once per Random slot: the slot's candidates are a copy of the pool,
#: `std::vector<Int>` at `[ebp-0x28]`/`[ebp-0x24]`, already filtered by its start position, and
#: the draw is `pool[GameLogicRandomValue(0, 1000) % size]`. `..._DRAW` is the `mov esi, end` /
#: `mov edi, begin` that opens it - reached from both filters' skips, so it is the last point
#: where the candidates are final - and the slot is `[ebp-0x1C]` throughout.
GAME_START_RANDOM_DRAW = 0x0062D6D8
GAME_START_RANDOM_DRAW_BYTES = bytes.fromhex("8b75dc8b7dd8")
GAME_START_RANDOM_DRAW_RESUME = 0x0062D6DE
GAME_START_RANDOM_CANDIDATES_EBP = -0x28
GAME_START_RANDOM_SLOT_EBP = -0x1C
#: `GameSlot::setPlayerTemplate(Int)`, `__thiscall`, `ret 4`.
GAME_SLOT_SET_PLAYER_TEMPLATE = 0x00802C5A
#: Its observer test, `cmp [ebp+8], -2 / pop edi / jg <keep>`: a template of -2 *or below* has the
#: seat's start position cleared (`+0x10`, `+0x14` = -1) as an observer's. The `jg`, one byte.
GAME_SLOT_SET_TEMPLATE_OBSERVER_JG = 0x00802D55
#: The LAN host applying a client's `PlayerTemplate` request, `edi` the template asked for:
#: `cmp edi, -2 / jl <refuse>`, `(window va, window, resume, refuse)`. The third
#: `GAME_SLOT_TEMPLATE_BOUNDS` site opens it.
GAME_SLOT_REQUEST_TEMPLATE_CHECK = (
    0x0064A271,
    bytes.fromhex("83fffe0f8c7d010000"),
    0x0064A27A,
    0x0064A3F7,
)
#: `GameLogicRandomValue(lo, hi, file, line)`, cdecl: the synchronised generator, `lo..hi`
#: inclusive. `file` is only read when the random log is on, but must be a real string; the draw
#: `startNewGame` makes passes `GAME_LOGIC_SOURCE_FILE`.
GAME_LOGIC_RANDOM_VALUE = 0x006D328E
GAME_LOGIC_SOURCE_FILE = 0x00BFD400
#: The lower bound on a slot's template, -2 (Observer), in each reader that takes one from outside
#: the screen: the lobby string parser (twice), the LAN host applying a client's request, and the
#: two LAN packet readers. A template below it is refused - the whole string, the request, the
#: packet.
GAME_SLOT_TEMPLATE_BOUNDS = (
    (0x0080351C, bytes.fromhex("83f8fe")),
    (0x0080385B, bytes.fromhex("83f8fe")),
    (0x0064A271, bytes.fromhex("83fffe")),
    (0x0084B4A6, bytes.fromhex("807de6fe")),
    (0x0084B79D, bytes.fromhex("807de5fe")),
)
#: The lobby string parser's template check in each slot arm, `cmp eax, -2 / pop ecx /
#: mov [ebp-0x28], eax / jl <reject>`, with `eax` what `atoi` read from the faction field:
#: `(window va, window, resume, reject)`. The first two `GAME_SLOT_TEMPLATE_BOUNDS` sites open
#: these windows.
GAME_INFO_PARSE_TEMPLATE_CHECKS = (
    (0x0080351C, bytes.fromhex("83f8fe598945d80f8c8a010000"), 0x00803529, 0x008036B3),
    (0x0080385B, bytes.fromhex("83f8fe598945d80f8c5d010000"), 0x00803868, 0x008039C5),
)
#: The setup screen's map preview numbering its start positions: `cmp [slot+0x18], -2` then
#: `jle <skip>` - skipping observers by "-2 or below". The `jle` of each.
MAP_PREVIEW_OBSERVER_SKIPS = (0x007053E2, 0x0070545B)
# `GameSlot::m_state`. 1, 2 and 6 are the values observed; the display name at `GAME_SLOT_NAME`
# reads "Closed" and "Easy" against the first two, which is what names them. `GameSlot::isHuman`
# (`0x008009A7`) is exactly `m_state == 6`. The rest are read out of `GAME_INFO_PARSE`, which maps
# the slot letters straight onto them: `O` 0, `X` 1, `CE`/`CM`/`CH`/`CB` 2-5 and `H` 6.
GAME_SLOT_STATE_OPEN = 0
GAME_SLOT_STATE_CLOSED = 1
GAME_SLOT_STATE_EASY_AI = 2
GAME_SLOT_STATE_MEDIUM_AI = 3
GAME_SLOT_STATE_HARD_AI = 4
GAME_SLOT_STATE_BRUTAL_AI = 5
GAME_SLOT_STATE_LOCAL_HUMAN = 6
GAME_MESSAGE_APPEND_INTEGER = 0x007111E5
# The loading screen's progress update. `[this + 0x88]` is the `GameInfo *` that
# `LoadScreen::init` stores at `0x0081CB2D`; its vtable `+0x34` is `getLocalSlotNum()`, and the
# report is `(localSlot, percent)` (`ret 8`, `percent` pushed early). A menu-less start has no
# `TheGameInfo`, so `init` returns before the store and this dereferences null; the engine treats
# the same member as nullable at `0x0081C5C4`, whose whole body clears it. The twenty-four bytes
# run to a resume point two nearby branches already target.
LOADING_SCREEN_PROGRESS = 0x0081C64A
LOADING_SCREEN_PROGRESS_BYTES = bytes.fromhex("8b8e880000008b0157ff50348b0d2c41de0050e82c9ee0ff")
LOADING_SCREEN_PROGRESS_RESUME = 0x0081C662
LOADING_SCREEN_PROGRESS_WINDOW = 0x88
LOADING_SCREEN_PROGRESS_SINK = 0x00DE412C
LOADING_SCREEN_PROGRESS_REPORT = 0x0062648E
# `MAX_PLAYER_COUNT`. Every per-player array the engine embeds is this wide; see
# `docs/max-player-count.md` for why it cannot be raised.
MAX_PLAYER_COUNT = 20
# The id-space stores (`TheUpgradeCenter`, `TheThingFactory`, `TheSpecialPowerStore`,
# `TheScienceStore`) are described in `docs/live-object-model.md` sections 3b and 3c.
# `TheTerrainLogic` and its `getGroundHeight(x, y, normal)` vtable slot: thiscall, returns in `st0`,
# callee cleans twelve bytes (read off `Object::getHeightAboveTerrain`, `0x0070BC6E`).
THE_TERRAIN_LOGIC = 0x00DE4690
TERRAIN_LOGIC_GET_GROUND_HEIGHT_SLOT = 0x18
# The loaded map's path, an `AsciiString` (`maps\<name>\<name>.map`). Found live in a `-file`
# match, where both `GameInfo` globals are still null: `TheGameState`, `TheRecorder` and the
# hot-key manager hold the same string, but this is the object the map was loaded into. Its
# writer is not traced statically.
TERRAIN_LOGIC_MAP_PATH = 0x4C
# `GameLogic::update`, the per-logic-frame callback. It is virtual and has no call xrefs, so a hook
# should assert that the vtable slot below still names it.
GAME_LOGIC_UPDATE = 0x0062E4E8
GAME_LOGIC_UPDATE_VTABLE_SLOT = 0x00BD85C4
GAME_LOGIC_UPDATE_ENTRY = bytes.fromhex("b8da41b800")  # mov eax, 0xB841DA - exactly 5 bytes
# `GameLogic::m_frame`, the logic-frame counter. It is what the recorder stamps every replay
# chunk with (`RecorderClass::writeToFile` reads it, not the message), so anything writing a
# chunk of its own has to use the same source to land on the same timecode.
GAME_LOGIC_FRAME = 0x40
# Native RotWK accessor 0x0090F92C and GameEngine caller 0x006329D4.
GAME_LOGIC_PAUSED = 0x124
GAME_TEXT_FORMAT_SLOT = 0x44
# `MSG_CLEAR_GAME_DATA`, which ends a recording. It has thirteen emitters, so hook its consumer (the
# recorder), not an emitter.
CLEAR_GAME_DATA = 0x00625E36
MSG_CLEAR_GAME_DATA = 0x1D
# `MSG_NEW_GAME` - the message that starts one. Its first integer argument is the game mode,
# and it is the only thing that ever starts a recording: `RecorderClass::updateRecord`'s
# `0x1E` branch is `startRecording`'s single caller.
MSG_NEW_GAME = 0x1E
# The `MSG_NEW_GAME` modes the stock recorder accepts: the two network modes. A skirmish is mode 2,
# which is why it is not recorded. See `docs/skirmish-replay.md`.
RECORDER_RECORDED_MODES = (1, 5)
GAME_MODE_SKIRMISH = 2
# `RecorderClass`: `m_mode` is 0 record / 1 playback / 2 none, and `m_file` the `FILE*` for both.
# `writeToFile` writes the chunk format `sage_replay.ReplayChunk` parses.
RECORDER_MODE = 0x1C
RECORDER_MODE_RECORD = 0
RECORDER_MODE_PLAYBACK = 1
RECORDER_FILE = 0x10
# `m_currentReplayFilename`, a `UnicodeString`: during playback, the full path of the replay being
# played (read live 2026-11-01 while playing back `Replays\Game 4.BfME2Replay`). Generals marks it
# valid during playback only, so it is not read as the recording's path.
RECORDER_PLAYBACK_PATH = 0x20
RECORDER_WRITE_TO_FILE = 0x0077D8FC
# `RecorderClass::m_gameMode`. Do not read it inside `startRecording`, whose `reset()` overwrites it
# with 9 first; read its mode argument instead (`START_RECORDING_MODE_ARG`).
RECORDER_GAME_MODE = 0xED4
RECORDER_GAME_MODE_RESET = 9
RECORDER_RESET_WRITES_GAME_MODE = 0x0077D7D2
# `RecorderClass::startRecording(arg1, gameMode, arg2, arg3)`: thiscall, `ret 0x10`, `ebp` frame.
# Its arguments go into the header's trailing block, so `[ebp+0x0C]` is the recorded mode.
START_RECORDING = 0x0077EA03
START_RECORDING_MODE_ARG = 0x0C
# `startRecording`'s local `UnicodeString` holding `getReplayDir()` (`<UserDataDir>\Replays\`,
# built at `0x0077EA28` and created on disk at `0x0077EA3C`), still the bare directory when the
# name call at `RECORDER_NAME_CALL` runs: the name and extension are appended at `0x0077EA8E`.
START_RECORDING_REPLAY_DIR = -0x2C
# `updateRecord`'s `MSG_NEW_GAME` branch, the engine's whole decision to record. The nine-byte
# whitelist tail at `..._MODE_GATE` is all that stands between a skirmish and a recording.
RECORDER_NEW_GAME_BRANCH = 0x0077F8D1
RECORDER_NEW_GAME_BRANCH_BYTES = bytes.fromhex(
    "83f81e0f859d000000558bcee8bc13f9ff8b0083f8040f84f000000083f807"
    "0f84e70000008b0d2c41de0083b914010000030f85d400000033db433bc37409"
)
RECORDER_MODE_GATE = 0x0077F910
RECORDER_MODE_GATE_BYTES = bytes.fromhex("83f8050f85c4000000")  # cmp eax,5 / jne 0x0077F9DD
RECORDER_MODE_GATE_ACCEPT = 0x0077F919  # fall through: start the recording
RECORDER_MODE_GATE_REJECT = 0x0077F9DD  # the function epilogue: record nothing
# `startRecording`'s call to the helper naming the file `Last Replay`, so each recording overwrites
# the last. The helper has a second caller, the replay-save dialog's copy source
# (`REPLAY_SAVE_SOURCE_NAME_CALL`): patch this call site, not the helper.
RECORDER_LAST_REPLAY_NAME = 0x0077DEFD
RECORDER_NAME_CALL = 0x0077EA45
RECORDER_NAME_CALL_BYTES = bytes.fromhex("e8b3f4ffff")  # call 0x0077DEFD
RECORDER_NAME_CALL_FINGERPRINT = bytes.fromhex("8d45ec50e8b3f4ffff5933db8d7e144350")
# `updateRecord`'s `MSG_CLEAR_GAME_DATA` branch, where every ending converges. Its `writeToFile`
# call (`0x0077F98B`) is the last point to append before the end marker, with the file open.
RECORDER_END_BRANCH = 0x0077F977
RECORDER_END_BRANCH_BYTES = bytes.fromhex("83f81d7525396f107416830d0c57da00ff568bcf")
RECORDER_END_WRITE_CALL = 0x0077F98B
RECORDER_END_WRITE_CALL_BYTES = bytes.fromhex("e86cdfffff")  # call 0x0077D8FC
RECORDER_STOP_RECORDING = 0x0077D8C8
# The branch's `stopRecording` call: after the end marker, before the file closes.
# `replay-annotations` hooks it because `replay-outcome` owns the `writeToFile` call.
RECORDER_END_STOP_CALL = 0x0077F992
RECORDER_END_STOP_CALL_BYTES = bytes.fromhex("e831dfffff")  # call 0x0077D8C8
RECORDER_END_STOP_SETUP = 0x0077F990
RECORDER_END_STOP_SETUP_BYTES = bytes.fromhex("8bcf")  # mov ecx, edi
# `TheGameLogic` predicates for "does the observer machinery apply": multiplayer; also a replay of
# one; also skirmish. See `docs/observer-switch.md`.
IS_MULTIPLAYER_GAME = 0x00441B7C
IS_MULTIPLAYER_OR_ITS_REPLAY = 0x0062541E
IS_MULTIPLAYER_OR_ITS_REPLAY_BYTES = bytes.fromhex(
    "e859c7e1ff84c075298b0dd87cde0085c97422e8efba180083f8017518a1d8"
    "7cde008b80d40e000083f801740583f8057503b001c332c0c3"
)
IS_MULTIPLAYER_OR_SKIRMISH_OR_ITS_REPLAY = 0x00625456
IS_MULTIPLAYER_OR_SKIRMISH_OR_ITS_REPLAY_BYTES = bytes.fromhex(
    "568bf1e81ec7e1ff84c0753783be1001000002742e8b0dd87cde0085c97428"
    "e8abba180083f801751ea1d87cde008b80d40e000083f802740a83f8017405"
    "83f8057504b0015ec332c05ec3"
)
GAME_LOGIC_IS_IN_GAME = 0x00441B60
# Where playback makes the observer the local player: `cmp [TheGameLogic+0x110], 3` - the
# playback game mode - then `setLocalPlayer(findPlayerWithNameKey("ReplayObserver"))` and
# `ControlBar+0x218 = getNthPlayer(TheRecorder+0xECC)`, the recorded local player. Mode 3 is
# mode 3 whatever was recorded, which is why a skirmish replay already gets a working observer
# seat and only the bar above is missing.
PLAYBACK_INSTALLS_OBSERVER = 0x006283D1
RECORDER_LOCAL_PLAYER_INDEX = 0xECC
# `MessageStream::appendMessage(GameMessage::Type)` is virtual, at this vtable offset, and
# returns the new `GameMessage *`.
APPEND_MESSAGE_VTABLE_SLOT = 0x48
# The logic rate in frames per second - **5**, not the 30 four bytes above it at 0x00D9F60C,
# which is the client rate. Seconds become logic frames through this, read from the global rather
# than baked in.
LOGIC_FRAMES_PER_SECOND = 0x00D9F608
# `GameMessage::append*Argument`, indexed by `sage_replay.OrderArgumentType`. All are thiscall
# (ecx = the GameMessage) taking one stack argument, and clean it themselves (`ret 4`).
# Position, ScreenPosition, ScreenRectangle and WideChar take the *address* of their data;
# the rest take the value.
ARG_APPENDERS = (
    0x007111E5,  # 0  Integer
    0x007110EA,  # 1  Float
    0x00711104,  # 2  Boolean
    0x0071111A,  # 3  ObjectId
    0x00711130,  # 4  DrawableId
    0x00711146,  # 5  TeamId
    0x0071115C,  # 6  Position         (by pointer, 3 floats)
    0x00711179,  # 7  ScreenPosition   (by pointer, 2 dwords)
    0x00711197,  # 8  ScreenRectangle  (by pointer, 4 dwords)
    0x007111B5,  # 9  Timestamp
    0x007111CB,  # 10 WideChar         (by pointer, one 16-bit unit)
)
#: `TheGameEngine`'s vtable slot that takes a frame-rate cap - `0x0066F0FD`, `mov [ecx+0xC], eax`
#: / `ret 4`. Shell movies raise the cap while they play; `CreditsExit` restores it from
#: `GLOBAL_DATA + GLOBAL_DATA_FPS_LIMIT` on the way out, and so does this patch's exit arm.
#: `docs/render-rate.md` §2 derives the slot.
GAME_ENGINE_SET_FPS_SLOT = 0x48
GAME_CLIENT_DRAW = 0x00648861
GAME_CLIENT_DRAW_BYTES = bytes.fromhex("8b0d1844de008b01ff5030")
# `GameData`'s `Bool` and `AsciiString` field parsers. `LivingWorldCampaignOverrride`'s row names
# the `Bool` parser for an `AsciiString` field. See `docs/living-campaign/living-world-campaign.md`.
GAME_DATA_BOOL_PARSER = 0x0042E558
GAME_DATA_ASCIISTRING_PARSER = 0x0042EE5E
GAME_DATA_SHELL_MAP_NAME_ROW = 0x00C00500  # the anchor proving the AsciiString parser's address
#: `std::map<int, T>::find(const int *key)` - thiscall, `ret 4`. The key is at node `+0x10` and
#: the value at `+0x14`; a missing key returns the map's head node, whose value is all zeroes.
STD_MAP_INT_FIND = 0x006B4E57
# Who is fighting the battle the engine is loading a map for. Derived in
# `docs/living-campaign/mp-battle-participation.md`, which also carries the evidence for the two
# vector layouts below - both are read straight out of the accessors the engine ships,
# `0x007F6403` (member count) and `0x007F5D2B` (member at).

#: `TheGameLogic`'s living-world session type, distinct from `m_gameMode` at `+0x110`. 0 is the
#: strategic map, 1 a multiplayer battle, 2 a single-player one and 3 everything that is not a
#: living-world session at all - `0x0062602B` maps the first three onto a game mode and leaves 3
#: alone, and `0x00610A21` answers "in a living-world battle" for {1, 2}.
GAME_LOGIC_LIVING_WORLD_TYPE = 0x114
GAME_LOGIC_LIVING_WORLD_TYPE_MP_BATTLE = 1
#: `TheSidesList`, the singleton the map's sides are read into and the skirmish sides parked in.
#: `+0x3c`/`+0x40` are the live sides (`SidesInfo`, stride `0x60`); `+0x7c0`/`+0x7c4` the skirmish
#: sides `SidesList::prepareForMP` (`0x0073193d`) moves everything but neutral, `PlyrCivilian` and
#: `PlyrCreeps` into. Derived in `docs/skirmish-ai-fallback.md`.
THE_SIDES_LIST = 0x00DE77A0
#: One instruction that loads it, inside `Player::initFromDict` - so asserting these bytes proves
#: the global *and* that the function around the hooks is this build's.
THE_SIDES_LIST_LOAD = 0x006B0DC1
THE_SIDES_LIST_LOAD_BYTES = bytes.fromhex("8b0da077de00")
#: `SidesList::getSideInfo(Int)` - `__thiscall`, `ret 4`, bounds-checked against `+0x3c`, returns
#: `this + 0x40 + i * 0x60` or NULL. The index is a *sides* index, which is what `Player+0x54`
#: holds: `PlayerList::newGame` walks the sides in order and hands each one to `initFromDict`.
SIDES_LIST_GET_SIDE_INFO = 0x00602F20
SIDES_LIST_GET_SIDE_INFO_BYTES = bytes.fromhex("8b44240485c0")
#: The `Dict` inside a `SidesInfo`. `PlayerList::newGame` passes `&sideInfo->m_dict` as
#: `initFromDict`'s argument, so the player's own side dict is reachable both ways.
SIDES_INFO_DICT = 0x04
#: `SidesList::loadAILibraryForSide(Int)` - `__thiscall`, `ret 4`. Builds the loader's temporaries
#: and calls the per-side loader at `0x0073161c`, which reads `playerAIType` off that side's dict,
#: resolves it through `TheAIPlayerTypeStore` (`0x00DE3D5C`) and merges the named `LibraryMap`'s
#: scripts into the side. **The stock image never calls it** - it is the single-side sibling of the
#: whole-list `0x007318a1` that `prepareForMP` uses, which is exactly what a per-player load needs.
SIDES_LIST_LOAD_AI_LIBRARY_FOR_SIDE = 0x007318F4
SIDES_LIST_LOAD_AI_LIBRARY_FOR_SIDE_BYTES = bytes.fromhex("b89202b900e8")
#: The `StaticNameKey` for `playerAIType`, the side-dict key naming a `PlayerAIType` block. Its
#: bytes are the empty key plus the pointer to the literal at `0x00C1FB20`.
KEY_PLAYER_AI_TYPE = 0x00DA2FA4
KEY_PLAYER_AI_TYPE_BYTES = bytes.fromhex("0000000020fbc100")
# quiet-exit: suppress the shutdown-assert minidump.
# The engine's own "Game crash" assert (`DEBUG_CRASH_EXCEPTION_CODE`) fires during a normal
# shutdown; the unhandled-exception filter catches it and writes a minidump, so closing the game
# leaves a `.dmp` every time. `quiet-exit` gates the filter's dump call on `m_quitting`, so the
# artifact is written for a real in-game fault and not for a clean quit.

#: `TheGameEngine` - the singleton pointer variable, not the object. `[GAME_ENGINE]` is the
#: `GameEngine *` (`0x04b750d8` in a shutdown dump). Its `+0x10` byte is `m_quitting`, the flag the
#: main loop reads at `0x00639EC6` (`cmp byte [esi+0x10], bl`) to decide whether to keep running;
#: `docs/render-rate.md` §2 derives both. Set true by `GameEngine::setQuitting` (`0x0093D255`,
#: `mov byte [ecx+0x10], 1 ; ret`) when the app is asked to exit, and stays true through teardown.
GAME_ENGINE = 0x00DE4324
#: `m_quitting`'s offset on the `GameEngine`: a byte, nonzero once the process is on its way out.
GAME_ENGINE_QUITTING = 0x10
#: `m_maxFPS`, the frame cap the main loop paces itself to: `0x0063A19C` loads it (`fild dword
#: [esi+0xc]`) and spins each iteration out to `1000 / cap` ms, and nothing else sets the pace.
#: Its source is `GLOBAL_DATA + GLOBAL_DATA_FPS_LIMIT`, pushed in through `GAME_ENGINE_SET_FPS_SLOT`
#: at `0x00779DCF`. `docs/render-rate.md` §2 derives it.
GAME_ENGINE_MAX_FPS = 0x0C
#: `TheGameLogic::findObjectByID` - `__thiscall`, `ret 4`, NULL for an id nothing holds.
GAME_LOGIC_FIND_OBJECT_BY_ID = 0x00449681
GAME_LOGIC_FIND_OBJECT_BY_ID_ENTRY = bytes.fromhex("837c24040074148d")
# The sub-frame pacing block, derived in `docs/interpolation-alpha.md`. `GameEngine::update`
# advances a counter once per rendered frame and ends a logic frame when it passes the wrap, and
# the render path interpolates transforms across the gap with an alpha recomputed on every
# sub-frame. `docs/render-rate.md` §3 derives the surrounding loop.

#: `TheGameEngine+0x34` - the sub-frame counter, reset to 1 by the wrap at `0x0063264A`.
GAME_ENGINE_SUB_FRAME = 0x34
#: `TheGameEngine+0x38` - the alpha's denominator. The constructor (`0x0063A4DE`) leaves it at 1
#: and the recompute at `0x0063260F` sets it to `clientRate / logicRate`, so it is 1 until the
#: first logic frame ends.
GAME_ENGINE_SUB_FRAME_RATIO = 0x38
#: `TheGameEngine+0x3C` - the interpolation alpha, read by seven render sites.
GAME_ENGINE_ALPHA = 0x3C
#: The catch-up loop's escape (`docs/render-rate.md` §3.4). Stock derives `clientRate / logicRate`
#: here and skips the loop when it is 6 or more, which on a 30 fps client it always is. The Edain
#: and AotR binaries replace those seven bytes with `mov eax, 2` / `jmp 0x00632ABB`, so the loop
#: runs one iteration every logic frame and its `inc dword [ebp+0x34]` at `0x00632AC0` steps the
#: sub-frame counter past 1 before any client code can observe it.
CATCHUP_ESCAPE = 0x00632A9B
CATCHUP_ESCAPE_ALWAYS_RUNS = bytes.fromhex("b802000000eb19")
#: The `-mod` pipeline: `GAME_ENGINE_INIT` loads the subsystem legend and `GameData.ini` before
#: `-mod` is mounted. See `docs/mod-load-order.md`.
GAME_ENGINE_INIT = 0x0063AD4F
GAME_ENGINE_INIT_GLOBAL_DATA_CALL = 0x0063AFA4
GAME_ENGINE_INIT_GLOBAL_DATA_CALL_BYTES = bytes.fromhex("e85bb4ffff")
GAME_ENGINE_INIT_MOD_CALL = 0x0063AFB2
GAME_ENGINE_INIT_MOD_CALL_BYTES = bytes.fromhex("e88dfa1700")
#: `GameMain(argc, argv)`. From inside `init`, its arguments are at `[ebp+0x14]`/`[ebp+0x18]`;
#: `init`'s own `[ebp+8]`/`[ebp+0xC]` are reused as scratch.
GAME_MAIN = 0x006443B0
GAME_MAIN_BYTES = bytes.fromhex("e83ed9dbffff742408a32443de00ff7424088b108bc8ff5238")
GAME_MAIN_ARGC = 0x14
GAME_MAIN_ARGV = 0x18
#: The mid-session map swap, as `LivingWorldLogic::startCampaign` performs it. See
#: `docs/map-transition.md`.
GAME_LOGIC_START_NEW_GAME = 0x0077948E
GAME_LOGIC_LOAD_MAP = 0x006314CD
GAME_LOGIC_BUILD_WORLD = 0x0062F91A
MAP_PATH_FORMAT = 0x00BF51B4
#: `GameState::registerSnapshot(AsciiString name, Snapshot *obj, int list)` - appends a
#: `{name, snapshot}` pair to a list at `this + 0x10 + list*4`. `0x006DF904` registers
#: `CHUNK_ScriptEngine` against `THE_SCRIPT_ENGINE + 0xC`; `0x006DFCA5` is the load-side twin.
#: The chunk's own byte layout is decoded by `sage_save.chunks.decode_script_engine`.
GAME_STATE_REGISTER_SNAPSHOT = 0x006DF45B
STD_MAP_NODE_VALUE = 0x18
STD_MAP_ITERATOR_INCREMENT = 0x00423EA0
GAME_LOGIC_CREATE_OBJECT = 0x00625841
#: The live script tree, derived in `docs/script-debugger.md` §2. `SidesList` holds
#: `SIDES_LIST_SIDE_COUNT` sides from `SIDES_LIST_SIDES` on, `SIDES_INFO_STRIDE` apart, and each
#: `SidesInfo` **embeds** its `ScriptList` at `SIDES_INFO_SCRIPT_LIST`. Side `i` is player `i`: the
#: per-frame driver walks both lists with one index.
SIDES_LIST_SIDE_COUNT = 0x3C
SIDES_LIST_SIDES = 0x40
SIDES_INFO_STRIDE = 0x60
SIDES_INFO_SCRIPT_LIST = 0x08
#: `GameLogic::m_gameMode`. `GameLogic::isInMultiplayerGame` (`0x00441B7C`) is membership of
#: `NETWORK_GAME_MODES`; 3 is replay playback. Derived in `docs/observer-switch.md`.
GAME_LOGIC_GAME_MODE = 0x110
NETWORK_GAME_MODES = (1, 5)
# An INI keyword is matched by exact compare, so anything the parser could never match is a typo


# The `MapCache` block and the lobby map list (`docs/map-list-symbols.md`).
#: The `MapCache` field-parse table: 24 rows. Offsets are into a parse-time temporary.
MAP_CACHE_FIELD_TABLE = 0x00C7FAE8
#: The table's only two references, each the imm32 of one instruction: the getter's
#: `mov eax, 0xc7fae8` and the `push 0xc7fae8` that hands it to `INI_PARSE_FIELDS`. Repointing
#: both is what moves the table, and having exactly two is what makes moving it cheap.
MAP_CACHE_FIELD_TABLE_GETTER_REF = 0x0093B447
MAP_CACHE_FIELD_TABLE_PARSE_REF = 0x0093BA81
#: `parseMapCacheDefinition`'s `call INI_PARSE_FIELDS`. Hooked to clear the pending symbol before
#: a block's fields are read, which is what stops a `mapSymbol` on a block whose entry is then
#: rejected - a missing file, an empty name - from leaking into the next block.
MAP_CACHE_PARSE_FIELDS = 0x0093BA8C
MAP_CACHE_PARSE_FIELDS_BYTES = bytes.fromhex("e8ef20afff")
#: `call MapMetaData::operator=` on the entry `MapCache::insert` just returned - the last thing
#: `parseMapCacheDefinition` does to a block, and the first moment the *stored* entry exists. The
#: insert is `ret 4` and leaves the source pointer on the stack as this call's argument, so the
#: cave has to re-push it rather than tail-jump.
MAP_CACHE_ASSIGN_CALL = 0x0093BCE4
MAP_CACHE_ASSIGN_CALL_BYTES = bytes.fromhex("e8798ddcff")
#: `MapMetaData::operator=` itself - `__thiscall`, one stack argument, `ret 4`, returning the
#: destination in `eax`. It copies `+0xF4` from the source, which is why the symbol is written
#: after it and not before.
MAP_META_DATA_ASSIGN = 0x00704A62
#: The two `MapMetaData` offsets this patch reads: the sort/icon key, and the `isOfficial` byte
#: whose only job in the stock engine is to set bit 15 of that key.
MAP_META_DATA_SORT_KEY = 0xF4
MAP_META_DATA_IS_OFFICIAL = 0x26
#: The 24 stock rows, `(keyword, offset into the parse temporary)`, in table order. Checked
#: before the table is copied, so a build whose table is not this one fails loudly rather than
#: having a row appended to whatever is there.
MAP_CACHE_STOCK_FIELDS = (
    ("isOfficial", 0x28),
    ("isMultiplayer", 0x1C),
    ("isScenarioMP", 0x1D),
    ("extentMin", 0x00),
    ("extentMax", 0x0C),
    ("numPlayers", 0x18),
    ("fileSize", 0x34),
    ("fileCRC", 0x38),
    ("timestampLo", 0x2C),
    ("timestampHi", 0x30),
    ("displayName", 0x20),
    ("description", 0x24),
    ("supplyPosition", 0x00),
    ("techPosition", 0x00),
    ("Player_1_Start", 0x3C),
    ("Player_2_Start", 0x48),
    ("Player_3_Start", 0x54),
    ("Player_4_Start", 0x60),
    ("Player_5_Start", 0x6C),
    ("Player_6_Start", 0x78),
    ("Player_7_Start", 0x84),
    ("Player_8_Start", 0x90),
    ("InitialCameraPosition", 0x9C),
    ("PlayerPosition", 0x00),
)
#: `TheGameLogic`'s object-id hash: a bucket array from `+0xB8` to `+0xBC`, each bucket a chain of
#: `{next, ObjectID, Object *}` entries. Walked by the lookup `findObjectByID` reaches
#: (`0x006B4E8F`, on the table header at `+0xB4`): bucket `id % count`, then `next` until the id
#: matches. Ids past the bucket count share a bucket, so a full walk has to follow `next`.
GAME_LOGIC_OBJECT_BUCKETS_BEGIN = 0xB8
GAME_LOGIC_OBJECT_BUCKETS_END = 0xBC
OBJECT_HASH_ENTRY_NEXT = 0x00
OBJECT_HASH_ENTRY_OBJECT = 0x08
#: `mov eax, [ecx+4]` / `mov eax, [eax+edx*4]` / ... / `cmp [eax+4], esi` / `mov eax, [eax]` - the
#: bucket index and chain walk that fix the entry layout above.
GAME_LOGIC_OBJECT_HASH_WALK = 0x006B4EA6
GAME_LOGIC_OBJECT_HASH_WALK_BYTES = bytes.fromhex("8b41048b0490eb0739700474068b0085c075f5")

# CastlePrefab CommandButton extension, RotWK 2.01.2614.37001. Byte windows read
# from retail game.dat; see docs/castle-prefab.md for ABI and evidence boundaries.
CONTROL_BAR_EXECUTE_COMMAND_BUTTON = 0x00940435
CASTLE_COMMAND_SENDER = 0x00940AB6
CASTLE_COMMAND_SENDER_STOCK_RESUME = 0x00940ABB
CASTLE_COMMAND_SENDER_FACTORY = 0x00941A70
CASTLE_COMMAND_SENDER_EXIT = 0x00941ABB
GAME_LOGIC_DISPATCH_MESSAGE = 0x00779A3D
CASTLE_COMMAND_RECEIVER = 0x0077C324
CASTLE_COMMAND_RECEIVER_STOCK = bytes.fromhex("0f84bc0c0000")
CASTLE_COMMAND_RECEIVER_FAIL = 0x0077CFE6
CASTLE_COMMAND_RECEIVER_RESUME = 0x0077C32A
#: `MSG_DOZER_CANCEL_CONSTRUCT` (`0x41B`) in the dispatch: with the object in `esi`, after the
#: dead test, `mov ecx, esi` / `call getControllingPlayer` before the owner check. The cancel
#: refunds `Object+0x33C` (or a repairing structure's repair price) and destroys or kills it.
CANCEL_CONSTRUCT_OWNER_CHECK = 0x0077B1BF
CANCEL_CONSTRUCT_OWNER_CHECK_BYTES = bytes.fromhex("8bcee8b204f1ff")
CANCEL_CONSTRUCT_OWNER_CHECK_RESUME = 0x0077B1C6
GAME_MESSAGE_GET_ARGUMENT_DATA = 0x00710C9E
GAME_MESSAGE_GET_ARGUMENT_TYPE = 0x00710CC0
GAME_MESSAGE_COPY_CTOR = 0x00712965
GAME_MESSAGE_ARGUMENT_COUNT = 0x18
MSG_CASTLE_UNPACK = 0x43D
MSG_CASTLE_PACK = 0x43E
MSG_CASTLE_UNPACK_EXPLICIT_OBJECT = 0x43F
CASTLE_COMMAND_ANCHORS = {
    GAME_MESSAGE_COPY_CTOR: bytes.fromhex(
        "558bec83ec1453568bf1578b7d08c706fcfcc1008b471433db8946148b4710894610895e1c895e20"
        "885e18895e0c895e04895e08"
    ),
    0x0071C446: bytes.fromhex("68e0020000"),  # unchanged CommandButton allocation
    0x0075D52A: bytes.fromhex("33db"),  # stock EBX zeroing after sidecar cleanup
    INI_NEXT_TOKEN_OR_NULL: bytes.fromhex("b8420bb700e8f1f26000"),
    NAME_KEY_FROM_CSTR: bytes.fromhex("b847a8b700e8fa464f00"),
    CONTROL_BAR_EXECUTE_COMMAND_BUTTON: bytes.fromhex("b826c3ba00e8b1ca0f0083ec4853568b7508578bf9"),
    CASTLE_COMMAND_SENDER_STOCK_RESUME: bytes.fromhex("e9b00f0000"),
    CASTLE_COMMAND_SENDER_FACTORY: bytes.fromhex("8b0d9863de008b01ff5048eb3e"),
    CASTLE_COMMAND_SENDER_EXIT: bytes.fromhex("33c040e9c4e9ffff"),
    0x00940AAC: bytes.fromhex("683e040000e9ba0f0000"),
    0x00940AC0: bytes.fromhex(
        "8bcee815c7e1ff8bf085f60f84ea0f00008b0d9863de008b01683f040000ff50480fb78ee8050000"
        "518bc8e9b9040000"
    ),
    GAME_LOGIC_DISPATCH_MESSAGE: bytes.fromhex(
        "b84331b900e8a9342c0081ec100200005333db56895de88b7508"
    ),
    0x0077C2C1: bytes.fromhex(
        "8b4df0e858d7ffff8bf83bfb0f84a30d0000e8e9b70100508bcfe8c5faf0ff8bf03bf30f84fc0c00"
        "006a018bcee8f0c0010084c00f84eb0c0000538bcfe875f3f0ff508bcee867e1010084c00f84d30c"
        "00008bcfe85ef3f0ff508bcee87dd3010084c0"
    ),
    CASTLE_COMMAND_RECEIVER_RESUME: bytes.fromhex("53538bcee84afe0100e9ae0c0000"),
    0x0077C3C7: bytes.fromhex("ff7508e95cffffff"),
    GAME_MESSAGE_GET_ARGUMENT_DATA: bytes.fromhex("8b411c33d2eb0a"),
    GAME_MESSAGE_GET_ARGUMENT_TYPE: bytes.fromhex("0fb64118394424047d208b41"),
    GAME_MESSAGE_APPEND_INTEGER: bytes.fromhex("e8c9feffff8b4c240483601800894808c20400"),
}

#: The leave order, `MSG_SELF_DESTRUCT` (`0x448`), in `GAME_LOGIC_DISPATCH_MESSAGE`. See
#: `docs/shared-control-on-leave.md`. The case starts at `0x0077CA3D`; this is its `True` arm,
#: from the first instruction after the Boolean test up to `SELF_DESTRUCT_DONE`: a search for
#: the first undefeated mutual ally, `transferAssetsFromThat` onto it, and `killPlayer`. Nothing
#: outside the arm branches into it. `ebx` is 0 throughout, `esi` the message,
#: `[ebp + SELF_DESTRUCT_LEAVER_EBP]` the leaving `Player`, and the arm uses
#: `[ebp + SELF_DESTRUCT_SCRATCH_EBP]` as its loop counter.
SELF_DESTRUCT_TRANSFER_ARM = 0x0077CA56
SELF_DESTRUCT_TRANSFER_ARM_BYTES = bytes.fromhex(
    "8b0d2849de00395914895d087e798b45083b4614744a50e8dcb9f2ff8bf83bfb7438ffb70c0300008b4dece8"
    "6511f3ff83f80275258b45ecffb00c0300008bcfe85011f3ff83f80275108b0dac89de008b0157ff504084c0"
    "74138b0d2849de00ff45088b45083b41147ca3eb1a6a01ff75ec8bcfe8c92af3ff8b4dece8a5f3f2ff8b0d28"
    "49de008b45083b411475088b4dece88ff3f2ff"
)
#: Where both of the arm's paths meet: `mov ecx, [TheGameEngine]` / `call 0x006328EE`.
SELF_DESTRUCT_DONE = 0x0077CAED
SELF_DESTRUCT_DONE_BYTES = bytes.fromhex("8b0d2443de00")
SELF_DESTRUCT_LEAVER_EBP = -0x14
SELF_DESTRUCT_SCRATCH_EBP = 0x08
#: `AIGroup::removeAnyObjectsNotOwnedByPlayer(Player *)` whole - `__thiscall`, `ret 4`, `al` = 1
#: when the group emptied. The only ownership check an order passes: the dispatcher builds the
#: sender's selection as a group and filters it here, from its one caller at `0x00779B36`.
#: `..._OWNER_CALL` is the `call OBJECT_GET_CONTROLLING_PLAYER` whose result is compared with the
#: argument, which sits at `[esp + ..._SENDER_ESP]` at that `call`.
AIGROUP_REMOVE_NOT_OWNED_BY = 0x0076ED16
AIGROUP_REMOVE_NOT_OWNED_BY_BYTES = bytes.fromhex(
    "5356578bf98b47048b303bf074278b5e0885db741b8bcbe846c9f1ff3b4424108b36740c538bcfe837ffffff"
    "84c0750d3b770475d932c05f5e5bc20400b001ebf6"
)
AIGROUP_REMOVE_NOT_OWNED_BY_OWNER_CALL = 0x0076ED2D
AIGROUP_REMOVE_NOT_OWNED_BY_SENDER_ESP = 0x10


# RotWK 2.01 simulation-time evidence; see docs/slaved-update-idle.md.
GAME_LOGIC_SCHEDULE_UPDATE = 0x00850C32
GAME_LOGIC_SCHEDULE_ABSOLUTE_CANDIDATE = 0x0062B921

#: Writing a save, derived in `docs/living-campaign/wotr-save-failure.md`.
#: `GameState::saveGame(UnicodeString file, const UnicodeString &desc, int list, bool showMessage,
#: bool isAutoSave)` - `desc` is a reference (`0x006DE5FC` assigns through it); a null `file`
#: makes it pick the next free `Saved Game N`. `__thiscall` on `THE_GAME_STATE`, `ret 0x14`. It
#: opens the destination file itself (no temporary and rename), writes the 16-byte header through
#: the `XferSave` at `XFER_SAVE_VTABLE`, and runs `GAME_STATE_XFER_SAVE_DATA` inside a
#: `catch (...)` whose handler (`GAME_STATE_SAVE_CATCH`) shows `GUI:ErrorSavingGame`, closes the
#: file and returns. The build is VC++ 7.1, whose `catch (...)` also catches structured
#: exceptions, so an access violation in any snapshot's `xfer` lands there too and the partial
#: file stays on disk.
GAME_STATE_SAVE_GAME = 0x006DE498
GAME_STATE_SAVE_CATCH = 0x006DE7DD
#: `GameState::xferSaveData(Xfer *, int list)`: for each snapshot registered in `list`, write its
#: name, `beginBlock`, `xferSnapshot`, `endBlock`; then `SG_EOF`. List 0 holds every chunk and is
#: the one both the save menu and the autosave pass.
GAME_STATE_XFER_SAVE_DATA = 0x006DDF2F
#: `GameState::getSaveFileType()`: `4` on the War of the Ring map, `6` in a War of the Ring battle
#: (`LivingWorldLogic` active, and `TheGameLogic+0x114` zero or not), else the campaign and
#: skirmish types. It picks the file extension and the `GameInfo` the description is built from.
GAME_STATE_SAVE_FILE_TYPE = 0x006DCFDF
XFER_SAVE_VTABLE = 0x00C93AE0
#: `xferObjectCountMap(Xfer *, std::map<const ThingTemplate *, Int> *)`: version 1, a `u16`
#: count, then per entry the key's name (`[key+0x64]`, an `AsciiString`) and the `Int`. Saving
#: dereferences every key unchecked; loading resolves each name through
#: `THING_FACTORY_FIND_TEMPLATE` and throws at `XFER_OBJECT_COUNT_MAP_UNKNOWN_THROW` when it is
#: not a template.
XFER_OBJECT_COUNT_MAP = 0x009617A0
XFER_OBJECT_COUNT_MAP_UNKNOWN_THROW = 0x0096189B
#: Inside `XFER_OBJECT_COUNT_MAP`, register use is fixed for the whole function: `esi` the
#: `Xfer`, `ebx` the map (header node at `[ebx]`, size at `[ebx+4]`), `edi` the node when saving
#: and the entry index when loading, `[ebp-0x14]` the `u16` count, `[ebp-0x10]` the scratch `Int`.
#: `_COUNT` loads the count it writes (`mov eax, [ebx+4]` / `lea ecx, [ebp-0x14]`); `_KEY_NAME` is
#: the save loop's head, `mov eax, [edi+0x10]` / `add eax, 0x64` (the key's name), and `_NEXT` its
#: iterator step. `_UNKNOWN_THROW` (5 bytes, `push 0` / `lea eax, [ebp-0x1c]`) is reached only
#: from the load loop's `je` at `0x00961875`; `_LOAD_NEXT` is the load loop's head, `_LOAD_COMPARE`
#: its `cmp di, [ebp-0x14]` / `jb`, `_DONE` where both loops end, and `_LOAD_INT` the stock
#: `xferInt(&[ebp-0x10])` setup.
XFER_OBJECT_COUNT_MAP_COUNT = 0x009617CC
XFER_OBJECT_COUNT_MAP_COUNT_BYTES = bytes.fromhex("8b43048d4dec")
XFER_OBJECT_COUNT_MAP_COUNT_RESUME = 0x009617D2
XFER_OBJECT_COUNT_MAP_COUNT_RESUME_BYTES = bytes.fromhex("8945ec")
XFER_OBJECT_COUNT_MAP_KEY_NAME = 0x009617FC
XFER_OBJECT_COUNT_MAP_KEY_NAME_BYTES = bytes.fromhex("8b471083c064")
XFER_OBJECT_COUNT_MAP_KEY_NAME_RESUME = 0x00961802
XFER_OBJECT_COUNT_MAP_KEY_NAME_RESUME_BYTES = bytes.fromhex("508d4d08")
XFER_OBJECT_COUNT_MAP_NEXT = 0x00961827
XFER_OBJECT_COUNT_MAP_NEXT_BYTES = bytes.fromhex("57e87326acff")
XFER_OBJECT_COUNT_MAP_UNKNOWN_THROW_BYTES = bytes.fromhex("6a008d45e4")
XFER_OBJECT_COUNT_MAP_UNKNOWN_BRANCH = 0x00961875
XFER_OBJECT_COUNT_MAP_UNKNOWN_BRANCH_BYTES = bytes.fromhex("7424")
XFER_OBJECT_COUNT_MAP_LOAD_NEXT = 0x00961856
XFER_OBJECT_COUNT_MAP_LOAD_NEXT_BYTES = bytes.fromhex("8b068d4d08")
XFER_OBJECT_COUNT_MAP_LOAD_INT = 0x00961877
XFER_OBJECT_COUNT_MAP_LOAD_INT_BYTES = bytes.fromhex("8b068d4df051")
XFER_OBJECT_COUNT_MAP_LOAD_COMPARE = 0x00961893
XFER_OBJECT_COUNT_MAP_LOAD_COMPARE_BYTES = bytes.fromhex("663b7dec72bd")
XFER_OBJECT_COUNT_MAP_DONE = 0x00961834
XFER_OBJECT_COUNT_MAP_DONE_BYTES = bytes.fromhex("834dfcff")
#: The four sites `save-temp-file` hooks. `_OPEN_CALL` is `saveGame`'s
#: `call LOCAL_FILE_SYSTEM_OPEN_WIDE` with the wide path, `0x4A` and `0` on the stack; its result
#: is stored to `[ebp-0x14]` by `_FILE_STORE`. Each `_CLOSE` is `mov ecx, [ebp-0x14]` /
#: `mov eax, [ecx]` / `call [eax+8]` (`File::close`): after a completed save, in the
#: `xferSaveData` catch handler, and in the `XferSave::open` catch handler
#: (`GAME_STATE_SAVE_OPEN_CATCH`, the funclet's first instruction).
GAME_STATE_SAVE_OPEN_CALL = 0x006DE5AC
GAME_STATE_SAVE_OPEN_CALL_BYTES = bytes.fromhex("e85b5c3300")
GAME_STATE_SAVE_FILE_STORE = 0x006DE5B3
GAME_STATE_SAVE_FILE_STORE_BYTES = bytes.fromhex("8945ec")
GAME_STATE_SAVE_CLOSE_BYTES = bytes.fromhex("8b4dec8b01ff5008")
GAME_STATE_SAVE_DONE_CLOSE = 0x006DE76A
GAME_STATE_SAVE_DONE_CLOSE_RESUME = 0x006DE772
GAME_STATE_SAVE_DONE_CLOSE_RESUME_BYTES = bytes.fromhex("807d1400")
GAME_STATE_SAVE_CATCH_CLOSE = 0x006DE856
GAME_STATE_SAVE_CATCH_CLOSE_RESUME = 0x006DE85E
GAME_STATE_SAVE_CATCH_CLOSE_RESUME_BYTES = bytes.fromhex("8d4d14")
GAME_STATE_SAVE_OPEN_CATCH = 0x006DE8C6
GAME_STATE_SAVE_OPEN_CATCH_RESUME = 0x006DE8CE
GAME_STATE_SAVE_OPEN_CATCH_RESUME_BYTES = bytes.fromhex("51896514")
#: `openFile(const wchar_t *path, int access, int size)` on `LOCAL_FILE_SYSTEM` - a thunk to its
#: vtable slot `+0x8` (`0x00A187CD`, which sizes the path with `msvcr71!wcslen`), `ret 0xC`, NULL on
#: failure. Not `FILE_SYSTEM_OPEN_FILE`: no archives, no mod directory, a wide path.
LOCAL_FILE_SYSTEM_OPEN_WIDE = 0x00A1420C
LOCAL_FILE_SYSTEM_OPEN_WIDE_ENTRY = bytes.fromhex("8b0dacc9de0033c0")
#: `ThingFactory`: the templates as a singly linked list, head at `THING_FACTORY_TEMPLATE_LIST`,
#: next at `THING_TEMPLATE_NEXT`; each template's map.ini overrides chain from
#: `OVERRIDABLE_NEXT_OVERRIDE`, and `OVERRIDABLE_IS_OVERRIDE` marks one created by a `map.ini`
#: pass. `THING_FACTORY_RESET` walks the list through `OVERRIDABLE_DELETE_OVERRIDES`, which
#: deletes every template so marked - a `map.ini`-only template included - when the map ends.
THING_FACTORY_TEMPLATE_LIST = 0x0C
THING_TEMPLATE_NEXT = 0x494
THING_TEMPLATE_NAME = 0x64
OVERRIDABLE_NEXT_OVERRIDE = 0x04
OVERRIDABLE_IS_OVERRIDE = 0x08
THING_FACTORY_RESET = 0x006D120A
OVERRIDABLE_DELETE_OVERRIDES = 0x005E2E2E

#: `ThePlayerAITypeSet` and the `map.ini` pass, derived in `docs/player-ai-type-reset.md`.
#: The set is a plain vector of 16-byte records (`+0` name, `+4` the `LibraryMap`) at `+0xC`, not
#: an `Overridable` store: the `PlayerAIType` block parser (`0x00615871`) parses into a temporary
#: and swaps it over the entry of the same name, so a `map.ini` block edits the global record.
#: Its `SubsystemInterface::reset` is the bare `ret` at `PLAYER_AI_TYPE_SET_RESET`, so nothing
#: puts the global value back before the next map.
THE_PLAYER_AI_TYPE_SET = 0x00DE3D5C
PLAYER_AI_TYPE_SET_VTABLE = 0x00BFE8D0
PLAYER_AI_TYPE_SET_RESET_SLOT = 0x24
PLAYER_AI_TYPE_SET_RESET = 0x0063F3BF
#: `GameLogic`'s map-INI loader - `__thiscall`, the map's path as an `AsciiString` by value. It
#: loads `<mapdir>\map.ini` and `<mapdir>\solo.ini` with load type `INI_LOAD_CREATE_OVERRIDES`.
#: Its one caller is `GAME_LOGIC_LOAD_MAP_INI_CALL`, inside `startNewGame`; nothing branches into
#: its first five bytes (`mov eax, <SEH table>`), which is what makes them hookable.
GAME_LOGIC_LOAD_MAP_INI = 0x0062710D
GAME_LOGIC_LOAD_MAP_INI_ENTRY = bytes.fromhex("b8a33bb800")
GAME_LOGIC_LOAD_MAP_INI_RESUME = 0x00627112
GAME_LOGIC_LOAD_MAP_INI_RESUME_BYTES = bytes.fromhex("e8d95d4100")
GAME_LOGIC_LOAD_MAP_INI_CALL = 0x0062FA07
GAME_LOGIC_LOAD_MAP_INI_CALL_BYTES = bytes.fromhex("e80177ffff")
#: The `INI` parser object the loader builds on its stack for each file: constructor and destructor
#: are `__thiscall` with no arguments. The object is `0x87C` bytes (`[ebp-0xA98]` up to the path
#: buffer at `[ebp-0x21C]`); `INI_OBJECT_SIZE` rounds it to a dword-aligned stack reservation.
INI_CTOR = 0x0042CAB8
INI_CTOR_ENTRY = bytes.fromhex("b8320cb700")
INI_DTOR = 0x0042CB63
INI_DTOR_ENTRY = bytes.fromhex("b8630cb700")
INI_OBJECT_SIZE = 0x880
INI_LOAD_ENTRY = bytes.fromhex("b86a0db700")
INI_LOAD_CREATE_OVERRIDES = 2
FILE_SYSTEM_DOES_FILE_EXIST_ENTRY = bytes.fromhex("558bec81ec")
ASCII_STRING_CTOR_ENTRY = bytes.fromhex("8b54240485d2")
__all__ += [
    "ASCII_STRING_CTOR_ENTRY",
    "FILE_SYSTEM_DOES_FILE_EXIST_ENTRY",
    "GAME_LOGIC_LOAD_MAP_INI",
    "GAME_LOGIC_LOAD_MAP_INI_CALL",
    "GAME_LOGIC_LOAD_MAP_INI_CALL_BYTES",
    "GAME_LOGIC_LOAD_MAP_INI_ENTRY",
    "GAME_LOGIC_LOAD_MAP_INI_RESUME",
    "GAME_LOGIC_LOAD_MAP_INI_RESUME_BYTES",
    "INI_CTOR",
    "INI_CTOR_ENTRY",
    "INI_DTOR",
    "INI_DTOR_ENTRY",
    "INI_LOAD_CREATE_OVERRIDES",
    "INI_LOAD_ENTRY",
    "INI_OBJECT_SIZE",
    "PLAYER_AI_TYPE_SET_RESET",
    "PLAYER_AI_TYPE_SET_RESET_SLOT",
    "PLAYER_AI_TYPE_SET_VTABLE",
    "THE_PLAYER_AI_TYPE_SET",
]

#: `GameLogic::reset` - zeroes the frame counter (`0x0062D421`) among the rest, between matches and
#: before a save loads. Reached only through slot 9 of `GameLogic`'s two vtables (`0x00BD8590`, and
#: `0x00BFDB68` that its constructor at `0x0062CB42` stamps); no direct caller. `__thiscall`, `ret`.
GAME_LOGIC_RESET = 0x0062D232
GAME_LOGIC_RESET_ENTRY = bytes.fromhex("b83f41b800e8b4fc4000515153568bf1")
GAME_LOGIC_RESET_VTABLE_SLOTS = (0x00BD85B4, 0x00BFDB8C)

__all__ += [
    "GAME_LOGIC_RESET",
    "GAME_LOGIC_RESET_ENTRY",
    "GAME_LOGIC_RESET_VTABLE_SLOTS",
]

# The hero recruit order, `MSG_QUEUE_UNIT_CREATE` (`0x417`) with its leading Boolean set, from the
# click that sends it to the dispatcher case that runs it.

#: `ControlBar`'s UNIT_BUILD / REVIVE case, where it has appended the order's five arguments
#: (`isRevive`, the revive index or template id, the exit door, two Booleans) and leaves through
#: `CONTROL_BAR_EXECUTE_HANDLED`. `esi` is the message, `[ebp+8]` the `isRevive` byte and
#: `[ebp-0x18]` the revive index the button carried (`button+0xC0`). Nothing branches into it.
CONTROL_BAR_RECRUIT_SENT = 0x00940C52
CONTROL_BAR_RECRUIT_SENT_BYTES = bytes.fromhex("e9640e0000")  # jmp 0x00941abb
CONTROL_BAR_RECRUIT_IS_REVIVE_EBP = 0x08
CONTROL_BAR_RECRUIT_INDEX_EBP = -0x18
#: From the `isRevive` test to the index store, and the five appends up to the hooked `jmp`.
CONTROL_BAR_RECRUIT_INDEX = 0x00940B0E
CONTROL_BAR_RECRUIT_INDEX_BYTES = bytes.fromhex(
    "83f92e0f944508807d080074068365ec00eb0a8bcee8b4c6e1ff8945ec807d080074088bbec0000000eb03"
    "83cfff85db897de8"
)
CONTROL_BAR_RECRUIT_APPENDS = 0x00940C10
CONTROL_BAR_RECRUIT_APPENDS_BYTES = bytes.fromhex(
    "ff75088bf08bcee8e804ddff807d08008bce7405ff75e8eb080fb783e805000050e8af05ddff578bcee8a705"
    "ddffff750c8bcee8bc04ddffff75108bcee8b204ddff"
)
#: `xor eax, eax` / `inc eax` / `jmp` - the ControlBar's "command handled" return. The same
#: address as `CASTLE_COMMAND_SENDER_EXIT`.
CONTROL_BAR_EXECUTE_HANDLED = 0x00941ABB
CONTROL_BAR_EXECUTE_HANDLED_BYTES = bytes.fromhex("33c040")

#: The dispatcher's `MSG_QUEUE_UNIT_CREATE` case, from its first instruction through the reads of
#: all five arguments to the two "nothing to make" tests. Afterwards `esi` is the message, `ebx` 0,
#: `al` the fifth argument, `[ebp+8]` the producer, `[ebp-0x18]` the template (null for a revive)
#: and `[ebp+0xc]` the revive index (-1 for a unit).
QUEUE_UNIT_CREATE_CASE = 0x0077A764
QUEUE_UNIT_CREATE_CASE_BYTES = bytes.fromhex(
    "8b4df0e8b5f2ffff538bce894508e82765f9ff38188bce6a01740fe81a65f9ff8b0089450c895de8eb2f834d"
    "0cffe80765f9ff668b008b0d404ade0050e8c656f5ff3bc3740e8b48043bcb7409e83eb3ceffeb0233c08945"
    "e86a028bcee8d864f9ff8b386a038bcee8cd64f9ff8a006a048bce8845d8e8bf64f9ff395d088a000f84fc27"
    "0000"
)
#: `cmp [ebp-0x18], ebx` / `jne RESUME` / `cmp [ebp+0xc], -1` / `je GAME_LOGIC_DISPATCH_BREAK`:
#: whole instructions, entered only by falling through from the case above.
QUEUE_UNIT_CREATE_NOTHING_TEST = 0x0077A7EA
QUEUE_UNIT_CREATE_NOTHING_TEST_BYTES = bytes.fromhex("395de8750a837d0cff0f84ed270000")
#: `cmp al, bl` / `je` - the producer lookup and `queueCreateUnit` call that follow the tests.
QUEUE_UNIT_CREATE_RESUME = 0x0077A7F9
QUEUE_UNIT_CREATE_RESUME_BYTES = bytes.fromhex("3ac37410")
QUEUE_UNIT_CREATE_PRODUCER_EBP = 0x08
QUEUE_UNIT_CREATE_INDEX_EBP = 0x0C
QUEUE_UNIT_CREATE_TEMPLATE_EBP = -0x18
#: How many arguments the stock order carries; an extra one is at this index.
QUEUE_UNIT_CREATE_ARGUMENTS = 5
#: The dispatcher's shared `break`. The same address as `CASTLE_COMMAND_RECEIVER_FAIL`.
GAME_LOGIC_DISPATCH_BREAK = 0x0077CFE6
GAME_LOGIC_DISPATCH_BREAK_BYTES = bytes.fromhex("395df0")
#: `GameMessage::getArgumentType`'s answer for an integer, which `appendIntegerArgument` stores
#: (`and [eax+0x18], 0`). A missing argument answers 0xB.
GAME_MESSAGE_ARGUMENT_INTEGER = 0

__all__ += [
    "CONTROL_BAR_EXECUTE_HANDLED",
    "CONTROL_BAR_EXECUTE_HANDLED_BYTES",
    "CONTROL_BAR_RECRUIT_APPENDS",
    "CONTROL_BAR_RECRUIT_APPENDS_BYTES",
    "CONTROL_BAR_RECRUIT_INDEX",
    "CONTROL_BAR_RECRUIT_INDEX_BYTES",
    "CONTROL_BAR_RECRUIT_INDEX_EBP",
    "CONTROL_BAR_RECRUIT_IS_REVIVE_EBP",
    "CONTROL_BAR_RECRUIT_SENT",
    "CONTROL_BAR_RECRUIT_SENT_BYTES",
    "GAME_LOGIC_DISPATCH_BREAK",
    "GAME_LOGIC_DISPATCH_BREAK_BYTES",
    "GAME_MESSAGE_ARGUMENT_INTEGER",
    "QUEUE_UNIT_CREATE_ARGUMENTS",
    "QUEUE_UNIT_CREATE_CASE",
    "QUEUE_UNIT_CREATE_CASE_BYTES",
    "QUEUE_UNIT_CREATE_INDEX_EBP",
    "QUEUE_UNIT_CREATE_NOTHING_TEST",
    "QUEUE_UNIT_CREATE_NOTHING_TEST_BYTES",
    "QUEUE_UNIT_CREATE_PRODUCER_EBP",
    "QUEUE_UNIT_CREATE_RESUME",
    "QUEUE_UNIT_CREATE_RESUME_BYTES",
    "QUEUE_UNIT_CREATE_TEMPLATE_EBP",
]

#: Stock bytes for the ModelConditionModifierUpdate registration and its engine calls.
MODEL_CONDITION_MODIFIER_LOGIC_ANCHORS: dict[int, bytes] = {
    GAME_LOGIC_SCHEDULE_UPDATE: bytes.fromhex("a12c41de008b504003542408"),
    STD_MAP_ITERATOR_INCREMENT: bytes.fromhex("558bec518b450883780c0074"),
}
