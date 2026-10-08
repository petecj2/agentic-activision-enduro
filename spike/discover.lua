local out = io.open(os.getenv("SPIKE_OUT"), "w")
local function p(...) out:write(table.concat({...}, " "), "\n"); out:flush() end
local m = manager.machine
p("system", m.system.name)
for tag, dev in pairs(m.devices) do p("device", tag) end
local cpu = m.devices[":maincpu"]
for name, sp in pairs(cpu.spaces) do p("space", name) end
for tag, port in pairs(m.ioport.ports) do
  for name, f in pairs(port.fields) do p("field", tag, "|", name, "|", f.mask, f.defvalue) end
end
p("save_api", tostring(m.save_state ~= nil), tostring(m.load ~= nil), tostring(m.save ~= nil))
local mem = cpu.spaces["program"]
p("tap_api", tostring(mem.install_write_tap ~= nil))
for i = 1, 300 do emu.wait_next_frame() end
local s = {}
for a = 0x80, 0xFF do s[#s+1] = string.format("%02x", mem:read_u8(a)) end
p("ram300", table.concat(s))
p("time", tostring(m.time.seconds))
out:close()
m:exit()
