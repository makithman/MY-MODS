-- One deterministic new-side / old-side / new-side yaw twitch per side change.
local M = {}
local function finite(v, fallback)
  return type(v) == 'number' and v == v and math.abs(v) < math.huge and v or fallback
end
local function clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end
function M.new() return { side = 0, active = false, elapsed = 0, output = 0 } end
function M.update(s, signal, base, link, dt)
  signal, base = finite(signal, 0), finite(base, 0)
  dt = clamp(finite(dt, 0), 0, 0.05)
  local angle = clamp(finite(link.neckYawTwitchAngle, 6), 0, 30)
  local threshold = clamp(finite(link.neckYawTwitchThreshold, 1.5), 0.2, 10)
  local side = signal > threshold and 1 or signal < -threshold and -1 or 0
  if not link.neckYawTwitchEnabled or angle <= 0 then
    s.side, s.active, s.output = side, false, base
    return base
  end
  if side ~= 0 and side ~= s.side then
    if s.side ~= 0 then
      s.active, s.elapsed = true, 0
      s.start = s.output
      s.direction = side
      s.amplitude = clamp(math.max(angle, math.abs(base), math.abs(signal)), 0, 45)
      s.duration = clamp(finite(link.neckYawTwitchDuration, 0.30), 0.08, 0.8)
    end
    s.side = side
  end
  if not s.active then s.output = base; return base end
  s.elapsed = s.elapsed + dt
  local phase = s.elapsed / s.duration * 4
  if phase >= 4 then s.active, s.output = false, base; return base end
  local extent = s.direction * s.amplitude
  local points = { s.start, extent, -extent, extent, base }
  local segment = math.floor(phase)
  local blend = phase - segment
  blend = blend * blend * (3 - 2 * blend)
  s.output = points[segment + 1] + (points[segment + 2] - points[segment + 1]) * blend
  return s.output
end
return M
