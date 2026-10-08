import hashlib, random
from concurrent.futures import ThreadPoolExecutor
from run import run, bcd

def schedule(seed):
    """Seeded idle frames before Reset, then a seeded opening steer."""
    rng = random.Random(seed)
    idle = rng.randrange(0, 120)
    r0 = 30 + idle
    steer_len = rng.randrange(0, 30)
    steer = rng.choice("LR")
    s = [(r0, r0 + 6, "RESET"), (r0 + 60, 99999, "F")]
    if steer_len:
        s.append((r0 + 60, r0 + 60 + steer_len, steer))
    return s, r0 + 60

def game_hash(seed):
    sched, race0 = schedule(seed)
    t = run(sched, race0 + 3600)
    slots = b"".join(f[0x9B - 0x80:0xA2 - 0x80] for f in t.ram[race0:race0 + 3600])
    return seed, hashlib.sha1(slots).hexdigest()[:12]

def idle_only(seed):
    rng = random.Random(seed); idle = rng.randrange(0, 120); r0 = 30 + idle
    t = run([(r0, r0 + 6, "RESET"), (r0 + 60, 99999, "F")], r0 + 60 + 3600)
    slots = b"".join(f[0x9B - 0x80:0xA2 - 0x80] for f in t.ram[r0 + 60:])
    return seed, hashlib.sha1(slots).hexdigest()[:12]

N = 30
with ThreadPoolExecutor(8) as ex:
    full = list(ex.map(game_hash, range(N)))
    idle = list(ex.map(idle_only, range(N)))
print(f"idle+steer: {len({h for _, h in full})} distinct games from {N} seeds")
print(f"idle only:  {len({h for _, h in idle})} distinct games from {N} seeds")
print(f"repeat seed 0: {game_hash(0)[1] == full[0][1]}")

# Torn-read check on the full-throttle day: BCD digits valid, quota steps by <= 1.
data = open("fullthrottle.bin", "rb").read()
frames = [data[i:i+128] for i in range(0, len(data), 128)]
bad_bcd = [i for i, f in enumerate(frames) if any((f[a-0x80] >> 4) > 9 or (f[a-0x80] & 15) > 9 for a in (0xAB, 0xAC))]
q = [bcd(f[0xAC-0x80])*100 + bcd(f[0xAB-0x80]) for f in frames]
jumps = [(i, q[i-1], q[i]) for i in range(122, len(q)) if abs(q[i] - q[i-1]) > 1]
print(f"invalid BCD frames: {len(bad_bcd)}; quota jumps >1 during race: {jumps[:5]}")
