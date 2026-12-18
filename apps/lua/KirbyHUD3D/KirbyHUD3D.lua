--==============================================================--
-- KIRBY HUD 3D // ULTIMATE EDITION (BRIGHT NEON + GOTHIC FONT)
-- Assetto Corsa + Custom Shaders Patch
--
-- 3D car-anchored motorsport telemetry display positioned behind
-- the car with HDR-boosted neon colors, radar rings, speed rays,
-- shift-alert flare, and a selectable Gothic/Blackletter font.
--==============================================================--

local storage = ac.storage({
  enabled = true,
  offBack = 4.20,
  offUp = 0.95,
  offSide = 0.00,
  scale = 7.50,
  spacing = 1.00,
  boxWidth = 1.12,
  fovResponse = 1.00,
  smoothing = 12.0,
  speedMax = 300.0,
  driftMax = 60.0,
  flareIntensity = 1.15,
  brightness = 1.75,
  useGothicFont = true,
  showAngle = true,
  showBox = true,
  showShift = true,
  showPedals = true,
  showHeader = true,
  showFlair = true,
})

local BASE_FOV = 70
local lastError = nil
local lastClock = nil

local telemetry = {
  speed = 0,
  rpm = 0,
  rpmRatio = 0,
  throttle = 0,
  brake = 0,
  angle = 0,
}

--------------------------------------------------------------
-- helpers
--------------------------------------------------------------
local function clamp(x, a, b)
  return math.max(a, math.min(b, x))
end

local function lerp(a, b, t)
  return a + (b - a) * t
end

local function smooth(current, target, rate, dt)
  local blend = 1 - math.exp(-math.max(0.01, rate) * dt)
  return lerp(current, target, blend)
end

local function color(r, g, b, a)
  return rgbm(r, g, b, a or 1)
end

local function boost(c, mult)
  local m = mult or (storage.brightness or 1.75)
  return color(c.r * m, c.g * m, c.b * m, c.mult or 1)
end

local COLORS = {
  white   = color(1.00, 1.00, 1.00, 1),
  ice     = color(0.15, 1.00, 0.45, 1), -- electric neon green
  cyan    = color(0.75, 0.12, 1.00, 1), -- vivid neon purple
  magenta = color(1.00, 0.08, 0.72, 1), -- hot magenta
  dim     = color(0.32, 0.12, 0.52, 1),
  faint   = color(0.20, 0.07, 0.34, 1),
  orange  = color(1.00, 0.42, 0.00, 1),
  red     = color(1.00, 0.06, 0.06, 1),
  green   = color(0.08, 1.00, 0.38, 1),
}

local function dim(c, amount)
  return color(c.r * amount, c.g * amount, c.b * amount, 1)
end

local function blendColor(a, b, t)
  t = clamp(t, 0, 1)
  return color(lerp(a.r, b.r, t), lerp(a.g, b.g, t), lerp(a.b, b.b, t), 1)
end

local function rpmColor(t)
  if t < 0.70 then
    return blendColor(COLORS.cyan, COLORS.ice, t / 0.70)
  elseif t < 0.90 then
    return blendColor(COLORS.ice, COLORS.orange, (t - 0.70) / 0.20)
  end
  return blendColor(COLORS.orange, COLORS.red, (t - 0.90) / 0.10)
end

local function driftAngle(car)
  local velocity = car.velocity
  local look = car.look
  local speed = math.sqrt(velocity.x * velocity.x + velocity.z * velocity.z)
  local lookLength = math.sqrt(look.x * look.x + look.z * look.z)
  if speed < 2 or lookLength < 0.001 then return 0 end

  local dot = (look.x * velocity.x + look.z * velocity.z) / (speed * lookLength)
  dot = clamp(dot, -1, 1)
  local angle = math.deg(math.acos(dot))
  if look.x * velocity.z - look.z * velocity.x < 0 then angle = -angle end
  return angle
end

local function updateTelemetry(car)
  local now = os.clock()
  local dt = lastClock and clamp(now - lastClock, 0.001, 0.10) or (1 / 60)
  lastClock = now

  local limiter = (car.rpmLimiter and car.rpmLimiter > 0) and car.rpmLimiter or 8000
  local targetSpeed = math.max(0, car.speedKmh or 0)
  local targetRPM = math.max(0, car.rpm or 0)
  local targetRatio = clamp(targetRPM / limiter, 0, 1.15)
  local targetThrottle = clamp(car.gas or 0, 0, 1)
  local targetBrake = clamp(car.brake or 0, 0, 1)
  local targetAngle = driftAngle(car)
  local rate = clamp(storage.smoothing or 12, 1, 30)

  telemetry.speed = smooth(telemetry.speed, targetSpeed, rate, dt)
  telemetry.rpm = smooth(telemetry.rpm, targetRPM, rate * 1.25, dt)
  telemetry.rpmRatio = smooth(telemetry.rpmRatio, targetRatio, rate * 1.35, dt)
  telemetry.throttle = smooth(telemetry.throttle, targetThrottle, rate * 1.7, dt)
  telemetry.brake = smooth(telemetry.brake, targetBrake, rate * 2.0, dt)
  telemetry.angle = smooth(telemetry.angle, targetAngle, rate * 0.85, dt)
end

--------------------------------------------------------------
-- vector fonts: Technical (default) + Gothic / Blackletter
--------------------------------------------------------------
local SEGMENTS = {
  a = { { 0, 1 }, { 1, 1 } },
  b = { { 1, 1 }, { 1, 0.5 } },
  c = { { 1, 0.5 }, { 1, 0 } },
  d = { { 0, 0 }, { 1, 0 } },
  e = { { 0, 0.5 }, { 0, 0 } },
  f = { { 0, 1 }, { 0, 0.5 } },
  g = { { 0, 0.5 }, { 1, 0.5 } },
}

local DIGITS = {
  ['0'] = 'abcdef', ['1'] = 'bc', ['2'] = 'abged', ['3'] = 'abgcd',
  ['4'] = 'fgbc', ['5'] = 'afgcd', ['6'] = 'afgedc', ['7'] = 'abc',
  ['8'] = 'abcdefg', ['9'] = 'abcdfg',
}

local LETTERS = {
  A = { { { 0, 0 }, { 0, 1 }, { 1, 1 }, { 1, 0 } }, { { 0, 0.5 }, { 1, 0.5 } } },
  B = { { { 0, 0 }, { 0, 1 }, { 0.75, 1 }, { 1, 0.82 }, { 0.75, 0.55 }, { 0, 0.55 } }, { { 0.75, 0.55 }, { 1, 0.28 }, { 0.75, 0 }, { 0, 0 } } },
  C = { { { 1, 1 }, { 0, 1 }, { 0, 0 }, { 1, 0 } } },
  D = { { { 0, 0 }, { 0, 1 }, { 0.7, 1 }, { 1, 0.7 }, { 1, 0.3 }, { 0.7, 0 }, { 0, 0 } } },
  E = { { { 1, 1 }, { 0, 1 }, { 0, 0 }, { 1, 0 } }, { { 0, 0.5 }, { 0.8, 0.5 } } },
  F = { { { 0, 0 }, { 0, 1 }, { 1, 1 } }, { { 0, 0.5 }, { 0.8, 0.5 } } },
  G = { { { 1, 1 }, { 0, 1 }, { 0, 0 }, { 1, 0 }, { 1, 0.5 }, { 0.5, 0.5 } } },
  H = { { { 0, 0 }, { 0, 1 } }, { { 1, 0 }, { 1, 1 } }, { { 0, 0.5 }, { 1, 0.5 } } },
  I = { { { 0, 1 }, { 1, 1 } }, { { 0.5, 1 }, { 0.5, 0 } }, { { 0, 0 }, { 1, 0 } } },
  J = { { { 1, 1 }, { 1, 0.2 }, { 0.75, 0 }, { 0.15, 0 } } },
  K = { { { 0, 0 }, { 0, 1 } }, { { 1, 1 }, { 0, 0.5 }, { 1, 0 } } },
  L = { { { 0, 1 }, { 0, 0 }, { 1, 0 } } },
  M = { { { 0, 0 }, { 0, 1 }, { 0.5, 0.5 }, { 1, 1 }, { 1, 0 } } },
  N = { { { 0, 0 }, { 0, 1 }, { 1, 0 }, { 1, 1 } } },
  O = { { { 0, 0 }, { 0, 1 }, { 1, 1 }, { 1, 0 }, { 0, 0 } } },
  P = { { { 0, 0 }, { 0, 1 }, { 1, 1 }, { 1, 0.55 }, { 0, 0.55 } } },
  Q = { { { 0, 0 }, { 0, 1 }, { 1, 1 }, { 1, 0 }, { 0, 0 } }, { { 0.58, 0.28 }, { 1.12, -0.08 } } },
  R = { { { 0, 0 }, { 0, 1 }, { 1, 1 }, { 1, 0.55 }, { 0, 0.5 } }, { { 0.42, 0.5 }, { 1, 0 } } },
  S = { { { 1, 1 }, { 0, 1 }, { 0, 0.55 }, { 1, 0.45 }, { 1, 0 }, { 0, 0 } } },
  T = { { { 0, 1 }, { 1, 1 } }, { { 0.5, 1 }, { 0.5, 0 } } },
  U = { { { 0, 1 }, { 0, 0.15 }, { 0.2, 0 }, { 0.8, 0 }, { 1, 0.15 }, { 1, 1 } } },
  V = { { { 0, 1 }, { 0.5, 0 }, { 1, 1 } } },
  W = { { { 0, 1 }, { 0.15, 0 }, { 0.5, 0.45 }, { 0.85, 0 }, { 1, 1 } } },
  X = { { { 0, 1 }, { 1, 0 } }, { { 1, 1 }, { 0, 0 } } },
  Y = { { { 0, 1 }, { 0.5, 0.5 }, { 1, 1 } }, { { 0.5, 0.5 }, { 0.5, 0 } } },
  Z = { { { 0, 1 }, { 1, 1 }, { 0, 0 }, { 1, 0 } } },
  ['/'] = { { { 0, 0 }, { 1, 1 } } },
  ['-'] = { { { 0, 0.5 }, { 1, 0.5 } } },
  ['+'] = { { { 0.5, 0.2 }, { 0.5, 0.8 } }, { { 0.1, 0.5 }, { 0.9, 0.5 } } },
  ['.'] = { { { 0.46, 0.02 }, { 0.54, 0.02 } } },
  ['!'] = { { { 0.5, 1 }, { 0.5, 0.25 } }, { { 0.5, 0.02 }, { 0.5, 0.02 } } },
}

-- Gothic / Blackletter (Fraktur-inspired) vector glyphs with sharp diamond serifs
local GOTHIC = {
  A = {
    { { 0.0, 0.0 }, { 0.18, 0.12 }, { 0.5, 1.0 }, { 0.82, 0.12 }, { 1.0, 0.0 } },
    { { 0.28, 0.88 }, { 0.5, 1.0 }, { 0.62, 0.82 } },
    { { 0.18, 0.42 }, { 0.82, 0.48 } },
    { { 0.66, 0.52 }, { 0.66, 0.06 } },
  },
  B = {
    { { 0.0, 0.92 }, { 0.18, 1.0 }, { 0.18, 0.0 }, { 0.0, 0.08 } },
    { { 0.30, 0.96 }, { 0.30, 0.04 } },
    { { 0.18, 1.0 }, { 0.80, 0.92 }, { 0.94, 0.72 }, { 0.72, 0.52 }, { 0.18, 0.52 } },
    { { 0.72, 0.52 }, { 1.0, 0.30 }, { 0.82, 0.05 }, { 0.18, 0.0 } },
  },
  C = {
    { { 0.92, 0.86 }, { 0.52, 1.0 }, { 0.10, 0.72 }, { 0.10, 0.28 }, { 0.52, 0.0 }, { 0.96, 0.16 } },
    { { 0.24, 0.76 }, { 0.24, 0.24 } },
    { { 0.76, 0.84 }, { 0.92, 0.70 } },
  },
  D = {
    { { 0.0, 0.92 }, { 0.18, 1.0 }, { 0.18, 0.0 }, { 0.0, 0.08 } },
    { { 0.30, 0.95 }, { 0.30, 0.05 } },
    { { 0.18, 1.0 }, { 0.78, 0.90 }, { 0.98, 0.55 }, { 0.78, 0.10 }, { 0.18, 0.0 } },
  },
  E = {
    { { 0.92, 0.88 }, { 0.45, 1.0 }, { 0.08, 0.74 }, { 0.08, 0.24 }, { 0.48, 0.0 }, { 0.96, 0.14 } },
    { { 0.22, 0.76 }, { 0.22, 0.22 } },
    { { 0.18, 0.52 }, { 0.78, 0.58 }, { 0.86, 0.46 } },
  },
  F = {
    { { 0.12, 0.0 }, { 0.28, 0.12 }, { 0.28, 1.0 }, { 0.10, 0.88 } },
    { { 0.40, 0.95 }, { 0.40, 0.05 } },
    { { 0.20, 1.0 }, { 0.90, 0.94 }, { 1.0, 0.80 } },
    { { 0.05, 0.48 }, { 0.78, 0.54 } },
  },
  G = {
    { { 0.92, 0.88 }, { 0.48, 1.0 }, { 0.08, 0.70 }, { 0.08, 0.24 }, { 0.48, 0.0 }, { 0.92, 0.16 }, { 0.92, 0.52 }, { 0.48, 0.52 } },
    { { 0.22, 0.72 }, { 0.22, 0.26 } },
    { { 0.78, 0.52 }, { 0.78, 0.14 } },
  },
  H = {
    { { 0.0, 0.90 }, { 0.16, 1.0 }, { 0.16, 0.0 }, { 0.0, 0.10 } },
    { { 0.28, 0.92 }, { 0.28, 0.08 } },
    { { 0.74, 0.92 }, { 0.74, 0.08 } },
    { { 0.86, 1.0 }, { 0.86, 0.0 }, { 1.0, 0.10 } },
    { { 0.16, 0.46 }, { 0.86, 0.54 } },
  },
  I = {
    { { 0.22, 0.90 }, { 0.50, 1.0 }, { 0.78, 0.90 } },
    { { 0.44, 0.98 }, { 0.44, 0.02 } },
    { { 0.58, 0.95 }, { 0.58, 0.05 } },
    { { 0.20, 0.0 }, { 0.50, 0.12 }, { 0.82, 0.0 } },
  },
  J = {
    { { 0.52, 0.92 }, { 0.78, 1.0 }, { 0.78, 0.16 }, { 0.46, 0.0 }, { 0.08, 0.16 }, { 0.16, 0.34 } },
    { { 0.64, 0.94 }, { 0.64, 0.14 } },
  },
  K = {
    { { 0.02, 0.90 }, { 0.18, 1.0 }, { 0.18, 0.0 }, { 0.02, 0.10 } },
    { { 0.30, 0.94 }, { 0.30, 0.06 } },
    { { 0.94, 0.94 }, { 0.28, 0.48 }, { 0.98, 0.04 }, { 0.80, 0.0 } },
  },
  L = {
    { { 0.05, 0.90 }, { 0.22, 1.0 }, { 0.22, 0.04 }, { 0.04, 0.10 } },
    { { 0.34, 0.94 }, { 0.34, 0.10 } },
    { { 0.16, 0.04 }, { 0.84, 0.0 }, { 0.98, 0.16 } },
  },
  M = {
    { { 0.0, 0.08 }, { 0.14, 1.0 }, { 0.14, 0.0 } },
    { { 0.14, 0.96 }, { 0.50, 0.42 }, { 0.86, 0.96 } },
    { { 0.50, 0.90 }, { 0.50, 0.06 } },
    { { 0.86, 1.0 }, { 0.86, 0.0 }, { 1.0, 0.10 } },
  },
  N = {
    { { 0.02, 0.08 }, { 0.18, 1.0 }, { 0.18, 0.0 } },
    { { 0.18, 0.98 }, { 0.82, 0.06 } },
    { { 0.30, 0.92 }, { 0.82, 0.18 } },
    { { 0.82, 1.0 }, { 0.82, 0.0 }, { 0.98, 0.12 } },
  },
  O = {
    { { 0.50, 1.0 }, { 0.08, 0.72 }, { 0.08, 0.28 }, { 0.50, 0.0 }, { 0.92, 0.28 }, { 0.92, 0.72 }, { 0.50, 1.0 } },
    { { 0.22, 0.72 }, { 0.22, 0.28 } },
    { { 0.78, 0.72 }, { 0.78, 0.28 } },
  },
  P = {
    { { 0.02, 0.90 }, { 0.20, 1.0 }, { 0.20, 0.0 }, { 0.04, 0.08 } },
    { { 0.32, 0.94 }, { 0.32, 0.06 } },
    { { 0.20, 1.0 }, { 0.86, 0.92 }, { 0.98, 0.68 }, { 0.76, 0.48 }, { 0.20, 0.48 } },
  },
  Q = {
    { { 0.50, 1.0 }, { 0.08, 0.72 }, { 0.08, 0.28 }, { 0.50, 0.0 }, { 0.92, 0.28 }, { 0.92, 0.72 }, { 0.50, 1.0 } },
    { { 0.22, 0.72 }, { 0.22, 0.28 } },
    { { 0.78, 0.72 }, { 0.78, 0.28 } },
    { { 0.52, 0.26 }, { 1.02, -0.06 } },
  },
  R = {
    { { 0.02, 0.90 }, { 0.20, 1.0 }, { 0.20, 0.0 }, { 0.04, 0.08 } },
    { { 0.32, 0.94 }, { 0.32, 0.06 } },
    { { 0.20, 1.0 }, { 0.84, 0.92 }, { 0.96, 0.70 }, { 0.74, 0.50 }, { 0.20, 0.50 } },
    { { 0.46, 0.50 }, { 0.94, 0.04 }, { 1.02, 0.14 } },
  },
  S = {
    { { 0.92, 0.86 }, { 0.56, 1.0 }, { 0.14, 0.82 }, { 0.26, 0.58 }, { 0.84, 0.40 }, { 0.92, 0.18 }, { 0.48, 0.0 }, { 0.06, 0.16 } },
    { { 0.28, 0.80 }, { 0.76, 0.20 } },
  },
  T = {
    { { 0.0, 0.84 }, { 0.18, 1.0 }, { 0.86, 0.96 }, { 1.0, 0.82 } },
    { { 0.44, 0.98 }, { 0.44, 0.06 }, { 0.28, 0.0 } },
    { { 0.58, 0.96 }, { 0.58, 0.02 }, { 0.78, 0.06 } },
  },
  U = {
    { { 0.02, 0.92 }, { 0.18, 1.0 }, { 0.18, 0.18 }, { 0.50, 0.0 }, { 0.84, 0.18 }, { 0.84, 1.0 }, { 1.0, 0.92 } },
    { { 0.30, 0.94 }, { 0.30, 0.18 } },
    { { 0.72, 0.94 }, { 0.72, 0.18 } },
  },
  V = {
    { { 0.0, 0.94 }, { 0.14, 1.0 }, { 0.50, 0.0 }, { 0.86, 1.0 }, { 1.0, 0.92 } },
    { { 0.24, 0.90 }, { 0.50, 0.18 } },
  },
  W = {
    { { 0.0, 0.96 }, { 0.16, 0.0 }, { 0.50, 0.52 }, { 0.84, 0.0 }, { 1.0, 0.96 } },
    { { 0.16, 0.92 }, { 0.26, 0.22 } },
    { { 0.84, 0.92 }, { 0.74, 0.22 } },
  },
  X = {
    { { 0.04, 0.96 }, { 0.96, 0.04 } },
    { { 0.18, 0.98 }, { 0.86, 0.16 } },
    { { 0.94, 0.96 }, { 0.06, 0.04 } },
  },
  Y = {
    { { 0.04, 0.96 }, { 0.50, 0.46 }, { 0.96, 0.96 } },
    { { 0.18, 0.96 }, { 0.50, 0.60 } },
    { { 0.44, 0.50 }, { 0.44, 0.02 } },
    { { 0.58, 0.48 }, { 0.58, 0.0 }, { 0.32, 0.0 } },
  },
  Z = {
    { { 0.04, 0.88 }, { 0.20, 1.0 }, { 0.96, 0.96 }, { 0.06, 0.04 }, { 0.84, 0.0 }, { 1.0, 0.14 } },
    { { 0.28, 0.48 }, { 0.76, 0.52 } },
  },
  ['0'] = {
    { { 0.50, 1.0 }, { 0.12, 0.76 }, { 0.12, 0.24 }, { 0.50, 0.0 }, { 0.88, 0.24 }, { 0.88, 0.76 }, { 0.50, 1.0 } },
    { { 0.24, 0.72 }, { 0.24, 0.28 } },
    { { 0.76, 0.72 }, { 0.76, 0.28 } },
    { { 0.24, 0.22 }, { 0.76, 0.78 } },
  },
  ['1'] = {
    { { 0.18, 0.76 }, { 0.52, 1.0 }, { 0.52, 0.0 } },
    { { 0.64, 0.92 }, { 0.64, 0.06 } },
    { { 0.20, 0.0 }, { 0.84, 0.04 } },
  },
  ['2'] = {
    { { 0.12, 0.80 }, { 0.50, 1.0 }, { 0.90, 0.76 }, { 0.78, 0.48 }, { 0.10, 0.04 }, { 0.94, 0.0 }, { 1.0, 0.16 } },
    { { 0.76, 0.76 }, { 0.66, 0.52 } },
  },
  ['3'] = {
    { { 0.12, 0.88 }, { 0.52, 1.0 }, { 0.90, 0.78 }, { 0.66, 0.54 }, { 0.36, 0.52 } },
    { { 0.66, 0.54 }, { 0.94, 0.26 }, { 0.50, 0.0 }, { 0.08, 0.16 } },
    { { 0.78, 0.74 }, { 0.78, 0.24 } },
  },
  ['4'] = {
    { { 0.70, 1.0 }, { 0.06, 0.36 }, { 0.96, 0.42 } },
    { { 0.68, 1.0 }, { 0.68, 0.0 } },
    { { 0.80, 0.92 }, { 0.80, 0.08 } },
    { { 0.48, 0.0 }, { 0.92, 0.04 } },
  },
  ['5'] = {
    { { 0.94, 0.96 }, { 0.22, 1.0 }, { 0.14, 0.54 }, { 0.74, 0.58 }, { 0.94, 0.28 }, { 0.50, 0.0 }, { 0.08, 0.14 } },
    { { 0.78, 0.46 }, { 0.78, 0.16 } },
  },
  ['6'] = {
    { { 0.86, 0.88 }, { 0.46, 1.0 }, { 0.12, 0.68 }, { 0.12, 0.22 }, { 0.52, 0.0 }, { 0.92, 0.26 }, { 0.82, 0.54 }, { 0.16, 0.50 } },
    { { 0.24, 0.66 }, { 0.24, 0.24 } },
  },
  ['7'] = {
    { { 0.06, 0.86 }, { 0.24, 1.0 }, { 0.96, 0.96 }, { 0.40, 0.0 } },
    { { 0.82, 0.90 }, { 0.28, 0.06 } },
    { { 0.30, 0.48 }, { 0.82, 0.52 } },
  },
  ['8'] = {
    { { 0.50, 1.0 }, { 0.16, 0.78 }, { 0.86, 0.26 }, { 0.50, 0.0 }, { 0.12, 0.26 }, { 0.84, 0.78 }, { 0.50, 1.0 } },
    { { 0.26, 0.26 }, { 0.74, 0.76 } },
  },
  ['9'] = {
    { { 0.86, 0.50 }, { 0.20, 0.48 }, { 0.10, 0.76 }, { 0.50, 1.0 }, { 0.90, 0.74 }, { 0.86, 0.22 }, { 0.46, 0.0 }, { 0.12, 0.16 } },
    { { 0.76, 0.72 }, { 0.76, 0.26 } },
  },
  ['/'] = { { { 0.08, 0.0 }, { 0.92, 1.0 } }, { { 0.20, 0.02 }, { 0.98, 0.94 } } },
  ['-'] = { { { 0.08, 0.46 }, { 0.92, 0.54 } } },
  ['+'] = { { { 0.50, 0.18 }, { 0.50, 0.84 } }, { { 0.10, 0.48 }, { 0.90, 0.54 } } },
  ['.'] = { { { 0.42, 0.02 }, { 0.58, 0.10 }, { 0.50, 0.18 }, { 0.42, 0.10 }, { 0.42, 0.02 } } },
  ['!'] = { { { 0.44, 1.0 }, { 0.44, 0.30 } }, { { 0.58, 0.96 }, { 0.58, 0.30 } }, { { 0.44, 0.02 }, { 0.58, 0.10 }, { 0.50, 0.18 }, { 0.44, 0.02 } } },
}

local function glyph(ch)
  if storage.useGothicFont and GOTHIC[ch] then
    return GOTHIC[ch]
  end
  if DIGITS[ch] then
    local result = {}
    for segment in DIGITS[ch]:gmatch('.') do
      result[#result + 1] = SEGMENTS[segment]
    end
    return result
  end
  return LETTERS[ch]
end

--------------------------------------------------------------
-- main 3D drawing
--------------------------------------------------------------
local function drawInner()
  if not storage.enabled then return end
  local car = ac.getCar(0)
  if not car then return end

  updateTelemetry(car)

  local now = os.clock()
  local rpmRatio = clamp(telemetry.rpmRatio, 0, 1)
  local speedRatio = clamp(telemetry.speed / math.max(40, storage.speedMax or 300), 0, 1)
  local driftLimit = math.max(10, storage.driftMax or 60)
  local angleRatio = clamp(math.abs(telemetry.angle) / driftLimit, 0, 1)
  local shiftAlert = rpmRatio >= 0.94
  local flashOn = (math.floor(now * 10) % 2) == 0
  local flare = clamp(storage.flareIntensity or 1.15, 0, 2.5)
  local bright = clamp(storage.brightness or 1.75, 0.4, 3.0)

  -- Anchor cleanly behind the car
  local anchor = car.position
    - car.look * storage.offBack
    + car.up * storage.offUp
    + car.side * storage.offSide

  local camSide = ac.getCameraSide()
  local camUp = ac.getCameraUp()
  local camFwd = ac.getCameraForward()
  local fov = clamp(ac.getCameraFOV(), 10, 150)
  local fovResponse = clamp(storage.fovResponse or 1, -1, 2)
  local fovFactor = (math.tan(math.rad(BASE_FOV) / 2) / math.tan(math.rad(fov) / 2)) ^ fovResponse
  local scale = clamp(storage.scale or 7.5, 1, 20) * fovFactor

  local distance = math.max(0.5, (anchor - ac.getCameraPosition()):length())
  local screenHeight = 2 * distance * math.tan(math.rad(fov) / 2)
  local unit = 0.017 * scale * screenHeight * clamp(storage.spacing or 1, 0.5, 2)
  local function P(x, y)
    return anchor + camSide * (x * unit) + camUp * (y * unit)
  end

  -- HDR-boosted multi-pass neon vector line
  local function line(a, b, col, weight)
    local delta = b - a
    local length = delta:length()
    if length < 0.000001 then return end
    local perpendicular = camFwd:cross(delta / length)
    local core = boost(col, bright)
    render.debugLine(a, b, core)
    local w = weight or 1
    if w > 1.2 then
      local offset = perpendicular * (0.011 * unit * math.min(w, 2.3) * 0.68)
      local soft = boost(col, bright * 0.88)
      render.debugLine(a + offset, b + offset, soft)
      render.debugLine(a - offset, b - offset, soft)
      if w > 1.65 then
        local outer = perpendicular * (0.025 * unit)
        local halo = boost(col, bright * 0.52)
        render.debugLine(a + outer, b + outer, halo)
        render.debugLine(a - outer, b - outer, halo)
      end
    end
  end

  local function text(str, cx, cy, height, col, bold)
    str = tostring(str):upper()
    local charWidth = (storage.useGothicFont and 0.66 or 0.60) * height
    local gap = (storage.useGothicFont and 0.22 or 0.25) * height
    local total = #str * charWidth + math.max(0, #str - 1) * gap
    local x = cx - total / 2

    for i = 1, #str do
      local letter = glyph(str:sub(i, i))
      if letter then
        for _, stroke in ipairs(letter) do
          for j = 1, #stroke - 1 do
            local p = stroke[j]
            local q = stroke[j + 1]
            local ax = x + p[1] * charWidth
            local ay = cy - height / 2 + p[2] * height
            local bx = x + q[1] * charWidth
            local by = cy - height / 2 + q[2] * height
            line(P(ax, ay), P(bx, by), col, bold and 1.45 or 1.1)
          end
        end
      end
      x = x + charWidth + gap
    end
  end

  local function segmentBar(cx, y, width, count, value, activeColor, inactiveColor, thickness)
    local gap = 0.055
    local segmentWidth = (width - gap * (count - 1)) / count
    local active = math.floor(clamp(value, 0, 1) * count + 0.0001)
    for i = 1, count do
      local x0 = cx - width / 2 + (i - 1) * (segmentWidth + gap)
      local x1 = x0 + segmentWidth
      local c = i <= active and activeColor or inactiveColor
      local halfThickness = (thickness or 0.045) / 2
      local wt = i <= active and 1.45 or 1.0
      line(P(x0, y - halfThickness), P(x1, y - halfThickness), c, wt)
      line(P(x0, y + halfThickness), P(x1, y + halfThickness), c, wt)
      line(P(x0, y - halfThickness), P(x0, y + halfThickness), c)
      line(P(x1, y - halfThickness), P(x1, y + halfThickness), c)
    end
  end

  local halfH = 2.88
  local halfW = halfH * clamp(storage.boxWidth or 1.12, 0.85, 2.0) + 0.35
  local frameColor = shiftAlert and (flashOn and COLORS.red or dim(COLORS.red, 0.55)) or COLORS.cyan
  local R = math.sqrt(halfW * halfW + halfH * halfH) + 0.15

  local function polar(r, frac)
    local a = frac * 2 * math.pi
    return P(math.sin(a) * r, math.cos(a) * r)
  end

  local function ring(r, col, segs, weight)
    for i = 0, segs - 1 do
      line(polar(r, i / segs), polar(r, (i + 1) / segs), col, weight)
    end
  end

  local function arc(r, startFrac, endFrac, col, segs, weight)
    for i = 0, segs - 1 do
      local f0 = lerp(startFrac, endFrac, i / segs)
      local f1 = lerp(startFrac, endFrac, (i + 1) / segs)
      line(polar(r, f0), polar(r, f1), col, weight)
    end
  end

  -- Extra flair layer: rotating cyber rings, speed rays, scanner sweep, and shift shockwave
  if storage.showFlair and flare > 0.01 then
    local rotSlow = now * (0.04 + speedRatio * 0.10)
    local rotFast = -now * (0.12 + rpmRatio * 0.28)
    local pulse = 0.5 + 0.5 * math.sin(now * (shiftAlert and 18 or 3.5))

    for k = 0, 3 do
      local base = k * 0.25 + rotSlow
      arc(R + 0.38, base, base + 0.14, dim(COLORS.ice, 0.80 * clamp(flare, 0, 1.3)), 10, 1.55)
      arc(R + 0.58, -base + 0.06, -base + 0.16, dim(COLORS.magenta, (0.60 + speedRatio * 0.40) * clamp(flare, 0, 1.3)), 8, 1.4)
    end

    for k = 0, 11 do
      local f = k / 12 + rotFast * 0.35
      local r0 = R + 0.22
      local r1 = R + (k % 3 == 0 and 0.52 or 0.34)
      local c = (k % 3 == 0) and COLORS.ice or frameColor
      line(polar(r0, f), polar(r1, f), dim(c, 0.88 * clamp(flare, 0, 1.3)), k % 3 == 0 and 1.55 or 1.15)
    end

    local rayCount = 12
    local rayLen = (0.35 + speedRatio * 1.15) * flare
    for i = 0, rayCount - 1 do
      local f = i / rayCount + 0.041 + rotSlow * 0.15
      local startR = R + 0.65
      local endR = startR + rayLen * (0.55 + 0.45 * math.sin(now * 6 + i * 1.7))
      local rayCol = blendColor(COLORS.cyan, COLORS.ice, speedRatio)
      line(polar(startR, f), polar(endR, f), dim(rayCol, 0.68 + speedRatio * 0.32), speedRatio > 0.55 and 1.5 or 1.15)
    end

    local sweep = (now * 0.45) % 1
    arc(R - 0.68, sweep, sweep + 0.08, dim(COLORS.ice, 0.92 * clamp(flare, 0, 1.2)), 6, 1.7)

    if shiftAlert then
      local wave = (now * 3.2) % 1
      local waveR = R + 0.15 + wave * 1.35 * flare
      ring(waveR, dim(COLORS.red, (1 - wave) * 1.1), 48, 1.9)
    elseif pulse > 0.55 then
      ring(R + 0.20 + pulse * 0.08, dim(frameColor, (pulse - 0.45) * 0.85), 48, 1.25)
    end

    local bOff = R + 0.45
    local bLen = 0.58
    for _, sx in ipairs({ -1, 1 }) do
      for _, sy in ipairs({ -1, 1 }) do
        local cx = sx * bOff * 0.72
        local cy = sy * bOff * 0.72
        line(P(cx, cy), P(cx - sx * bLen, cy), COLORS.ice, 1.55)
        line(P(cx, cy), P(cx, cy - sy * bLen), COLORS.ice, 1.55)
      end
    end
  end

  -- Main frame: layered neon green and purple clock face.
  if storage.showBox then
    ring(R + 0.14, dim(frameColor, 0.55), 72, 1.25)
    ring(R, frameColor, 72, 1.75)
    ring(R - 0.55, dim(COLORS.ice, shiftAlert and 0.55 or 0.80), 72, 1.25)

    for i = 0, 59 do
      local f = i / 60
      local hour = (i % 5 == 0)
      local lit = f <= rpmRatio
      local inner = hour and (R - 0.46) or (R - 0.24)
      local base = hour and COLORS.ice or frameColor
      local col = lit and (hour and COLORS.ice or rpmColor(f)) or dim(base, hour and 0.70 or 0.42)
      line(polar(R - 0.02, f), polar(inner, f), col, hour and 1.65 or (lit and 1.3 or 1))
    end

    for h = 1, 12 do
      local f = h / 12
      local a = f * 2 * math.pi
      local r = R - 0.85
      text(tostring(h), math.sin(a) * r, math.cos(a) * r, 0.20, h % 3 == 0 and COLORS.ice or frameColor, true)
    end

    local rpmHand = polar(R - 0.55, rpmRatio)
    line(polar(R - 1.55, rpmRatio), rpmHand, shiftAlert and COLORS.red or COLORS.cyan, 2.0)
    line(polar(R - 1.55, rpmRatio), polar(R - 1.35, rpmRatio + 0.02), COLORS.cyan, 1.5)
    line(polar(R - 1.55, rpmRatio), polar(R - 1.35, rpmRatio - 0.02), COLORS.cyan, 1.5)
    line(polar(R - 1.40, speedRatio), polar(R - 0.55, speedRatio), COLORS.ice, 2.0)

    line(P(-0.18, R + 0.14), P(0.18, R + 0.14), frameColor, 1.6)
    line(P(-0.12, R + 0.14), P(-0.12, R + 0.36), frameColor, 1.3)
    line(P(0.12, R + 0.14), P(0.12, R + 0.36), frameColor, 1.3)
    line(P(-0.12, R + 0.36), P(0.12, R + 0.36), frameColor, 1.3)
  end

  if storage.showHeader then
    text('KIRBY HUD', -halfW * 0.57, 2.48, 0.22, COLORS.ice, true)
    text(shiftAlert and 'SHIFT!' or 'LIVE DATA', halfW * 0.65, 2.48, 0.20,
      shiftAlert and (flashOn and COLORS.red or dim(COLORS.red, 0.55)) or COLORS.cyan, true)
    line(P(-halfW + 0.35, 2.22), P(halfW - 0.35, 2.22), dim(frameColor, 0.85), 1.4)
  end

  local speedText = string.format('%d', math.floor(telemetry.speed + 0.5))
  text(speedText, -1.05, 1.32, 1.12, blendColor(COLORS.white, COLORS.ice, speedRatio * 0.65), true)
  text('KM/H', -1.05, 0.57, 0.20, COLORS.ice, true)

  local gear = car.gear or 0
  local gearText = gear < 0 and 'R' or (gear == 0 and 'N' or tostring(gear))
  local gearX = halfW - 0.92
  local gearY = 1.30
  local gearRadius = 0.82
  local gearPoints = {
    P(gearX - 0.52, gearY + gearRadius), P(gearX + 0.52, gearY + gearRadius),
    P(gearX + 0.78, gearY + 0.54), P(gearX + 0.78, gearY - 0.54),
    P(gearX + 0.52, gearY - gearRadius), P(gearX - 0.52, gearY - gearRadius),
    P(gearX - 0.78, gearY - 0.54), P(gearX - 0.78, gearY + 0.54),
  }
  for i = 1, #gearPoints do
    line(gearPoints[i], gearPoints[i % #gearPoints + 1], shiftAlert and COLORS.red or COLORS.cyan, 1.5)
  end
  text(gearText, gearX, gearY + 0.02, 1.12, shiftAlert and (flashOn and COLORS.red or COLORS.white) or COLORS.white, true)
  text('GEAR', gearX, 0.28, 0.18, COLORS.ice, true)

  line(P(-halfW + 0.35, 0.08), P(halfW - 0.35, 0.08), dim(frameColor, 0.85), 1.4)
  text(string.format('RPM %04d', math.floor(telemetry.rpm + 0.5)), 0, -0.20, 0.25,
    rpmColor(rpmRatio), true)

  if storage.showShift then
    local barWidth = halfW * 1.55
    local count = 20
    for i = 1, count do
      local f = (i - 0.5) / count
      local x0 = -barWidth / 2 + (i - 1) * (barWidth / count) + 0.018
      local x1 = -barWidth / 2 + i * (barWidth / count) - 0.018
      local lit = rpmRatio >= f
      local col = lit and rpmColor(f) or dim(COLORS.dim, 0.65)
      if shiftAlert and i > count - 3 and flashOn then col = COLORS.red end
      line(P(x0, -0.48), P(x1, -0.48), col, lit and 1.75 or 1.25)
      line(P(x0, -0.57), P(x1, -0.57), dim(col, 0.88), lit and 1.45 or 1.2)
    end
    local thresholdX = -barWidth / 2 + barWidth * 0.94
    line(P(thresholdX, -0.66), P(thresholdX, -0.39), COLORS.orange, 1.5)
  end

  if storage.showPedals then
    local pedalYLabel = -0.91
    local pedalY = -1.20
    local pedalWidth = math.min(2.15, halfW - 0.95)
    local pedalXLeft = -halfW * 0.48
    local pedalXRight = halfW * 0.48
    text('THROTTLE', pedalXLeft, pedalYLabel, 0.17, COLORS.ice, true)
    text('BRAKE', pedalXRight, pedalYLabel, 0.17, COLORS.ice, true)
    segmentBar(pedalXLeft, pedalY, pedalWidth, 10, telemetry.throttle, COLORS.green, dim(COLORS.dim, 0.58), 0.085)
    segmentBar(pedalXRight, pedalY, pedalWidth, 10, telemetry.brake, COLORS.orange, dim(COLORS.dim, 0.58), 0.085)
    text(string.format('%02d', math.floor(telemetry.throttle * 100 + 0.5)), pedalXLeft, -1.48, 0.18, COLORS.green, true)
    text(string.format('%02d', math.floor(telemetry.brake * 100 + 0.5)), pedalXRight, -1.48, 0.18, COLORS.orange, true)
  end

  if storage.showAngle then
    local gaugeY = -1.91
    local gaugeWidth = halfW - 0.75
    local trackColor = dim(COLORS.dim, 0.95)
    line(P(-gaugeWidth, gaugeY), P(gaugeWidth, gaugeY), trackColor, 1.35)

    for i = -4, 4 do
      local x = gaugeWidth * (i / 4)
      local tickHeight = (i == 0) and 0.25 or ((i % 2 == 0) and 0.16 or 0.10)
      local tickColor = i == 0 and COLORS.ice or trackColor
      line(P(x, gaugeY - tickHeight / 2), P(x, gaugeY + tickHeight / 2), tickColor, i == 0 and 1.4 or 1)
    end

    local markerX = clamp(telemetry.angle / driftLimit, -1, 1) * gaugeWidth
    local markerColor = angleRatio > 0.72 and COLORS.orange or COLORS.cyan
    line(P(markerX, gaugeY - 0.24), P(markerX, gaugeY + 0.24), markerColor, 2.0)
    line(P(markerX - 0.12, gaugeY + 0.24), P(markerX, gaugeY + 0.36), markerColor, 1.55)
    line(P(markerX + 0.12, gaugeY + 0.24), P(markerX, gaugeY + 0.36), markerColor, 1.55)

    text('DRIFT ANGLE', -1.55, -2.43, 0.17, COLORS.ice, true)
    local angleText = string.format('%s%d DEG', telemetry.angle < 0 and '-' or '+', math.floor(math.abs(telemetry.angle) + 0.5))
    text(angleText, 1.55, -2.43, 0.22, blendColor(COLORS.ice, COLORS.orange, angleRatio), true)
  end

  local scaleWidth = halfW - 1.55
  local scaleY = 2.00
  local ticks = 12
  for i = 0, ticks do
    local x = -scaleWidth + (2 * scaleWidth) * (i / ticks)
    local h = (i % 3 == 0) and 0.11 or 0.055
    local c = (i / ticks) <= speedRatio and COLORS.cyan or dim(COLORS.dim, 0.65)
    line(P(x, scaleY), P(x, scaleY + h), c, (i / ticks) <= speedRatio and 1.35 or 1)
  end
end

--------------------------------------------------------------
-- CSP callback used by the existing app setup
--------------------------------------------------------------
function DrawHud()
  local ok, err = pcall(drawInner)
  if not ok then
    local message = tostring(err)
    if message ~= lastError then
      lastError = message
      ac.log('KirbyHUD3D ULTIMATE ERROR: ' .. message)
    end
  end
end

--------------------------------------------------------------
-- settings window
--------------------------------------------------------------
function windowMain()
  ui.text('KIRBY HUD 3D  //  ULTIMATE NEON')
  ui.text('LIVE MOTORSPORT TELEMETRY')
  ui.separator()

  if lastError then
    ui.textWrapped('LAST ERROR: ' .. lastError)
    ui.separator()
  end

  if ui.checkbox('HUD enabled', storage.enabled) then
    storage.enabled = not storage.enabled
  end
  if ui.checkbox('Gothic / Blackletter font', storage.useGothicFont) then
    storage.useGothicFont = not storage.useGothicFont
  end
  if ui.checkbox('Clock face and glow', storage.showBox) then
    storage.showBox = not storage.showBox
  end
  if ui.checkbox('Animated flair & speed rays', storage.showFlair) then
    storage.showFlair = not storage.showFlair
  end
  if ui.checkbox('RPM shift-light bar', storage.showShift) then
    storage.showShift = not storage.showShift
  end
  if ui.checkbox('Throttle / brake meters', storage.showPedals) then
    storage.showPedals = not storage.showPedals
  end
  if ui.checkbox('Drift-angle gauge', storage.showAngle) then
    storage.showAngle = not storage.showAngle
  end
  if ui.checkbox('Header and status', storage.showHeader) then
    storage.showHeader = not storage.showHeader
  end

  ui.separator()
  ui.text('DISPLAY POSITION')
  storage.offBack = ui.slider('Behind / forward (m)', storage.offBack, -6, 10)
  storage.offUp = ui.slider('Height (m)', storage.offUp, -3, 15)
  storage.offSide = ui.slider('Side offset (m)', storage.offSide, -5, 5)

  ui.separator()
  ui.text('GEOMETRY, BRIGHTNESS & FLARE')
  storage.scale = ui.slider('Overall size', storage.scale, 1, 20)
  storage.brightness = ui.slider('Neon brightness (HDR)', storage.brightness, 0.4, 3.0)
  storage.flareIntensity = ui.slider('Flair intensity', storage.flareIntensity, 0, 2.5)
  storage.boxWidth = ui.slider('Frame width', storage.boxWidth, 0.85, 2.0)
  storage.spacing = ui.slider('Layout spacing', storage.spacing, 0.5, 2.0)
  storage.fovResponse = ui.slider('FOV compensation', storage.fovResponse, -1, 2)

  ui.separator()
  ui.text('TELEMETRY RESPONSE')
  storage.smoothing = ui.slider('Smoothing response', storage.smoothing, 1, 30)
  storage.speedMax = ui.slider('Speed scale maximum', storage.speedMax, 80, 500)
  storage.driftMax = ui.slider('Drift gauge range', storage.driftMax, 20, 120)

  ui.separator()
  ui.text(string.format('CAMERA FOV: %.1f DEG', ac.getCameraFOV()))
  ui.text(string.format('LIVE SPEED: %.0f KM/H', telemetry.speed))
  ui.text(string.format('LIVE RPM: %.0f', telemetry.rpm))
end