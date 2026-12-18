-- Steering-led lateral lift. Phase follows metres travelled, not frame count.
local M = {}
local function finite(v, fallback)
  return type(v) == 'number' and v == v and math.abs(v) < math.huge and v or fallback
end
local function clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end
function M.new() return { phase = 0, active = false, direction = 1, x = 0, y = 0, roll = 0 } end
function M.update(s, car, link, dt)
  dt = clamp(finite(dt, 0), 0, 0.05)
  local function setting(name, fallback) return finite(link['neckLateralLift' .. name], fallback) end
  local steer = clamp(finite(car.steer, 0) / math.max(setting('FullSteer', 180), 15), -1, 1)
  local deadzone = clamp(setting('Deadzone', 0.04), 0, 0.3)
  local wheel = clamp((math.abs(steer) - deadzone) / (1 - deadzone), 0, 1)
  local speed = math.abs(finite(car.speedMs, 0))
  local minSpeed = math.max(setting('MinSpeed', 5), 0)
  local fullSpeed = math.max(setting('FullSpeed', 60), minSpeed + 1)
  local speedGain = clamp((speed * 3.6 - minSpeed) / (fullSpeed - minSpeed), 0, 1)
  local active = link.neckLateralLiftEnabled and wheel > 0 and speedGain > 0
  local x, y, roll = 0, 0, 0
  if active then
    if not s.active then s.phase = 0; s.direction = steer < 0 and -1 or 1 end
    -- Reverse steering changes sweep orientation; filtering keeps pose continuous.
    s.direction = steer < 0 and -1 or 1
    s.phase = (s.phase + speed * dt / math.max(setting('CycleDistance', 12), 1)) % 1
    local lateral = math.sin(s.phase * math.pi * 2) * s.direction
    local gain = wheel * speedGain
    x = lateral * clamp(setting('Distance', 0.025), 0, 0.12) * gain
    -- Both directions rise; crossing center brings the head down to rest height.
    y = math.abs(lateral) * clamp(setting('Height', 0.012), 0, 0.06) * gain
    roll = lateral * clamp(setting('Roll', 3), -15, 15) * gain
  else s.phase = 0 end
  s.active = active
  local blend = 1 - math.exp(-clamp(setting('Response', 14), 1, 40) * dt)
  s.x, s.y, s.roll = s.x + (x - s.x) * blend, s.y + (y - s.y) * blend, s.roll + (roll - s.roll) * blend
  return s
end
return M
