-- bridge.lua -- the MAME-side half of the agentic-enduro bridge.
--
-- Launched by launcher.py as:
--     mame a2600 -cart roms/enduro.bin -autoboot_script mame/bridge.lua
--
-- Connects back to the Python server (already listening) and exchanges
-- newline-delimited JSON: one state packet out, one action packet in. Python
-- decides; this script only does I/O.
--
-- Ported from ../agentic-pac-man/mame/bridge.lua. The structure is unchanged: a
-- straight-line coroutine main loop, never frame callbacks, because on MAME
-- 0.289 the frame notifier keeps firing while the machine is paused (see the
-- Pac-Man file for the measurement). What differs for Enduro:
--
--   * The 2600 has 128 bytes of RAM at $80-$FF and no video RAM, so every state
--     packet carries all of it as a hex blob. There is no watch list.
--   * Inputs are a held steer (LEFT/RIGHT/NONE) and a held pedal
--     (ACCEL/BRAKE/COAST), plus a pulsed Game Reset. Accelerate is the joystick
--     button, brake is joystick back (down).
--
-- MAME's Lua API has been reshaped across releases, so everything
-- version-sensitive is feature-detected and fails loudly: silently misreading
-- memory would be far worse than refusing to start.

local HOST        = os.getenv("ENDURO_BRIDGE_HOST") or "127.0.0.1"
local PORT        = tonumber(os.getenv("ENDURO_BRIDGE_PORT") or "8900")
local MECHANISM   = os.getenv("ENDURO_BRIDGE_MECHANISM") or "block"
local FRAME_SKIP  = math.max(1, tonumber(os.getenv("ENDURO_BRIDGE_FRAME_SKIP") or "1"))
local PROTOCOL    = 1

-- Frames to hold Game Reset before releasing. A switch held forever reads as
-- stuck. Six is what the step 0 spike used to start a race.
local PULSE_FRAMES = 6

-- `pause` mechanism only: how long to wait non-yielding before pausing and
-- yielding so the window keeps redrawing.
local PAUSE_AFTER_S = tonumber(os.getenv("ENDURO_BRIDGE_PAUSE_AFTER") or "0.1")

-- Hard ceiling on one wait, so a dead peer cannot wedge MAME into a window the
-- user cannot close. Generous because a model in the loop may be slow.
local WAIT_TIMEOUT_S = tonumber(os.getenv("ENDURO_BRIDGE_WAIT_TIMEOUT") or "300")

local RAM_LO, RAM_HI = 0x80, 0xFF

-- ---------------------------------------------------------------------------
-- Minimal JSON. Hand-rolled on purpose: an -autoboot_script does not reliably
-- get MAME's plugin search path, and we control both ends of this wire.
-- ---------------------------------------------------------------------------

local function esc(s)
  s = s:gsub('[%c"\\]', function(c)
    if     c == '"'  then return '\\"'
    elseif c == '\\' then return '\\\\'
    elseif c == '\n' then return '\\n'
    elseif c == '\r' then return '\\r'
    elseif c == '\t' then return '\\t'
    else return string.format('\\u%04x', c:byte()) end
  end)
  return s
end

local encode  -- forward declaration; encode_value recurses through it

local function encode_value(v)
  local t = type(v)
  if t == "nil"     then return "null"
  elseif t == "boolean" then return v and "true" or "false"
  elseif t == "number"  then
    if v == math.floor(v) and math.abs(v) < 2^53 then return string.format("%d", v) end
    return string.format("%.17g", v)
  elseif t == "string"  then return '"' .. esc(v) .. '"'
  elseif t == "table"   then return encode(v)
  else error("cannot encode a " .. t) end
end

--- Encode a table. Arrays (t[1] present or empty) become [...]; else {...}.
encode = function(t)
  if #t > 0 or next(t) == nil then
    local parts = {}
    for i = 1, #t do parts[i] = encode_value(t[i]) end
    return "[" .. table.concat(parts, ",") .. "]"
  end
  local parts, n = {}, 0
  for k, v in pairs(t) do
    n = n + 1
    parts[n] = '"' .. esc(tostring(k)) .. '":' .. encode_value(v)
  end
  return "{" .. table.concat(parts, ",") .. "}"
end

--- Decode one *flat* JSON object of string/number/bool/null values. That is the
--- whole set of shapes Python sends.
local function decode_flat(s)
  local obj = {}
  for key, raw in s:gmatch('"([^"]+)"%s*:%s*([^,{}%[%]]+)') do
    raw = raw:gsub("^%s+", ""):gsub("%s+$", "")
    if raw:sub(1, 1) == '"' then
      obj[key] = raw:sub(2, -2)
    elseif raw == "true" then obj[key] = true
    elseif raw == "false" then obj[key] = false
    elseif raw == "null" then obj[key] = nil
    else obj[key] = tonumber(raw) or raw end
  end
  return obj
end

-- ---------------------------------------------------------------------------
-- MAME API compatibility shims
-- ---------------------------------------------------------------------------

local api = {}  -- records which variant we bound, reported in the hello packet

local function get_machine()
  if manager.machine then api.machine = "manager.machine"; return manager.machine end
  local ok, m = pcall(function() return manager:machine() end)
  if ok and m then api.machine = "manager:machine()"; return m end
  error("bridge.lua: cannot reach the machine object through this MAME's Lua API")
end

local machine = get_machine()

local function require_fn(name, fn, why)
  if fn then api[name] = "emu." .. name; return fn end
  error("bridge.lua: this MAME has no emu." .. name .. "(). " .. why)
end

local next_frame = require_fn("wait_next_frame", emu.wait_next_frame,
  "The bridge needs a yielding per-frame wait; MAME 0.289 or newer is required.")
local next_update = emu.wait_next_update or function() emu.wait(0) end
api.wait_update = emu.wait_next_update and "emu.wait_next_update" or "emu.wait(0)"

--- Verified on MAME 0.289: pause is emu.pause()/emu.unpause(), not a machine method.
local pause_emu, unpause_emu
if type(emu.pause) == "function" and type(emu.unpause) == "function" then
  api.pause = "emu.pause/emu.unpause"
  pause_emu, unpause_emu = emu.pause, emu.unpause
else
  api.pause = "none"
end

local function mame_version()
  if emu.app_version then
    local ok, v = pcall(emu.app_version)
    if ok and v then return tostring(v) end
  end
  return "unknown"
end

--- The 6507's program space. RAM is the RIOT's 128 bytes, mapped at $80-$FF.
local function get_program_space()
  local dev = machine.devices[":maincpu"]
  if not dev then error("bridge.lua: no :maincpu device; is this really a2600?") end
  local space = dev.spaces["program"]
  if not space then error("bridge.lua: :maincpu has no program space") end
  return space
end

local space = get_program_space()

--- MAME's own count of emulated frames. frame_count below counts exchanges; the
--- two agree in lockstep and drift apart in realtime, by exactly the frames that
--- went by while Python was deciding.
local screen = machine.screens[":screen"]
local function emu_frame()
  return screen and screen:frame_number() or -1
end

local function read_ram_hex()
  local out = {}
  for addr = RAM_LO, RAM_HI do
    out[#out + 1] = string.format("%02x", space:read_u8(addr))
  end
  return table.concat(out)
end

-- ---------------------------------------------------------------------------
-- Input binding. Port tags and field names measured on MAME 0.289 / a2600 in
-- the step 0 spike. Bound by exact name; a missing one is reported in hello.
-- ---------------------------------------------------------------------------

local JOY = ":joyport1:joy:JOY"
local INPUTS = {
  LEFT  = { JOY,    "P1 Left" },
  RIGHT = { JOY,    "P1 Right" },
  DOWN  = { JOY,    "P1 Down" },
  FIRE  = { JOY,    "P1 Button 1" },
  RESET = { ":SWB", "Reset Game" },
}

local fields, field_names = {}, {}
for logical, spec in pairs(INPUTS) do
  local port = machine.ioport.ports[spec[1]]
  local f = port and port.fields[spec[2]]
  fields[logical] = f
  field_names[logical] = f and (spec[1] .. " " .. spec[2]) or ""
end

-- ---------------------------------------------------------------------------
-- Socket
-- ---------------------------------------------------------------------------

local sock = emu.file("rw")
local rx = ""

do
  local target = string.format("socket.%s:%d", HOST, PORT)
  local err = sock:open(target)
  -- MAME has returned both 0 and a falsy error_condition for success.
  if err ~= nil and err ~= 0 then
    error(string.format("bridge.lua: cannot connect to %s (%s)", target, tostring(err)))
  end
end

--- Failures are swallowed: Python hangs up right after `quit`, so the farewell
--- `bye` routinely races a closed socket.
local function send(tbl)
  pcall(function() sock:write(encode(tbl) .. "\n") end)
end

local function log(level, msg)
  send({ type = "log", level = level, msg = msg })
end

--- MAME's socket reads do not block: they return "" when nothing has arrived.
local function try_read_line()
  local nl = rx:find("\n", 1, true)
  if not nl then
    local chunk = sock:read(4096)
    if chunk and #chunk > 0 then rx = rx .. chunk end
    nl = rx:find("\n", 1, true)
    if not nl then return nil end
  end
  local line = rx:sub(1, nl - 1)
  rx = rx:sub(nl + 1)
  return line
end

-- ---------------------------------------------------------------------------
-- Input application
-- ---------------------------------------------------------------------------

local STEERS = { LEFT = true, RIGHT = true, NONE = true }
local PEDALS = { ACCEL = "FIRE", BRAKE = "DOWN", COAST = false }

local held_steer = "NONE"
local held_pedal = "COAST"
local pulse = nil          -- { input = "RESET", until_frame = N }
local frame_count = 0

--- Re-applied every frame: MAME does not latch a set_value across frames
--- reliably enough to trust, and Pac-Man found the same.
local function apply_inputs()
  local function set(name, on)
    local f = fields[name]
    if f then f:set_value(on and 1 or 0) end
  end
  set("LEFT", held_steer == "LEFT")
  set("RIGHT", held_steer == "RIGHT")
  set("FIRE", PEDALS[held_pedal] == "FIRE")
  set("DOWN", PEDALS[held_pedal] == "DOWN")
  set("RESET", pulse ~= nil and pulse.input == "RESET" and frame_count < pulse.until_frame)
  if pulse and frame_count >= pulse.until_frame then pulse = nil end
end

--- Act on one decoded action packet. Returns false if Python asked us to quit.
local function apply_action(act)
  local kind = act.type
  if kind == "quit" then
    send({ type = "bye", reason = "quit requested" })
    return false
  elseif kind == "action" then
    -- Absent fields keep what is held, so a bare action is a no-op.
    if act.steer then
      if STEERS[act.steer] then held_steer = act.steer
      else log("warn", "ignoring unknown steer: " .. tostring(act.steer)) end
    end
    if act.pedal then
      if PEDALS[act.pedal] ~= nil then held_pedal = act.pedal
      else log("warn", "ignoring unknown pedal: " .. tostring(act.pedal)) end
    end
    if act.snap then
      -- A snapshot of the current screen into -snapshot_directory. Needs a
      -- video path: under -video none MAME writes nothing.
      local ok, err = pcall(function() machine.video:snapshot() end)
      if not ok then log("warn", "snapshot failed: " .. tostring(err)) end
    end
    if act.pulse then
      if act.pulse == "RESET" then
        pulse = { input = "RESET", until_frame = frame_count + PULSE_FRAMES }
      else
        log("warn", "ignoring unknown pulse: " .. tostring(act.pulse))
      end
    end
    return true
  end
  log("warn", "ignoring unknown action type: " .. tostring(kind))
  return true
end

-- ---------------------------------------------------------------------------
-- Startup handshake
-- ---------------------------------------------------------------------------

local stopped = false

-- `pause` degrades to `block` if there is nothing to pause with.
if MECHANISM == "pause" and pause_emu == nil then MECHANISM = "block" end

send({
  type         = "hello",
  protocol     = PROTOCOL,
  mame_version = mame_version(),
  game         = machine.system and machine.system.name or "unknown",
  mechanism    = MECHANISM,
  inputs       = field_names,
  api          = api,
  ram_base     = RAM_LO,
  ram_size     = RAM_HI - RAM_LO + 1,
})

if MECHANISM == "block" and os.getenv("ENDURO_BRIDGE_MECHANISM") == "pause" then
  log("warn", "no pause function in this MAME; falling back to block")
end
if MECHANISM == "realtime" then
  log("warn", "realtime mechanism: emulation keeps advancing while Python decides")
end
for logical, bound in pairs(field_names) do
  if bound == "" then log("error", "no ioport field bound for " .. logical) end
end

-- ---------------------------------------------------------------------------
-- Main loop
-- ---------------------------------------------------------------------------

local function send_state()
  send({
    type   = "state",
    frame  = frame_count,
    emu_frame = emu_frame(),
    ram    = read_ram_hex(),
    steer  = held_steer,
    pedal  = held_pedal,
    paused = machine.paused and true or false,
  })
end

--- Block until Python answers. While this coroutine runs without yielding,
--- emulation does not advance at all (measured on 0.289 in the Pac-Man project),
--- so `block` is lockstep for free. os.time(), not os.clock(): a tight spin
--- makes CPU time run ahead of wall clock.
local function await_action()
  local started = os.time()
  local paused = false

  while not stopped do
    local line = try_read_line()
    if line then
      if not apply_action(decode_flat(line)) then stopped = true end
      break
    end
    local waited = os.time() - started
    if waited > WAIT_TIMEOUT_S then
      log("error", string.format(
        "no action from Python within %.0fs; shutting the bridge down", WAIT_TIMEOUT_S))
      stopped = true
      break
    end
    if MECHANISM == "realtime" then
      next_update()
    elseif MECHANISM == "pause" and waited > PAUSE_AFTER_S then
      if not paused then pause_emu(); paused = true end
      next_update()
    end
    -- Otherwise: tight loop, no yield. Emulation stays frozen.
  end

  if paused then unpause_emu() end
end

while not stopped do
  next_frame()
  frame_count = frame_count + 1
  if frame_count % FRAME_SKIP == 0 then
    send_state()
    await_action()
  end
  -- Applied after the action lands, so it is in place for the frame that
  -- next_frame() is about to emulate.
  apply_inputs()
end

pcall(function() sock:close() end)
machine:exit()
