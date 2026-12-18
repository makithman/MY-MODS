--[[
  Drift Countersteer — CSP Lua app for Assetto Corsa

  Adaptive backie assist. It only does anything when BOTH are true:
    1. The car is doing a backie: sliding rear-first, past the "Backie starts at" drift angle.
    2. Your steering wheel is turned past the trigger angle (720° by default).

  Then it winds the wheel further into the lock you're already turned to (not the opposite lock).
  How fast the wheel moves is set by the car's speed (km/h):
  one wheel speed at low speed, another at high speed, blended in between. On top of that it adapts:
    * Input speed: winding faster than you usually do makes the swing faster (up to 2×), slower makes
                   it slower (down to 0.5×).
    * Timing:      it waits for you to start unwinding; if you don't, it starts at your learned timing.
    * Destination: it winds to how far you wound up, or chases you if you're winding further in
                   yourself.
  Strength (how much of the assist reaches the car, the rest being your own input) is one fixed value,
  or optionally follows the car's speed: one value at low speed, another at high speed, blended in between.
  When the backie is over, it hands the steering back to you.
]]

local APP_NAME = 'Drift Countersteer'

-- Settings (saved between sessions) -------------------------------------------------------------

local DEFAULTS = {
  enabled = true,
  throttleOnly = false,    -- only send the throttle override, never touch the steering
  backieAngle = 100,       -- deg: drift angle past which the car counts as going rear-first (90 = sideways)
  steerTrigger = 720,      -- deg: steering wheel angle you have to pass to trigger the assist
  minSpeed = 20,           -- km/h: no assist below this
  requireThrottle = false, -- only work while you are holding the throttle
  oppositeAmount = 1.0,    -- 0..1: how far into the lock it winds (same side you're turned to)
  swingKmhLow = 30,        -- km/h: at or below this speed, the wheel moves at swingDegLow
  swingDegLow = 300,       -- deg/s of steering wheel
  swingKmhHigh = 100,      -- km/h: at or above this speed, the wheel moves at swingDegHigh
  swingDegHigh = 900,      -- deg/s of steering wheel
  matchSpeed = 0.7,        -- 0..1: how much your input speed speeds up / slows down the swing
  followTiming = true,     -- wait for your unwind before swinging
  followDestination = 0.5, -- 0..1: how much the end point follows where you steer
  strengthBySpeed = false, -- false: use fixedStrength; true: strength follows car speed (below)
  fixedStrength = 1.0,     -- 0..1: strength when it doesn't follow car speed
  speedLow = 30,           -- km/h: at or below this speed, strength = strengthLow
  strengthLow = 0.6,       -- 0..1
  speedHigh = 100,         -- km/h: at or above this speed, strength = strengthHigh
  strengthHigh = 1.0,      -- 0..1
  throttleEnabled = true,  -- send a throttle override while countersteering
  throttleAmount = 1.0,    -- 0..1: minimum throttle while countersteering
  clutchEnabled = false,   -- kick the clutch when the countersteer starts
  clutchDepth = 1.0,       -- 0..1: how far the clutch is pressed during the kick
  clutchTime = 0.15,       -- s: how long the clutch is held in before it's let out
}
local S = ac.storage(DEFAULTS, 'driftCountersteer.')

-- Learned from your driving (saved between sessions).
local LEARNED_DEFAULTS = {
  holdTime = 0.5,   -- s: how long you usually hold the lock before unwinding
  windSpeed = 600,  -- deg/s: how fast you usually wind up
}
local L = ac.storage(LEARNED_DEFAULTS, 'driftCountersteer.learned.')

local BACKIE_EXIT_MARGIN = 15  -- deg: the backie only counts as over this far below the start angle
local HANDBACK_SPEED = 4       -- handing steering back is this many times faster than the swing
local UNWIND_DEG = 30          -- coming back this far from your peak counts as starting your unwind
local CENTER_DEG = 30          -- inside this your wind-up tracking resets
local PREDICT_TIME = 0.25      -- s: how far ahead your steering destination is predicted
local THROTTLE_RAMP_UP = 6     -- throttle override ramps in at this much per second
local THROTTLE_RAMP_DOWN = 3   -- and out at this much per second
local THROTTLE_HELD = 0.1      -- your throttle above this counts as held
local THROTTLE_GRACE = 0.2     -- s: a lift shorter than this doesn't count as letting go
local CLUTCH_RAMP_IN = 30      -- clutch kick goes in at this much per second (near instant)
local CLUTCH_RAMP_OUT = 8      -- and is let out at this much per second

-- Runtime state ------------------------------------------------------------------------------------

local st = {
  angle = 0,          -- smoothed drift angle, 0..180°: 0 = straight ahead, 90 = sideways, 180 = backwards
  backie = false,

  -- Your steering
  user = 0,           -- raw input, -1..1
  userDeg = 0,        -- raw input in steering wheel degrees
  prevUserDeg = nil,
  userRate = 0,       -- deg/s, smoothed
  speedPeak = 0,      -- deg/s, recent peak (decays)
  windPeakDeg = 0,    -- furthest you've wound since you were last near centre (signed)
  windSpeed = 0,      -- fastest you wound outwards since you were last near centre, deg/s

  -- Your throttle
  gasHeld = false,    -- you are holding the throttle right now
  gasReleasedFor = 1, -- s since you last held it
  throttleOk = true,  -- "only when throttle is held" is satisfied (or switched off)

  -- Assist
  phase = 'idle',     -- 'idle' | 'armed' | 'swing' | 'handback'
  lockSign = 1,       -- side you wound up to
  armedTime = 0,
  swingPeak = 0,      -- latched wind-up at swing start
  swingWindSpeed = 0,
  out = 0,            -- steering we are writing, -1..1
  dest = 0,           -- current swing destination, -1..1
  rate = 0,           -- current swing speed, lock units per second
  carSwingDeg = 0,    -- wheel speed set by car speed, deg/s
  inputFactor = 1,    -- how much your input speed is scaling it
  strength = 1,       -- current strength from car speed, 0..1
  throttle = 0,       -- throttle override being sent, 0..1
  clutch = 0,         -- clutch kick being sent, 0..1 (0 = not pressed)
  clutchTimer = 0,    -- s of clutch kick left
}

-- Steering override --------------------------------------------------------------------------------

local controls = nil -- nil = not requested yet, false = unavailable

local function acquireControls()
  if controls == nil then
    local ok, c = pcall(ac.overrideCarControls, 0)
    controls = ok and c or false
    if controls then
      -- Leave everything except steering to the driver.
      controls.steer = math.huge
      controls.gas, controls.brake, controls.handbrake = 0, 0, 0
      controls.clutch = 1
      controls.requestedGearIndex = 0
      controls.mguhMode = -1
      if ac.CarControlsInput and ac.CarControlsInput.Flag then
        controls.kers = ac.CarControlsInput.Flag.Skip
      end
    end
  end
  return controls or nil
end

-- Gives steering back to you (throttle override is handled separately so it can ramp out).
local function releaseControls()
  if controls then controls.steer = math.huge end
end

local function cutThrottle()
  st.throttle = 0
  st.clutch, st.clutchTimer = 0, 0
  if controls then
    controls.gas = 0
    controls.clutch = 1 -- 1 = clutch released (driver's own clutch is used)
  end
end

local function stop()
  st.phase = 'idle'
  releaseControls()
end

local function resetState()
  st.angle, st.backie = 0, false
  st.prevUserDeg = nil
  st.windPeakDeg, st.windSpeed, st.speedPeak = 0, 0, 0
  stop()
  cutThrottle()
end

ac.onRelease(function ()
  releaseControls()
  cutThrottle()
end)
ac.onCarJumped(0, resetState)
ac.onCarSwap(0, resetState)

local function readUserSteer()
  if physics and physics.allowed and physics.allowed() then
    local c = physics.getCarInputControls()
    if c then return c.steer end
  end
  return ac.getControllerSteerValue() or 0
end

-- Your own throttle input, not including our throttle override.
local function readUserThrottle()
  if physics and physics.allowed and physics.allowed() then
    local c = physics.getCarInputControls()
    if c then return c.gas end
  end
  return ac.isControllerGasPressed() and 1 or 0
end

local function dot(a, b) return a.x * b.x + a.y * b.y + a.z * b.z end

local function steerLockOf(car)
  return car.steerLock > 0 and car.steerLock or 450
end

-- Two-point speed curve: flat below the low speed, flat above the high speed, straight line in between.
local function speedCurve(speedKmh, kmhLow, valueLow, kmhHigh, valueHigh)
  return math.lerp(valueLow, valueHigh, math.lerpInvSat(speedKmh, kmhLow, math.max(kmhHigh, kmhLow + 1)))
end

local function strengthForSpeed(speedKmh)
  return speedCurve(speedKmh, S.speedLow, S.strengthLow, S.speedHigh, S.strengthHigh)
end

-- How fast the steering wheel moves when countersteering, deg/s, from car speed.
local function swingDegForSpeed(speedKmh)
  return speedCurve(speedKmh, S.swingKmhLow, S.swingDegLow, S.swingKmhHigh, S.swingDegHigh)
end

-- Tracking your inputs ---------------------------------------------------------------------------

local function trackDriver(lock, dt)
  st.user = readUserSteer()
  st.userDeg = st.user * lock
  local rawRate = st.prevUserDeg and (st.userDeg - st.prevUserDeg) / dt or 0
  st.prevUserDeg = st.userDeg
  st.userRate = math.applyLag(st.userRate, math.clamp(rawRate, -5000, 5000), 0.5, dt)
  st.speedPeak = math.max(math.abs(st.userRate), st.speedPeak * 0.25 ^ dt) -- halves every 0.5 s

  if math.abs(st.userDeg) < CENTER_DEG then
    st.windPeakDeg, st.windSpeed = 0, 0
  else
    if math.sign(st.userDeg) ~= math.sign(st.windPeakDeg) or math.abs(st.userDeg) > math.abs(st.windPeakDeg) then
      st.windPeakDeg = st.userDeg
    end
    if st.userRate * st.userDeg > 0 then -- moving outwards
      st.windSpeed = math.max(st.windSpeed, math.abs(st.userRate))
    end
  end
end

local function learnHoldTime(sample, weight)
  L.holdTime = math.clamp(math.lerp(L.holdTime, sample, weight), 0.05, 3)
end

local function beginSwing(startOut, lock)
  if st.phase ~= 'swing' and S.clutchEnabled then
    st.clutchTimer = S.clutchTime -- clutch kick as the countersteer starts
  end
  st.phase = 'swing'
  st.out = math.clamp(startOut, -1, 1)
  st.swingPeak = math.max(math.abs(st.windPeakDeg), math.abs(st.out) * lock)
  st.swingWindSpeed = st.windSpeed
  st.dest = st.lockSign * S.oppositeAmount
end

-- Main update ------------------------------------------------------------------------------------

local toggleButton = ac.ControlButton('driftCountersteer/Toggle assist')

function script.update(dt)
  if toggleButton:pressed() then
    S.enabled = not S.enabled
    ac.setMessage(APP_NAME, S.enabled and 'Backie assist enabled' or 'Backie assist disabled')
  end

  local car = ac.getCar(0)
  local sim = ac.getSim()
  if not car or sim.isReplayActive or not car.isUserControlled then
    stop()
    cutThrottle()
    return
  end
  if sim.isPaused or dt <= 0 then return end
  dt = math.min(dt, 0.1)

  -- Drift angle from 0 to 180°, no matter which way the car is sliding.
  local vSide = math.abs(dot(car.velocity, car.side))
  local vFwd = dot(car.velocity, car.look)
  local rawAngle = car.speedMs > 1 and math.deg(math.atan2(vSide, vFwd)) or 0
  st.angle = math.applyLag(st.angle, rawAngle, 0.35, dt)

  if st.backie then
    st.backie = st.angle > S.backieAngle - BACKIE_EXIT_MARGIN and car.speedKmh > S.minSpeed - 5
  else
    st.backie = st.angle > S.backieAngle and car.speedKmh > S.minSpeed and car.gear >= 0
  end

  st.strength = S.strengthBySpeed and strengthForSpeed(car.speedKmh) or S.fixedStrength

  local lock = steerLockOf(car)
  trackDriver(lock, dt)

  st.gasHeld = readUserThrottle() > THROTTLE_HELD
  st.gasReleasedFor = st.gasHeld and 0 or st.gasReleasedFor + dt
  st.throttleOk = not S.requireThrottle or st.gasReleasedFor < THROTTLE_GRACE

  -- Backie over, throttle let go (if required), or assist switched off: stand down.
  if not S.enabled or not st.backie or not st.throttleOk then
    if st.phase == 'armed' then
      st.phase = 'idle'
    elseif st.phase == 'swing' then
      st.phase = 'handback'
      -- Learn how fast you usually wind up, so "Match my input speed" is relative to your normal.
      if st.swingWindSpeed > 50 then
        L.windSpeed = math.clamp(math.lerp(L.windSpeed, st.swingWindSpeed, 0.2), 50, 5000)
      end
    end
  end

  -- Trigger: backie + steering wheel past the trigger angle.
  if st.phase == 'idle' then
    -- While idle, car.steer is purely your steering.
    if S.enabled and st.backie and st.throttleOk and math.abs(car.steer) > S.steerTrigger and acquireControls() then
      st.phase = 'armed'
      st.armedTime = 0
      st.lockSign = car.steer > 0 and 1 or -1
    end
  elseif st.phase == 'handback' then
    -- Wound past the trigger again before the hand-back finished: swing again from where we are.
    if S.enabled and st.backie and st.throttleOk and math.abs(st.userDeg) > S.steerTrigger then
      st.lockSign = st.userDeg > 0 and 1 or -1
      beginSwing(st.out, lock)
    end
  end

  -- Timing: wait for your unwind, or start at your learned timing.
  if st.phase == 'armed' then
    st.armedTime = st.armedTime + dt
    local unwound = math.abs(st.windPeakDeg) - st.userDeg * st.lockSign
    if not S.followTiming or S.throttleOnly then
      beginSwing(car.steer / lock, lock)
    elseif unwound > UNWIND_DEG then
      learnHoldTime(st.armedTime, 0.3)
      beginSwing(car.steer / lock, lock)
    elseif st.armedTime > L.holdTime * 1.5 then
      -- You held longer than usual: nudge the learned timing up a little so it can follow you.
      learnHoldTime(st.armedTime, 0.15)
      beginSwing(car.steer / lock, lock)
    end
  end

  -- Throttle override: ramps in while countersteering, ramps out afterwards. AC uses whichever is
  -- higher, your throttle or this, so pressing harder always works.
  local throttleTarget = (st.phase == 'swing' and S.throttleEnabled) and S.throttleAmount or 0
  local throttleRate = (throttleTarget > st.throttle and THROTTLE_RAMP_UP or THROTTLE_RAMP_DOWN) * dt
  st.throttle = st.throttle + math.clamp(throttleTarget - st.throttle, -throttleRate, throttleRate)
  if controls then controls.gas = st.throttle end

  -- Clutch kick: pressed in when the swing starts, held for clutchTime, then let out.
  local clutchTarget = (S.clutchEnabled and st.clutchTimer > 0) and S.clutchDepth or 0
  st.clutchTimer = math.max(0, st.clutchTimer - dt)
  local clutchRate = (clutchTarget > st.clutch and CLUTCH_RAMP_IN or CLUTCH_RAMP_OUT) * dt
  st.clutch = st.clutch + math.clamp(clutchTarget - st.clutch, -clutchRate, clutchRate)
  if controls then controls.clutch = 1 - st.clutch end

  -- Throttle-only mode: never touch the steering. Nothing to hand back either, so the throttle
  -- just ramps out once the backie is over.
  if S.throttleOnly then
    releaseControls()
    st.out = st.user
    if st.phase == 'handback' then st.phase = 'idle' end
    return
  end

  if st.phase == 'idle' or st.phase == 'armed' then
    releaseControls()
    st.out = st.user
    return
  end

  -- Speed: car speed sets how fast the wheel moves; your input speed (compared to your usual)
  -- makes it faster or slower than that, between 0.5× and 2×.
  st.carSwingDeg = swingDegForSpeed(car.speedKmh)
  local yourInput = math.max(st.swingWindSpeed, st.speedPeak)
  local ratio = yourInput > 1 and yourInput / math.max(L.windSpeed, 50) or 1
  st.inputFactor = math.clamp(ratio, 0.5, 2) ^ S.matchSpeed
  local rate = math.max(st.carSwingDeg * st.inputFactor / lock, 0.05)

  local target
  if st.phase == 'swing' then
    -- Destination: further into the lock you're already turned to (not the opposite lock),
    -- blended with where you are heading.
    local towards = st.lockSign
    local fixedDest = towards * S.oppositeAmount
    local predicted = math.clamp(st.user + st.userRate / lock * PREDICT_TIME, -1, 1)
    local yourDest = towards * math.saturate(st.swingPeak / lock) * S.oppositeAmount -- how far you wound up
    if predicted * towards > math.abs(yourDest) then
      yourDest = predicted -- you're winding further in yourself: go where you're going
    end
    st.dest = math.applyLag(st.dest, math.lerp(fixedDest, yourDest, S.followDestination), 0.6, dt)
    target = st.dest
  else
    target = st.user
    rate = math.max(rate * HANDBACK_SPEED, st.speedPeak / lock)
  end
  st.rate = rate

  local step = rate * dt
  st.out = st.out + math.clamp(target - st.out, -step, step)

  if st.phase == 'handback' and math.abs(st.out - st.user) < 0.02 then
    stop()
    return
  end

  local c = acquireControls()
  if not c then
    stop()
    return
  end
  -- Strength: how much of the assist reaches the car, the rest is your own input.
  c.steer = math.lerp(st.user, st.out, st.strength)
end

-- UI ---------------------------------------------------------------------------------------------

local colBg = rgbm(1, 1, 1, 0.07)
local colTick = rgbm(1, 1, 1, 0.35)
local colCenter = rgbm(1, 1, 1, 0.5)
local colAccent = rgbm(1, 0.55, 0.1, 1)
local colDest = rgbm(1, 0.85, 0.2, 1)
local colInfo = rgbm(0.35, 0.7, 1, 1)
local colUser = rgbm(0.85, 0.85, 0.9, 1)
local colGood = rgbm(0.35, 0.85, 0.45, 1)
local colBad = rgbm(1, 0.4, 0.35, 1)
local colDim = rgbm(0.6, 0.6, 0.65, 1)

local BAR_H = 22

-- Bar filled from the left, 0..1, with an optional tick.
local function fillBar(fraction, color, label, tick)
  local w = ui.availableSpaceX()
  local p = ui.getCursor()
  ui.drawRectFilled(p, vec2(p.x + w, p.y + BAR_H), colBg, 3)
  ui.drawRectFilled(vec2(p.x, p.y + 2), vec2(p.x + w * math.saturate(fraction), p.y + BAR_H - 2), color, 2)
  if tick then
    local tx = p.x + w * math.saturate(tick)
    ui.drawSimpleLine(vec2(tx, p.y), vec2(tx, p.y + BAR_H), colTick, 2)
  end
  ui.drawTextClipped(label, p, vec2(p.x + w, p.y + BAR_H), rgbm.colors.white, vec2(0.5, 0.5))
  ui.dummy(vec2(w, BAR_H))
end

-- Bar centred on zero, with symmetric ticks, your-input marker and destination marker.
local function centeredBar(value, range, color, label, tick, marker, dest)
  local w = ui.availableSpaceX()
  local p = ui.getCursor()
  local cx = p.x + w / 2
  local function xOf(v) return cx + math.clamp(v / range, -1, 1) * w / 2 end
  ui.drawRectFilled(p, vec2(p.x + w, p.y + BAR_H), colBg, 3)
  local x = xOf(value)
  ui.drawRectFilled(vec2(math.min(cx, x), p.y + 2), vec2(math.max(cx, x), p.y + BAR_H - 2), color, 2)
  if tick then
    ui.drawSimpleLine(vec2(xOf(tick), p.y), vec2(xOf(tick), p.y + BAR_H), colTick, 2)
    ui.drawSimpleLine(vec2(xOf(-tick), p.y), vec2(xOf(-tick), p.y + BAR_H), colTick, 2)
  end
  if dest then
    local dx = xOf(dest)
    ui.drawRectFilled(vec2(dx - 2, p.y - 3), vec2(dx + 2, p.y + BAR_H + 3), colDest)
  end
  if marker then
    local mx = xOf(marker)
    ui.drawRectFilled(vec2(mx - 1.5, p.y), vec2(mx + 1.5, p.y + BAR_H), colUser)
  end
  ui.drawSimpleLine(vec2(cx, p.y), vec2(cx, p.y + BAR_H), colCenter)
  ui.drawTextClipped(label, p, vec2(p.x + w, p.y + BAR_H), rgbm.colors.white, vec2(0.5, 0.5))
  ui.dummy(vec2(w, BAR_H))
end

-- Value-vs-speed curve with a dot for the current speed.
local function curveGraph(speedKmh, kmhLow, valueLow, kmhHigh, valueHigh, maxValue, topLabel)
  local w, h, pad = ui.availableSpaceX(), 56, 5
  local p = ui.getCursor()
  local maxSpeed = math.max(kmhHigh * 1.3, 120)
  local high = math.max(kmhHigh, kmhLow + 1)
  local function pt(speed, value)
    return vec2(p.x + w * math.saturate(speed / maxSpeed),
      p.y + pad + (h - pad * 2) * (1 - math.saturate(value / maxValue)))
  end
  ui.drawRectFilled(p, vec2(p.x + w, p.y + h), colBg, 3)
  local a, b = pt(0, valueLow), pt(kmhLow, valueLow)
  local c, d = pt(high, valueHigh), pt(maxSpeed, valueHigh)
  ui.drawLine(a, b, colInfo, 2)
  ui.drawLine(b, c, colInfo, 2)
  ui.drawLine(c, d, colInfo, 2)
  ui.drawCircleFilled(pt(speedKmh, speedCurve(speedKmh, kmhLow, valueLow, kmhHigh, valueHigh)), 4, colAccent)
  ui.drawTextClipped('0', vec2(p.x + 4, p.y), vec2(p.x + w, p.y + h - 2), colDim, vec2(0, 1))
  ui.drawTextClipped(string.format('%.0f km/h', maxSpeed), p, vec2(p.x + w - 4, p.y + h - 2), colDim, vec2(1, 1))
  if topLabel then
    ui.drawTextClipped(topLabel, vec2(p.x + 4, p.y + 2), vec2(p.x + w, p.y + h), colDim, vec2(0, 0))
  end
  ui.dummy(vec2(w, h))
end

local function tooltip(text)
  if ui.itemHovered() then ui.setTooltip(text) end
end

local function slider(id, key, min, max, fmt, scale, help)
  scale = scale or 1
  ui.setNextItemWidth(ui.availableSpaceX())
  local v, changed = ui.slider(id, S[key] * scale, min, max, fmt)
  if changed then S[key] = v / scale end
  if help then tooltip(help) end
end

function windowMain(dt)
  local car = ac.getCar(0)
  if not car then return end
  local lock = steerLockOf(car)
  local assisting = st.phase == 'swing' or st.phase == 'handback'

  -- Status
  if ui.checkbox('Enabled', S.enabled) then S.enabled = not S.enabled end
  ui.sameLine(0, 16)
  if not S.enabled then
    ui.textColored('OFF', colDim)
  elseif controls == false then
    ui.textColored('Steering override unavailable', colBad)
  elseif st.phase == 'swing' then
    if S.throttleOnly then
      ui.textColored(S.throttleEnabled and 'BACKIE: throttle override' or 'BACKIE (throttle override is off)', colAccent)
    else
      ui.textColored(st.throttle > 0.01 and 'BACKIE: winding into lock + throttle' or 'BACKIE: winding into lock', colAccent)
    end
  elseif st.phase == 'handback' then
    ui.textColored('Handing steering back', colInfo)
  elseif st.phase == 'armed' then
    ui.textColored(string.format('Armed: unwind to start (auto in %.1fs)',
      math.max(0, L.holdTime * 1.5 - st.armedTime)), colGood)
  elseif st.backie and not st.throttleOk then
    ui.textColored('Backie: hold the throttle to arm', colGood)
  elseif st.backie then
    ui.textColored(string.format('Backie: turn past %.0f° to trigger', S.steerTrigger), colGood)
  else
    ui.textColored('Waiting for a backie', colDim)
  end
  if controls == false then
    ui.textWrapped('Your CSP version (or this online server) does not allow apps to control steering.')
  end

  ui.offsetCursorY(4)

  -- Drift angle: 0..180°, tick at the backie start angle
  fillBar(st.angle / 180, st.backie and colAccent or colInfo,
    string.format('Drift angle %.0f°%s', st.angle, st.backie and '  ·  BACKIE' or ''),
    S.backieAngle / 180)

  ui.offsetCursorY(6)

  -- Steering: fill = sent to the car, white = your input, yellow = destination, ticks = trigger
  local range = math.max(lock, S.steerTrigger) * 1.05
  centeredBar(car.steer, range, assisting and colAccent or colDim,
    string.format('Steering %.0f°  (trigger %.0f°)', math.abs(car.steer), S.steerTrigger),
    S.steerTrigger, st.userDeg, (st.phase == 'swing' and not S.throttleOnly) and st.dest * lock or nil)
  tooltip('Fill: steering sent to the car. White: your own input. Yellow: where the swing is heading. Ticks: trigger angle.')

  ui.offsetCursorY(4)
  if lock < S.steerTrigger then
    ui.textColored(string.format('This car only steers %.0f° each way: lower the trigger.', lock), colBad)
  else
    ui.textColored(string.format('Car steering lock: %.0f° each way', lock), colDim)
  end

  ui.offsetCursorY(4)
  fillBar(st.strength, assisting and colAccent or colInfo,
    S.strengthBySpeed and string.format('Strength %.0f%% at %.0f km/h', st.strength * 100, car.speedKmh)
      or string.format('Strength %.0f%%', st.strength * 100))
  tooltip('How much of the assist reaches the car right now (see Strength below).\nThe rest is your own steering.')

  ui.offsetCursorY(4)
  local throttleOn = st.throttle > 0.01
  fillBar(car.gas, throttleOn and colAccent or colInfo,
    string.format('Throttle %.0f%%%s%s', car.gas * 100,
      throttleOn and string.format('  (override %.0f%%)', st.throttle * 100) or '',
      st.gasHeld and '  · you: held' or ''),
    S.throttleEnabled and S.throttleAmount or nil)
  tooltip('Fill: throttle the car is getting. Tick: the override amount sent while countersteering.')
  ui.offsetCursorY(4)

  -- What it has picked up from you
  local peak = assisting and st.swingPeak or math.abs(st.windPeakDeg)
  local windSpeed = assisting and st.swingWindSpeed or st.windSpeed
  ui.textColored(string.format('Your wind-up: %.0f° at %.0f°/s', peak, windSpeed), colInfo)
  ui.textColored(string.format('Usually: wind at %.0f°/s, unwind after %.2f s (learned)', L.windSpeed, L.holdTime), colInfo)
  if st.phase == 'swing' and not S.throttleOnly then
    ui.textColored(string.format('Swing: %.0f°/s (car %.0f°/s × you %.2f) towards %.0f°',
      st.rate * lock, st.carSwingDeg, st.inputFactor, math.abs(st.dest * lock)), colDest)
  else
    ui.textColored(string.format('Wheel speed at %.0f km/h: %.0f°/s  ·  your input %.0f°/s',
      car.speedKmh, swingDegForSpeed(car.speedKmh), st.speedPeak), colDim)
  end

  ui.offsetCursorY(6)
  ui.separator()
  if ui.checkbox('Throttle override only (no steering)', S.throttleOnly) then
    S.throttleOnly = not S.throttleOnly
  end
  tooltip('Turns off all the steering settings. When the trigger below is met, the app only sends\nthe throttle override and never touches your steering.')
  local throttleOnly = S.throttleOnly

  ui.header('Trigger')
  slider('##backie', 'backieAngle', 60, 170, 'Backie starts at: %.0f°', 1,
    'Drift angle where the car counts as going rear-first.\n90° = fully sideways, 180° = straight backwards.')
  slider('##trigger', 'steerTrigger', 90, 1080, 'Steering trigger: %.0f°', 1,
    'Your steering wheel has to be turned past this angle (either way) during a backie.')
  slider('##minspd', 'minSpeed', 0, 80, 'Min speed: %.0f km/h', 1,
    'No assist below this speed.')
  if ui.checkbox('Only when throttle is held', S.requireThrottle) then
    S.requireThrottle = not S.requireThrottle
  end
  tooltip('The assist only arms and steers while you are holding the throttle yourself.\nLet go (for longer than 0.2 s) and it hands the steering back.\nThe app\'s own throttle override doesn\'t count, only your pedal or key.')

  -- Steering settings: greyed out in throttle-only mode.
  if throttleOnly then ui.pushDisabled() end

  ui.header('Wheel speed by car speed')
  local swingMax = math.max(S.swingDegLow, S.swingDegHigh, 100) * 1.15
  curveGraph(car.speedKmh, S.swingKmhLow, S.swingDegLow, S.swingKmhHigh, S.swingDegHigh,
    swingMax, string.format('%.0f°/s', swingMax))
  ui.offsetCursorY(2)
  slider('##swkmlo', 'swingKmhLow', 0, 300, 'Low speed: %.0f km/h', 1,
    'At or below this car speed the wheel moves at the low-speed wheel speed.')
  slider('##swdeglo', 'swingDegLow', 30, 3000, 'Wheel speed at low speed: %.0f°/s', 1,
    'How fast the steering wheel moves when countersteering at low car speed.')
  slider('##swkmhi', 'swingKmhHigh', 0, 300, 'High speed: %.0f km/h', 1,
    'At or above this car speed the wheel moves at the high-speed wheel speed. In between it blends smoothly.')
  slider('##swdeghi', 'swingDegHigh', 30, 3000, 'Wheel speed at high speed: %.0f°/s', 1,
    'How fast the steering wheel moves when countersteering at high car speed.\nSet it lower than the low-speed value if you want slower swings when going faster.')

  ui.header('Strength')
  if ui.checkbox('Change strength with car speed', S.strengthBySpeed) then
    S.strengthBySpeed = not S.strengthBySpeed
  end
  tooltip('Strength is how much of the assist reaches the car (the rest is your own steering).\nIt is separate from wheel speed above, which is how fast the wheel moves.\nOff = one fixed strength.')
  if S.strengthBySpeed then
    curveGraph(car.speedKmh, S.speedLow, S.strengthLow, S.speedHigh, S.strengthHigh, 1, nil)
    ui.offsetCursorY(2)
    slider('##spdlo', 'speedLow', 0, 300, 'Low speed: %.0f km/h', 1,
      'At or below this speed the assist uses the low-speed strength.')
    slider('##strlo', 'strengthLow', 0, 100, 'Strength at low speed: %.0f%%', 100,
      'How much of the assist reaches the car at low speed. The rest is your own steering.')
    slider('##spdhi', 'speedHigh', 0, 300, 'High speed: %.0f km/h', 1,
      'At or above this speed the assist uses the high-speed strength. In between it blends smoothly.')
    slider('##strhi', 'strengthHigh', 0, 100, 'Strength at high speed: %.0f%%', 100,
      'How much of the assist reaches the car at high speed. Set it lower than the low-speed\nstrength if you want the assist to back off as you go faster.')
  else
    slider('##strfixed', 'fixedStrength', 0, 100, 'Strength: %.0f%%', 100,
      'How much of the assist reaches the car. 100% = the assist fully controls the steering\nwhile countersteering; the rest is your own steering.')
  end

  ui.header('Adapt to you')
  slider('##mspeed', 'matchSpeed', 0, 100, 'Match my input speed: %.0f%%', 100,
    'Winding up faster than you usually do makes the swing faster (up to 2×), slower makes it slower\n(down to 0.5×), on top of the wheel speed set by car speed. 0% = car speed only.')
  if ui.checkbox('Follow my timing', S.followTiming) then S.followTiming = not S.followTiming end
  tooltip('Waits for you to start unwinding before it swings. If you don\'t, it starts at your learned timing.\nOff = swings the moment you pass the trigger.')
  slider('##mdest', 'followDestination', 0, 100, 'Follow my destination: %.0f%%', 100,
    'How much the end point follows you: how far you wound up, or further if you are winding\nfurther in yourself. 0% = always the fixed lock amount below.')
  if ui.button('Reset learned timing & speed', vec2(ui.availableSpaceX(), 0)) then
    for k, v in pairs(LEARNED_DEFAULTS) do L[k] = v end
  end

  ui.header('Lock')
  slider('##opp', 'oppositeAmount', 0, 100, 'Lock amount: %.0f%%', 100,
    'How far into the lock it winds, on the same side you are turned to. 100% = full lock.')

  if throttleOnly then ui.popDisabled() end

  ui.header('Throttle')
  if throttleOnly and not S.throttleEnabled then
    ui.textColored('Throttle override is off, so the app does nothing right now.', colBad)
  end
  if ui.checkbox('Throttle override while countersteering', S.throttleEnabled) then
    S.throttleEnabled = not S.throttleEnabled
  end
  tooltip('Sends throttle while the assist is winding into the lock. It ramps in when the swing starts\nand ramps out when steering is handed back.')
  if not S.throttleEnabled then ui.pushDisabled() end
  slider('##thr', 'throttleAmount', 0, 100, 'Throttle: %.0f%%', 100,
    'Minimum throttle while countersteering. If you press harder, your throttle is used instead.')
  if not S.throttleEnabled then ui.popDisabled() end

  ui.header('Clutch')
  if ui.checkbox('Clutch kick when countersteer starts', S.clutchEnabled) then
    S.clutchEnabled = not S.clutchEnabled
  end
  tooltip('Kicks the clutch the moment the assist starts winding into the lock,\nlike the throttle override. It is pressed in, held briefly, then let out.')
  if not S.clutchEnabled then ui.pushDisabled() end
  slider('##clDepth', 'clutchDepth', 0, 100, 'Clutch depth: %.0f%%', 100,
    'How far the clutch is pressed during the kick. 100% = fully in.')
  slider('##clTime', 'clutchTime', 0.02, 1, 'Clutch hold: %.2f s', 1,
    'How long the clutch stays in before it is let out.')
  if not S.clutchEnabled then ui.popDisabled() end
  if st.clutch > 0.01 then
    ui.textColored(string.format('Clutch kick: %.0f%%', st.clutch * 100), colAccent)
  end

  ui.offsetCursorY(6)
  ui.separator()
  ui.text('Toggle hotkey:')
  ui.sameLine()
  toggleButton:control(vec2(ui.availableSpaceX(), 0))

  ui.offsetCursorY(6)
  if ui.button('Reset settings', vec2(ui.availableSpaceX(), 0)) then
    for k, v in pairs(DEFAULTS) do S[k] = v end
  end
end
