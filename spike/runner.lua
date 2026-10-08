-- runner.lua -- step 0 spike: play a scripted input schedule, log RAM every frame.
--
-- Configuration arrives through the environment (-autoboot_script takes no args):
--   SPIKE_SCHEDULE  file of lines "start end TOKENS" (frames, inclusive start,
--                   exclusive end); TOKENS is any of L R U D F RESET, joined by +
--   SPIKE_FRAMES    frames to run before exiting
--   SPIKE_RAM       output: 128 bytes ($80-$FF) per frame, appended raw
--   SPIKE_TIA       optional output: "frame addr value" per TIA audio write
--   SPIKE_SNAPS     optional: comma-separated frames to snapshot
--   SPIKE_STOP_GAMEOVER  optional: stop this many frames after $AF reads $FF
--   SPIKE_POKES     optional: "frame:addr:value,..." (hex addr/value) RAM writes,
--                   applied before that frame runs. For probing only: a poked
--                   run is not a game.
--   SPIKE_ASSIST_DAYS optional N: on days 1..N, whenever the quota is above 1,
--                   set it to 1, so the next car passed meets it the game's own
--                   way. Probing only, like SPIKE_POKES.
--
-- Lua does I/O only. Every interpretation happens in Python (spike/*.py).

local m   = manager.machine
local cpu = m.devices[":maincpu"]
local mem = cpu.spaces["program"]

local function field(port, name)
  local p = m.ioport.ports[port]
  assert(p, "no port " .. port)
  local f = p.fields[name]
  assert(f, "no field " .. name .. " on " .. port)
  return f
end

local JOY = ":joyport1:joy:JOY"
local fields = {
  L = field(JOY, "P1 Left"), R = field(JOY, "P1 Right"),
  U = field(JOY, "P1 Up"),   D = field(JOY, "P1 Down"),
  F = field(JOY, "P1 Button 1"),
  RESET = field(":SWB", "Reset Game"),
}

local schedule = {}
for line in io.lines(os.getenv("SPIKE_SCHEDULE")) do
  local s, e, toks = line:match("^(%d+)%s+(%d+)%s+(%S+)")
  if s then
    local set = {}
    for t in toks:gmatch("[^+]+") do assert(fields[t], "bad token " .. t); set[t] = true end
    schedule[#schedule + 1] = { tonumber(s), tonumber(e), set }
  end
end

local frames   = tonumber(os.getenv("SPIKE_FRAMES"))
local ram_out  = assert(io.open(os.getenv("SPIKE_RAM"), "wb"))
local stop_go  = tonumber(os.getenv("SPIKE_STOP_GAMEOVER") or "")

local snaps = {}
for f in (os.getenv("SPIKE_SNAPS") or ""):gmatch("%d+") do snaps[tonumber(f)] = true end

local frame = 0

local pokes = {}
for f, a, v in (os.getenv("SPIKE_POKES") or ""):gmatch("(%d+):(%x+):(%x+)") do
  pokes[#pokes + 1] = { tonumber(f), tonumber(a, 16), tonumber(v, 16) }
end

-- TIA audio registers AUDC0/1 AUDF0/1 AUDV0/1 sit at $15-$1A and are mirrored
-- wherever A12=0 and A7=0, so tap the whole low 4K and filter.
local tia_out, tap
if os.getenv("SPIKE_TIA") then
  tia_out = assert(io.open(os.getenv("SPIKE_TIA"), "w"))
  tap = mem:install_write_tap(0x0000, 0x0FFF, "tia_audio", function(offset, data, mask)
    if (offset & 0x1080) == 0 then
      local reg = offset & 0x3F
      if reg >= 0x15 and reg <= 0x1A then
        tia_out:write(string.format("%d %02x %02x\n", frame, reg, data & 0xFF))
      end
    end
  end)
end

local function apply(f)
  local want = {}
  for _, row in ipairs(schedule) do
    if f >= row[1] and f < row[2] then
      for t in pairs(row[3]) do want[t] = true end
    end
  end
  for t, fld in pairs(fields) do fld:set_value(want[t] and 1 or 0) end
end

local gameover_at, raced
local assist_days = tonumber(os.getenv("SPIKE_ASSIST_DAYS") or "")
while frame < frames do
  apply(frame)
  for _, pk in ipairs(pokes) do
    if pk[1] == frame then mem:write_u8(pk[2], pk[3]) end
  end
  if assist_days then
    local day, hi, lo = mem:read_u8(0xAD), mem:read_u8(0xAC), mem:read_u8(0xAB)
    if mem:read_u8(0xAF) == 0 and day >= 1 and day <= assist_days and (hi > 0 or lo > 1) then
      mem:write_u8(0xAC, 0); mem:write_u8(0xAB, 1)
    end
  end
  emu.wait_next_frame()
  local bytes = {}
  for a = 0x80, 0xFF do bytes[#bytes + 1] = string.char(mem:read_u8(a)) end
  ram_out:write(table.concat(bytes))
  if snaps[frame] then m.video:snapshot() end
  if stop_go then
    -- $AF also reads $FF in attract mode, so arm only once a race has begun.
    local go = mem:read_u8(0xAF)
    if go ~= 0xFF then raced = true end
    if raced and not gameover_at and go == 0xFF then gameover_at = frame end
    if gameover_at and frame - gameover_at >= stop_go then break end
  end
  frame = frame + 1
end

ram_out:close()
if tia_out then tia_out:close() end
m:exit()
