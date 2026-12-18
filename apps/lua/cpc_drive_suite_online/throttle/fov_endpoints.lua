-- Absolute throttle FOV endpoints. No additive effects or captured-pose bias.
local Math = require('cpc_drive_suite_online_math')
return function(current, pedal, rest, full, speed, dt, minimum, maximum)
  rest = Math.clamp(Math.finiteNumber(rest, 60), minimum, maximum)
  full = Math.clamp(Math.finiteNumber(full, rest), minimum, maximum)
  pedal = Math.saturate(pedal)
  local target = rest + (full - rest) * pedal
  current = Math.clamp(Math.finiteNumber(current, target), minimum, maximum)
  local value = Math.expSmooth(current, target,
    Math.clamp(Math.finiteNumber(speed, 12), 0.01, 180), Math.clamp(dt, 0, 0.1))
  -- Finish exactly rather than retaining an exponential rounding tail forever.
  if math.abs(value - target) <= 0.001 then value = target end
  return Math.clamp(value, minimum, maximum), target
end
