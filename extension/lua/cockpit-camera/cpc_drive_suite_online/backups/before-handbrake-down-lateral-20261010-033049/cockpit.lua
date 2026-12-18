local sourceDirectory = (debug.getinfo(1, 'S').source or ''):match('^@(.+[\\/])')
local referenceChunk = assert(loadfile((sourceDirectory or '') .. 'drift_yaw_reference.lua'))
local driftYawReference = referenceChunk()
local referenceYawState = driftYawReference.new()
-- CPC Drive Suite Online 3.9.2 — NeckFX Cockpit Backend
-- Select this script in CSP NeckFX. The shelf app sends live settings through
-- a typed global connection; this script applies them to NeckFX every frame.

local sim = ac.getSim()

-- Oval XY movement: positive X is right and positive Y is up.
local ovalEnabled = true
local ovalWidth = 0.035
local ovalHeight = 0.015
local ovalSpeed = 0.65
local ovalClockwise = true

local link = ac.connect({
  ac.StructItem.key('cpc.drive.suite.online.neckfx.v3'),
  appSequence = ac.StructItem.uint32(),
  backendSequence = ac.StructItem.uint32(),
  backendPresent = ac.StructItem.boolean(),
  suiteEnabled = ac.StructItem.boolean(),
  neckEnabled = ac.StructItem.boolean(),
  neckDynamicMovement = ac.StructItem.boolean(),
  motionUpdateFps = ac.StructItem.float(),
  neckOverallSpeed = ac.StructItem.float(),
  neckGForceAtFull = ac.StructItem.float(),
  neckEffectSpeedCap = ac.StructItem.float(),
  neckEffectSpeedCapMph = ac.StructItem.boolean(),
  neckGearFilterEnabled = ac.StructItem.boolean(),
  neckGearFilterActive = ac.StructItem.boolean(),
  neckMoveXDistance = ac.StructItem.float(),
  neckMoveXSpeed = ac.StructItem.float(),
  neckMoveYDistance = ac.StructItem.float(),
  neckMoveYSpeed = ac.StructItem.float(),
  neckMoveZDistance = ac.StructItem.float(),
  neckMoveZSpeed = ac.StructItem.float(),
  neckYawAngle = ac.StructItem.float(),
  neckYawSpeed = ac.StructItem.float(),
  neckPitchAngle = ac.StructItem.float(),
  neckPitchSpeed = ac.StructItem.float(),
  neckRollAngle = ac.StructItem.float(),
  neckRollSpeed = ac.StructItem.float(),
  neckDriftYawAngle = ac.StructItem.float(),
  neckDriftYawSpeed = ac.StructItem.float(),
  neckDriftYawFullSlipAngle = ac.StructItem.float(),
  neckDriftYawCameraActive = ac.StructItem.boolean(),
  neckDriftRollAngle = ac.StructItem.float(),
  neckDriftRollSpeed = ac.StructItem.float(),
  neckDriftYawBackDistance = ac.StructItem.float(),
  neckDriftYawBackReverse = ac.StructItem.boolean(),
  neckDriftYUpDistance = ac.StructItem.float(),
  neckDriftYUpSpeed = ac.StructItem.float(),
  neckDriftPitchAngle = ac.StructItem.float(),
  neckDriftPitchReverse = ac.StructItem.boolean(),
  neckDriftPitchSpeed = ac.StructItem.float(),
  neckRoadPitchAngle = ac.StructItem.float(),
  neckRoadPitchSpeed = ac.StructItem.float(),
  neckBankRollAngle = ac.StructItem.float(),
  neckBankRollSpeed = ac.StructItem.float(),
  neckSpeedAngleStartKmh = ac.StructItem.float(),
  neckSpeedAngleFullKmh = ac.StructItem.float(),
  neckSpeedPitchAngle = ac.StructItem.float(),
  neckSpeedPitchSpeed = ac.StructItem.float(),
  neckSpeedYawAngle = ac.StructItem.float(),
  neckSpeedYawSpeed = ac.StructItem.float(),
  neckSpeedRollAngle = ac.StructItem.float(),
  neckSpeedRollSpeed = ac.StructItem.float(),
  neckHiddenJerkAtFull = ac.StructItem.float(),
  neckHiddenYawRateAtFull = ac.StructItem.float(),
  neckHiddenYawAngle = ac.StructItem.float(),
  neckHiddenYawSpeed = ac.StructItem.float(),
  neckHiddenPitchAngle = ac.StructItem.float(),
  neckHiddenPitchSpeed = ac.StructItem.float(),
  neckHiddenRollAngle = ac.StructItem.float(),
  neckHiddenRollSpeed = ac.StructItem.float(),
  neckMixYawToRoll = ac.StructItem.float(),
  neckMixRollToYaw = ac.StructItem.float(),
  neckMixPitchToRoll = ac.StructItem.float(),
  neckMixRollToPitch = ac.StructItem.float(),
  neckMixXToZ = ac.StructItem.float(),
  neckMixZToX = ac.StructItem.float(),
  neckMixYToZ = ac.StructItem.float(),
  neckMixZToY = ac.StructItem.float(),
  neckSlideFollowing = ac.StructItem.boolean(),
  neckSlidingLookMult = ac.StructItem.float(),
  neckTrackFollowing = ac.StructItem.boolean(),
  neckTrackFollowingMult = ac.StructItem.float(),
  neckSteeringMult = ac.StructItem.float(),
  neckLookaheadDistance = ac.StructItem.float(),
  neckEffectStrength = ac.StructItem.float(),
  neckOutputX = ac.StructItem.float(),
  neckOutputY = ac.StructItem.float(),
  neckOutputZ = ac.StructItem.float(),
  neckOutputYaw = ac.StructItem.float(),
  neckOutputPitch = ac.StructItem.float(),
  neckOutputRoll = ac.StructItem.float(),
  neckOvalWidth = ac.StructItem.float(),
  neckOvalHeight = ac.StructItem.float(),
  neckOvalSpeed = ac.StructItem.float(),
  neckTraditionalRollEnabled = ac.StructItem.boolean(),
  neckRollShakeEnabled = ac.StructItem.boolean(),
  neckCombineRollShake = ac.StructItem.boolean(),
  neckRollShakeSpeed = ac.StructItem.float(),
  neckRollEnabled = ac.StructItem.boolean(),

  -- Mirror Glide: symmetric sweep response (signed X / yaw / roll)
  neckMirrorGlideEnabled = ac.StructItem.boolean(),
  neckMirrorGlideDistance = ac.StructItem.float(),
  neckMirrorGlideYawAngle = ac.StructItem.float(),
  neckMirrorGlideRollAngle = ac.StructItem.float(),
  neckMirrorGlideThreshold = ac.StructItem.float(),
  neckMirrorGlideHold = ac.StructItem.float(),
  neckMirrorGlideSpeed = ac.StructItem.float(),
  neckMirrorGlideBias = ac.StructItem.float(),
  neckMirrorGlideInvert = ac.StructItem.boolean(),

  -- Sweep Crest Lift: symmetric vertical lift on every sweep (direction-independent)
  neckSweepCrestLiftEnabled = ac.StructItem.boolean(),
  neckSweepCrestLiftDistance = ac.StructItem.float(),
  neckSweepCrestLiftSpeed = ac.StructItem.float(),

  -- Telemetry for the app's live readouts
  neckMirrorGlideLevel = ac.StructItem.float(),
  neckMirrorGlideDirection = ac.StructItem.float(),
  neckSweepCrestLift = ac.StructItem.float(),
  neckHandbrakeTiltEnabled = ac.StructItem.boolean(),
  neckHandbrakeTiltAngle = ac.StructItem.float(),
  neckHandbrakeLookDownAngle = ac.StructItem.float(),
  neckHandbrakeLateralDistance = ac.StructItem.float(),
  neckHandbrakeTiltSpeed = ac.StructItem.float(),
  neckHandbrakeTiltReturnSpeed = ac.StructItem.float(),
  neckHandbrakeTiltFullSteer = ac.StructItem.float(),
  neckHandbrakeTiltReverse = ac.StructItem.boolean(),
  neckSweepCount = ac.StructItem.uint32()
}, true, ac.SharedNamespace.Global)

local state = {
  x = 0, y = 0, z = 0,
  yaw = 0, pitch = 0, roll = 0,
  driftYaw = 0, driftYUp = 0, driftPitch = 0, roadPitch = 0, bankRoll = 0,
  hiddenYaw = 0, hiddenPitch = 0, hiddenRoll = 0,
  lastAccelX = 0, lastAccelY = 0, lastAccelZ = 0,
  lastYawRate = 0,
  handbrakeRoll = 0,
  rollShakePhase = 0,
  ovalPhase = 0,
  motionUpdateAccumulator = 0,
  speedPitch = 0, speedYaw = 0, speedRoll = 0,
  lastAppSequence = nil, appAge = 0,
  effectStrength = 0,
  outputX = 0, outputY = 0, outputZ = 0,
  outputYaw = 0, outputPitch = 0, outputRoll = 0,
  -- Sweep detector and Mirror Glide / Sweep Crest Lift runtime
  mirrorDir = 0,
  mirrorPeak = 0,
  mirrorHold = 0,
  mirrorLevel = 0,
  mirrorSigned = 0,
  crestLift = 0,
  sweepCount = 0,
  ready = false
}

local function finite(v, fallback)
  if type(v) ~= 'number' or v ~= v or v == math.huge or v == -math.huge then
    return fallback or 0
  end
  return v
end

local function clamp(v, lo, hi)
  v, lo, hi = finite(v, lo), finite(lo, 0), finite(hi, lo)
  if hi < lo then lo, hi = hi, lo end
  return math.max(lo, math.min(v, hi))
end

local function saturate(v)
  return clamp(v, 0, 1)
end

local function smooth(current, target, speed, dt)
  local alpha = 1 - math.exp(-math.max(finite(speed, 1), 0.01) * math.max(dt, 0))
  return current + (target - current) * alpha
end

local function motionDelta(dt)
  local fps = clamp(finite(link.motionUpdateFps, 120), 30, 280)
  local step = 1 / fps
  if dt >= step then
    state.motionUpdateAccumulator = 0
    return dt
  end
  state.motionUpdateAccumulator = math.min(state.motionUpdateAccumulator + dt, 0.05)
  if state.motionUpdateAccumulator < step then return 0 end
  local elapsed = state.motionUpdateAccumulator
  state.motionUpdateAccumulator = 0
  return elapsed
end

local function speedBlend(speedKmh)
  local cap = math.max(finite(link.neckEffectSpeedCap, 20), 1)
  if link.neckEffectSpeedCapMph then cap = cap * 1.609344 end
  return saturate(math.abs(speedKmh) / cap)
end

local function speedAngleBlend(speedKmh)
  local startKmh = math.max(finite(link.neckSpeedAngleStartKmh, 20), 0)
  local fullKmh = math.max(finite(link.neckSpeedAngleFullKmh, 180), startKmh + 1)
  return saturate((math.abs(speedKmh) - startKmh) / (fullKmh - startKmh))
end

-- Mirror Glide gain for a sweep direction. Bias 0 gives equal gain both ways.
-- Positive bias favours the positive sweep, negative bias favours the negative one.
local function mirrorGain(dir)
  local bias = clamp(finite(link.neckMirrorGlideBias, 0), -1, 1)
  if dir >= 0 then return 1 + bias end
  return 1 - bias
end

-- Clears the sweep direction and latch. The smoothed outputs decay in clearOutputs.
local function resetMirror()
  state.mirrorDir = 0
  state.mirrorPeak = 0
  state.mirrorHold = 0
  state.mirrorLevel = 0
end

-- Sweep detector. A sweep starts when lateral G passes the threshold in a new
-- direction. Each new direction increments sweepCount. The level follows the
-- peak G of the current sweep and holds for neckMirrorGlideHold seconds.
local function updateMirrorSweep(sideG, dt, overall, enabled)
  local threshold = math.max(finite(link.neckMirrorGlideThreshold, 0.3), 0.01)
  local magnitude = math.abs(sideG)
  if state.mirrorHold <= 0 then state.mirrorDir, state.mirrorPeak = 0, 0 end

  if enabled and magnitude >= threshold then
    local dir = sideG > 0 and 1 or -1
    if dir ~= state.mirrorDir then
      state.mirrorDir = dir
      state.mirrorPeak = 0
      state.sweepCount = state.sweepCount + 1
    end
    state.mirrorPeak = math.max(state.mirrorPeak, magnitude)
    state.mirrorHold = math.max(finite(link.neckMirrorGlideHold, 0.6), 0.05)
  else
    state.mirrorHold = math.max(state.mirrorHold - dt, 0)
  end

  local target = 0
  if enabled and state.mirrorHold > 0 then
    target = saturate((state.mirrorPeak - threshold) / math.max(1 - threshold, 0.01))
  end
  state.mirrorLevel = smooth(state.mirrorLevel, target,
    math.max(finite(link.neckMirrorGlideSpeed, 6), 0.5) * overall, dt)
  return state.mirrorLevel
end

local function clearOutputs(dt)
  local s = math.max(finite(link.neckOverallSpeed, 1), 0.1) * 14
  state.x = smooth(state.x, 0, s, dt)
  state.y = smooth(state.y, 0, s, dt)
  state.z = smooth(state.z, 0, s, dt)
  state.yaw = smooth(state.yaw, 0, s, dt)
  state.pitch = smooth(state.pitch, 0, s, dt)
  state.roll = smooth(state.roll, 0, s, dt)
  state.driftYaw = smooth(state.driftYaw, 0, s, dt)
  state.driftYUp = smooth(state.driftYUp, 0, s, dt)
  state.driftPitch = smooth(state.driftPitch, 0, s, dt)
  state.roadPitch = smooth(state.roadPitch, 0, s, dt)
  state.bankRoll = smooth(state.bankRoll, 0, s, dt)
  state.hiddenYaw = smooth(state.hiddenYaw, 0, s, dt)
  state.hiddenPitch = smooth(state.hiddenPitch, 0, s, dt)
  state.hiddenRoll = smooth(state.hiddenRoll, 0, s, dt)
  state.driftRoll = 0
  state.handbrakeRoll = 0
  state.mirrorSigned = smooth(state.mirrorSigned, 0, s, dt)
  state.crestLift = smooth(state.crestLift, 0, s, dt)
  state.rollShakePhase = 0
  state.ovalPhase = 0
  state.speedPitch, state.speedYaw, state.speedRoll = 0, 0, 0
  state.motionUpdateAccumulator = 0
  state.effectStrength = 0
  state.outputX, state.outputY, state.outputZ = 0, 0, 0
  state.outputYaw, state.outputPitch, state.outputRoll = 0, 0, 0
end

local function publish(effectStrength, x, y, z, yaw, pitch, roll)
  link.backendPresent = true
  link.backendSequence = link.appSequence
  link.neckEffectStrength = finite(effectStrength, 0)
  link.neckOutputX = finite(x, 0)
  link.neckOutputY = finite(y, 0)
  link.neckOutputZ = finite(z, 0)
  link.neckOutputYaw = finite(yaw, 0)
  link.neckOutputPitch = finite(pitch, 0)
  link.neckOutputRoll = finite(roll, 0)
  link.neckMirrorGlideLevel = finite(state.mirrorLevel, 0)
  link.neckMirrorGlideDirection = finite(state.mirrorDir, 0)
  link.neckSweepCrestLift = finite(state.crestLift, 0)
  link.neckSweepCount = math.floor(finite(state.sweepCount, 0))
end

function script.update(dt, mode, turnMix)
  dt = clamp(dt or 0, 0, 0.05)
  turnMix = finite(turnMix, 1)
  link.backendPresent = true
  link.backendSequence = link.appSequence

  if not car then
    referenceYawState = driftYawReference.new()
    resetMirror()
    state.ready = false
    clearOutputs(dt)
    publish(0, 0, 0, 0, 0, 0, 0)
    return
  end

  if link.appSequence ~= state.lastAppSequence then
    state.lastAppSequence, state.appAge = link.appSequence, 0
  else
    state.appAge = state.appAge + dt
  end
  local enabled = state.appAge < 1 and link.suiteEnabled and link.neckEnabled and link.neckDynamicMovement
  if not enabled then
    referenceYawState = driftYawReference.new()
    resetMirror()
    clearOutputs(dt)
    publish(0, 0, 0, 0, 0, 0, 0)
    state.ready = false
    return
  end

  local motionDt = motionDelta(dt)
  if motionDt > 0 then
    dt = motionDt
    local overall = clamp(link.neckOverallSpeed, 0.1, 3)
    local gAtFull = math.max(math.abs(finite(link.neckGForceAtFull, 1.5)), 0.1)
    local speedKmh = math.abs(finite(car.speedMs, 0) * 3.6)
    local strength = speedBlend(speedKmh)
    local angleSpeedBlend = speedAngleBlend(speedKmh)
    local gearFilter = link.neckGearFilterEnabled and link.neckGearFilterActive

    local ax = finite(car.acceleration and car.acceleration.x, 0)
    local ay = finite(car.acceleration and car.acceleration.y, 0)
    local az = finite(car.acceleration and car.acceleration.z, 0)
    if gearFilter then az = state.lastAccelZ end

    local lateral = clamp(-ax / gAtFull, -1, 1)
    local vertical = clamp(ay / gAtFull, -1, 1)
    local longitudinal = clamp(-az / gAtFull, -1, 1)

    -- Sweep input. The same lateral signal drives both new features, so the
    -- response to a left-to-right and a right-to-left sweep comes from one detector.
    local sweepOn = link.neckMirrorGlideEnabled or link.neckSweepCrestLiftEnabled
    local sweepLevel = updateMirrorSweep(-ax, dt, overall, sweepOn)

    -- Mirror Glide: signed output. Direction sets the sign, gain sets the size.
    local mirrorSide = state.mirrorDir * (link.neckMirrorGlideInvert and -1 or 1)
    local mirrorTarget = 0
    if link.neckMirrorGlideEnabled then
      mirrorTarget = mirrorSide * sweepLevel * mirrorGain(state.mirrorDir) * strength
    end
    state.mirrorSigned = smooth(state.mirrorSigned, mirrorTarget,
      math.max(finite(link.neckMirrorGlideSpeed, 6), 0.5) * overall, dt)

    -- Sweep Crest Lift: unsigned output. Both directions lift the same amount.
    local liftTarget = 0
    if link.neckSweepCrestLiftEnabled then
      liftTarget = sweepLevel * strength * math.max(finite(link.neckSweepCrestLiftDistance, 0), 0)
    end
    state.crestLift = smooth(state.crestLift, liftTarget,
      math.max(finite(link.neckSweepCrestLiftSpeed, 8), 0.5) * overall, dt)

    local xTarget = lateral * finite(link.neckMoveXDistance, 0) * strength
    local yTarget = vertical * finite(link.neckMoveYDistance, 0) * strength
    local zTarget = longitudinal * finite(link.neckMoveZDistance, 0) * strength

    if ovalEnabled then
      local direction = ovalClockwise and -1 or 1
      state.ovalPhase = (state.ovalPhase + direction * dt * math.pi * 2
        * math.max(finite(link.neckOvalSpeed, ovalSpeed), 0)) % (math.pi * 2)
      xTarget = xTarget + math.cos(state.ovalPhase)
        * math.max(finite(link.neckOvalWidth, ovalWidth), 0) * strength
      yTarget = yTarget + math.sin(state.ovalPhase)
        * math.max(finite(link.neckOvalHeight, ovalHeight), 0) * strength
    end

    local sliding = finite(car.localVelocity and car.localVelocity.x, 0)
      / math.max(3, math.abs(finite(car.speedMs, 0)))
    local slipAngle = math.deg(math.atan(sliding))
    local fullSlip = clamp(finite(link.neckDriftYawFullSlipAngle, 22), 8, 60)
    local slipBlend = saturate(math.abs(slipAngle) / fullSlip)
    slipBlend = slipBlend * slipBlend * (3 - 2 * slipBlend)
    local slideNorm = (slipAngle < 0 and -1 or 1) * slipBlend
    local steerNorm = clamp(finite(car.steer, 0) / 360, -1, 1)
    local yawRate = finite(car.localAngularVelocity and car.localAngularVelocity.y, 0)

    if not link.neckSlideFollowing or car.justJumped then
      referenceYawState = driftYawReference.new()
    end
    local yawTarget = lateral * finite(link.neckYawAngle, 0) * strength
    local driftYawTarget = 0
    local driftYUpTarget = 0
    local driftPitchTarget = 0
    local driftRollTarget = 0
    if link.neckSlideFollowing then
      -- Explicit drift yaw works even with the optional slide-look amount at zero.
      -- The seat camera owns yaw when active; NeckFX provides it otherwise.
      local referenceYaw = driftYawReference.update(referenceYawState, dt, sliding, true,
        finite(link.neckSlidingLookMult, 0.8),
        finite(link.neckDriftYawSpeed, 9) * overall,
        finite(link.neckDriftYawAngle, 35) / 35)
      if not link.neckDriftYawCameraActive then driftYawTarget = referenceYaw * strength end
      driftRollTarget = slideNorm * finite(link.neckDriftRollAngle, 0) * strength
      local driftBackDirection = link.neckDriftYawBackReverse and 1 or -1
      zTarget = zTarget + driftBackDirection * math.abs(slideNorm)
        * math.max(finite(link.neckDriftYawBackDistance, 0), 0)
        * strength
      driftYUpTarget = math.abs(slideNorm)
        * math.max(finite(link.neckDriftYUpDistance, 0), 0) * strength
      local pitchDirection = link.neckDriftPitchReverse and -1 or 1
      driftPitchTarget = pitchDirection * math.abs(slideNorm)
        * finite(link.neckDriftPitchAngle, 0) * 1.5 * strength
    end
    yawTarget = yawTarget + steerNorm * finite(link.neckSteeringMult, 0.7)
      * finite(link.neckYawAngle, 0) * strength
    local speedYawTarget = math.sign(yawRate) * finite(link.neckSpeedYawAngle, 0)
      * angleSpeedBlend * math.min(math.abs(yawRate), 1)

    local pitchTarget = longitudinal * finite(link.neckPitchAngle, 0) * strength
    local roadPitchTarget = 0
    local bankRollTarget = 0
    if link.neckTrackFollowing and sim.trackLengthM and sim.trackLengthM > 1
        and car.splinePosition then
      local lookahead = math.max(finite(link.neckLookaheadDistance, 20), 1)
      local p0 = ac.trackProgressToWorldCoordinate(car.splinePosition)
      local p1 = ac.trackProgressToWorldCoordinate((car.splinePosition + lookahead / sim.trackLengthM) % 1)
      if p0 and p1 and p0 ~= vec3(-1, -1, -1) and p1 ~= vec3(-1, -1, -1) then
        local road = p1:clone():sub(p0):normalize()
        roadPitchTarget = math.deg(math.asin(clamp(road.y, -1, 1)))
          * finite(link.neckRoadPitchAngle, 0) / 10 * strength
        local follow = finite(link.neckTrackFollowingMult, 0.7) * strength
        yawTarget = yawTarget + math.deg(math.asin(clamp(math.dot(road, car.side), -1, 1))) * follow
        bankRollTarget = math.deg(math.asin(clamp(math.dot(car.groundNormal or car.up, car.side), -1, 1)))
          * follow * finite(link.neckBankRollAngle, 0) / 10
      end
    end

    local rollTarget = 0
    if link.neckTraditionalRollEnabled then
      rollTarget = lateral * finite(link.neckRollAngle, 0) * strength
        + bankRollTarget
        + lateral * finite(link.neckSpeedRollAngle, 0) * angleSpeedBlend
    end
    if link.neckRollShakeEnabled then
      state.rollShakePhase = (state.rollShakePhase + dt
        * math.max(finite(link.neckRollShakeSpeed, 0.65), 0) * math.pi * 2) % (math.pi * 2)
      local shakeAmount = math.abs(finite(link.neckRollAngle, 0)) * strength
      if link.neckCombineRollShake then
        shakeAmount = math.max(math.abs(rollTarget), shakeAmount * 0.5)
      end
      rollTarget = rollTarget + math.sin(state.rollShakePhase)
        * shakeAmount
    end

    local jerkScale = math.max(finite(link.neckHiddenJerkAtFull, 8), 0.1)
    local yawRateScale = math.max(finite(link.neckHiddenYawRateAtFull, 1), 0.05)
    local jerkX = 0
    if state.ready and dt > 0.0001 then
      jerkX = clamp((ax - state.lastAccelX) / dt / jerkScale, -1, 1)
    end
    local jerkZ = 0
    if state.ready and dt > 0.0001 then
      jerkZ = clamp((az - state.lastAccelZ) / dt / jerkScale, -1, 1)
    end
    local hiddenPitchTarget = -jerkZ * finite(link.neckHiddenPitchAngle, 0) * strength
    local hiddenYawTarget = clamp(yawRate / yawRateScale, -1, 1) * finite(link.neckHiddenYawAngle, 0)
    local hiddenRollTarget = -jerkX * finite(link.neckHiddenRollAngle, 0)

    state.pitch = smooth(state.pitch, pitchTarget, finite(link.neckPitchSpeed, 9) * overall, dt)
    state.roadPitch = smooth(state.roadPitch, roadPitchTarget, finite(link.neckRoadPitchSpeed, 7) * overall, dt)
    state.hiddenPitch = smooth(state.hiddenPitch, hiddenPitchTarget, finite(link.neckHiddenPitchSpeed, 14) * overall, dt)
    state.speedPitch = smooth(state.speedPitch, finite(link.neckSpeedPitchAngle, 0) * angleSpeedBlend,
      finite(link.neckSpeedPitchSpeed, 6) * overall, dt)
    state.speedYaw = smooth(state.speedYaw, speedYawTarget, finite(link.neckSpeedYawSpeed, 8) * overall, dt)
    state.speedRoll = smooth(state.speedRoll, link.neckTraditionalRollEnabled
      and lateral * finite(link.neckSpeedRollAngle, 0) * angleSpeedBlend or 0,
      finite(link.neckSpeedRollSpeed, 8) * overall, dt)
    state.x = smooth(state.x, xTarget, finite(link.neckMoveXSpeed, 9) * overall, dt)
    state.y = smooth(state.y, yTarget, finite(link.neckMoveYSpeed, 12) * overall, dt)
    state.z = smooth(state.z, zTarget, finite(link.neckMoveZSpeed, 9) * overall, dt)
    state.yaw = smooth(state.yaw, yawTarget, finite(link.neckYawSpeed, 8) * overall, dt)
    state.driftYaw = driftYawTarget
    state.driftYUp = smooth(state.driftYUp, driftYUpTarget,
      finite(link.neckDriftYUpSpeed, 9) * overall, dt)
    state.driftPitch = smooth(state.driftPitch, driftPitchTarget,
      finite(link.neckDriftPitchSpeed, 9) * overall, dt)
    state.bankRoll = smooth(state.bankRoll, bankRollTarget, finite(link.neckBankRollSpeed, 8) * overall, dt)
    state.driftRoll = smooth(state.driftRoll or 0, driftRollTarget, finite(link.neckDriftRollSpeed, 9) * overall, dt)
    state.roll = smooth(state.roll, rollTarget, finite(link.neckRollSpeed, 9) * overall, dt)
    state.hiddenYaw = smooth(state.hiddenYaw, hiddenYawTarget, finite(link.neckHiddenYawSpeed, 12) * overall, dt)
    state.hiddenRoll = smooth(state.hiddenRoll, hiddenRollTarget, finite(link.neckHiddenRollSpeed, 14) * overall, dt)

    -- Input telemetry only: roll opposite to steering while the handbrake is held.
    local handbrake = saturate(finite(car.handbrake, 0))
    local fullSteer = clamp(link.neckHandbrakeTiltFullSteer, 15, 540)
    local handbrakeTarget = 0
    if link.neckHandbrakeTiltEnabled and link.neckRollEnabled then
      local direction = link.neckHandbrakeTiltReverse and 1 or -1
      handbrakeTarget = direction * clamp(finite(car.steer, 0) / fullSteer, -1, 1)
        * handbrake * clamp(link.neckHandbrakeTiltAngle, 0, 90)
    end
    local handbrakeResponse = handbrake > 0 and link.neckHandbrakeTiltEnabled
      and link.neckHandbrakeTiltSpeed or link.neckHandbrakeTiltReturnSpeed
    state.handbrakeRoll = smooth(state.handbrakeRoll, handbrakeTarget,
      clamp(handbrakeResponse, 0.5, 60) * overall, dt)

    -- Mirror Glide adds to X, yaw and roll. Crest Lift adds to Y.
    local mirrorSigned = state.mirrorSigned
    local outX = state.x + mirrorSigned * finite(link.neckMirrorGlideDistance, 0)
    local outY = state.y + state.driftYUp + state.crestLift
    local outZ = state.z
    local outYaw = state.yaw + state.driftYaw + state.hiddenYaw + state.speedYaw
      + mirrorSigned * finite(link.neckMirrorGlideYawAngle, 0)
    local outPitch = state.pitch + state.driftPitch + state.roadPitch + state.hiddenPitch + state.speedPitch
    local outRoll = state.roll + state.bankRoll + (state.driftRoll or 0) + state.hiddenRoll + state.speedRoll
      + mirrorSigned * finite(link.neckMirrorGlideRollAngle, 0)
    if not link.neckRollEnabled then outRoll = 0 end

    -- Cross-axis mixing is applied after each primary axis has been smoothed.
    local mixX, mixY, mixZ = outX, outY, outZ
    outX = mixX + mixZ * finite(link.neckMixZToX, 0)
    outY = mixY + mixZ * finite(link.neckMixZToY, 0)
    outZ = mixZ + mixX * finite(link.neckMixXToZ, 0) + mixY * finite(link.neckMixYToZ, 0)
    local mixYaw, mixRoll, mixPitch = outYaw, outRoll, outPitch
    outYaw = mixYaw + mixRoll * finite(link.neckMixRollToYaw, 0)
    outRoll = mixRoll + mixYaw * finite(link.neckMixYawToRoll, 0)
      + mixPitch * finite(link.neckMixPitchToRoll, 0)
    outPitch = mixPitch + mixRoll * finite(link.neckMixRollToPitch, 0)
    if not link.neckRollEnabled then outRoll = 0 end

    if link.neckRollEnabled then outRoll = outRoll + state.handbrakeRoll end

    state.effectStrength = strength
    state.outputX, state.outputY, state.outputZ = outX, outY, outZ
    state.outputYaw, state.outputPitch, state.outputRoll = outYaw, outPitch, outRoll
    state.lastAccelX, state.lastAccelY, state.lastAccelZ = ax, ay, az
    state.lastYawRate = yawRate
    state.ready = true
  end

  -- Clear stored roll even on frames skipped by the motion update limiter.
  if not link.neckRollEnabled then
    state.roll, state.bankRoll, state.hiddenRoll = 0, 0, 0
    state.outputRoll, state.rollShakePhase = 0, 0
    state.driftRoll, state.speedRoll, state.handbrakeRoll = 0, 0, 0
  end
  neck.position:addScaled(car.side, state.outputX)
  neck.position:addScaled(car.up, state.outputY)
  neck.position:addScaled(car.look, state.outputZ)
  local yawRadians = math.radians(clamp(state.outputYaw * turnMix, -90, 90))
  local originalLook = neck.look:clone()
  neck.look:addScaled(originalLook, math.cos(yawRadians) - 1)
  neck.look:addScaled(car.side, math.sin(yawRadians))
  local pitchRadians = math.radians(clamp(state.outputPitch, -90, 90))
  local pitchedLook, originalUp = neck.look:clone(), neck.up:clone()
  neck.look:addScaled(pitchedLook, math.cos(pitchRadians) - 1)
  neck.look:addScaled(originalUp, math.sin(pitchRadians))
  neck.up:addScaled(originalUp, math.cos(pitchRadians) - 1)
  neck.up:addScaled(pitchedLook, -math.sin(pitchRadians))
  neck.up:addScaled(car.side, math.radians(clamp(state.outputRoll, -90, 90)))

  publish(state.effectStrength, state.outputX, state.outputY, state.outputZ,
    state.outputYaw, state.outputPitch, state.outputRoll)
end