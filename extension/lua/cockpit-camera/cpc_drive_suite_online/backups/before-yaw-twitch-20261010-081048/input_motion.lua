-- Driver-input camera motion. Reads telemetry only; never overrides controls.
local M = {}
local function finite(v, fallback)
  return type(v) == 'number' and v == v and math.abs(v) < math.huge and v or fallback
end
local function clamp(v, lo, hi) return math.max(lo, math.min(hi, v)) end
local function smooth(a, b, speed, dt) return a + (b - a) * (1 - math.exp(-speed * dt)) end
function M.new() return { ready = false, x = 0, y = 0, z = 0, yaw = 0, pitch = 0, roll = 0, pulse = 0 } end
function M.update(s, car, link, dt)
  dt = clamp(finite(dt, 0), 0, 0.05)
  if dt <= 0 then return s end
  local function setting(name, fallback) return finite(link['neck' .. name], fallback) end
  local deadzone = clamp(setting('InputMotionDeadzone', 0.02), 0, 0.2)
  local curve = clamp(setting('InputMotionCurve', 1.4), 0.3, 3)
  local function response(v)
    local a = clamp((math.abs(v) - deadzone) / (1 - deadzone), 0, 1) ^ curve
    return v < 0 and -a or a
  end
  local steer = clamp(finite(car.steer, 0) / math.max(setting('WheelFullSteer', 180), 15), -1, 1)
  local gas, brake = clamp(finite(car.gas, 0), 0, 1), clamp(finite(car.brake, 0), 0, 1)
  local hb = clamp(finite(car.handbrake, 0), 0, 1)
  -- CSP clutch telemetry is 1 when engaged; pedal depression is its inverse.
  local clutch = 1 - clamp(finite(car.clutch, 1), 0, 1)
  local strength = clamp(math.abs(finite(car.speedMs, 0)) * 3.6
    / math.max(setting('InputMotionFullSpeed', 30), 1), 0, 1)
  local x, y, z, yaw, pitch, roll = 0, 0, 0, 0, 0, 0
  local attack = clamp(setting('InputMotionAttack', 14), 1, 40)
  local release = clamp(setting('InputMotionRelease', 9), 1, 40)
  local deltaSteer = s.ready and clamp((steer - s.steer) / dt / 4, -1, 1) or 0
  local pulse = 0
  if link.neckWheelMotionEnabled then
    local load = response(steer)
    x = load * setting('WheelSway', 0) + deltaSteer * setting('WheelFlick', 0)
    yaw, roll = load * setting('WheelYaw', 0), load * setting('WheelRoll', 0)
  end
  if link.neckHandbrakeMotionEnabled then
    z = z + response(hb) * setting('HandbrakePull', 0)
    y = y + response(hb) * setting('HandbrakeLift', 0)
    yaw = yaw + response(steer) * response(hb) * setting('HandbrakeYaw', 0)
    if s.ready then pulse = pulse - math.max(s.hb - hb, 0) * setting('HandbrakeRelease', 0) end
  end
  if link.neckPedalLoadEnabled then
    z = z + response(brake) * setting('BrakeLoad', 0) - response(gas) * setting('ThrottleLoad', 0)
    pitch = pitch - response(brake) * setting('BrakePitch', 0)
    if s.ready then
      pulse = pulse + (math.max(s.gas - gas, 0) - math.max(s.brake - brake, 0)) * setting('PedalRelease', 0)
    end
  end
  if link.neckClutchMotionEnabled then
    z = z + response(clutch) * setting('ClutchTravel', 0)
    if s.ready then pulse = pulse - math.max(s.clutch - clutch, 0) * setting('ClutchEngage', 0) end
  end
  local any = link.neckWheelMotionEnabled or link.neckHandbrakeMotionEnabled
    or link.neckPedalLoadEnabled or link.neckClutchMotionEnabled
  if not any then s.pulse = 0 end
  s.pulse = clamp(s.pulse + pulse * strength, -0.12, 0.12)
  s.pulse = smooth(s.pulse, 0, release, dt)
  local targets = { x = x * strength, y = y * strength, z = z * strength + s.pulse,
    yaw = yaw * strength, pitch = pitch * strength, roll = roll * strength }
  for axis, target in pairs(targets) do
    local speed = math.abs(target) > math.abs(s[axis]) and attack or release
    s[axis] = smooth(s[axis], target, speed, dt)
  end
  s.steer, s.gas, s.brake, s.hb, s.clutch = steer, gas, brake, hb, clutch
  s.ready = true
  return s
end
return M
