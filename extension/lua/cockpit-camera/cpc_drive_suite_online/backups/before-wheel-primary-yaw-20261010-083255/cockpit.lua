local sourceDirectory = (debug.getinfo(1, 'S').source or ''):match('^@(.+[\\/])')
local referenceChunk = assert(loadfile((sourceDirectory or '') .. 'drift_yaw_reference.lua'))
local driftYawReference = referenceChunk()
local referenceYawState = driftYawReference.new()
local yawTwitch = assert(loadfile((sourceDirectory or '') .. 'yaw_twitch.lua'))()
local yawTwitchState = yawTwitch.new()
local lateralLift = assert(loadfile((sourceDirectory or '') .. 'lateral_lift.lua'))()
local lateralLiftState = lateralLift.new()

-- CPC Drive Suite Online 4.0.0 — NeckFX Cockpit Backend (Ultra Advanced Edition)
-- Select this script in CSP NeckFX. The shelf app sends live settings through
-- a typed global connection; this script applies them to NeckFX every frame.
--
-- New in 4.0.0 Ultra:
--   • Spring-damper second-order dynamics (inertia + natural overshoot)
--   • Dual-layer motion: Macro (weight transfer) + Micro/Impact (bumps)
--   • High-pass suspension bump / road texture detection
--   • Longitudinal weight-transfer (dive / squat) modelling
--   • Angular-velocity inertia contribution (body pitch/roll rate)
--   • Adaptive damping that softens at high speed / low grip
--   • Gear-shift punch transient
--   • Throttle / brake punch response
--   • Predictive velocity lead
--   • Multi-band micro-vibration (road + engine harmonics)
--   • Soft soft-limits with progressive resistance
--   • Expanded live telemetry channels for the app
--   • All previous 3.9.x features retained & refined

local sim = ac.getSim()

-- Oval XY movement: positive X is right and positive Y is up.
local ovalEnabled = true
local ovalWidth = 0.035
local ovalHeight = 0.015
local ovalSpeed = 0.65
local ovalClockwise = true

local link = ac.connect({
  ac.StructItem.key('cpc.drive.suite.online.neckfx.v7'),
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
  -- Mirror Glide
  neckMirrorGlideEnabled = ac.StructItem.boolean(),
  neckMirrorGlideDistance = ac.StructItem.float(),
  neckMirrorGlideYawAngle = ac.StructItem.float(),
  neckMirrorGlideRollAngle = ac.StructItem.float(),
  neckMirrorGlideThreshold = ac.StructItem.float(),
  neckMirrorGlideHold = ac.StructItem.float(),
  neckMirrorGlideSpeed = ac.StructItem.float(),
  neckMirrorGlideBias = ac.StructItem.float(),
  neckMirrorGlideInvert = ac.StructItem.boolean(),
  -- Sweep Crest Lift
  neckSweepCrestLiftEnabled = ac.StructItem.boolean(),
  neckSweepCrestLiftDistance = ac.StructItem.float(),
  neckSweepCrestLiftSpeed = ac.StructItem.float(),
  -- Telemetry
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
  neckSweepCount = ac.StructItem.uint32(),
  -- 3.9.x Ultra channels
  neckMicroVibrationEnabled = ac.StructItem.boolean(),
  neckMicroVibrationIntensity = ac.StructItem.float(),
  neckPredictiveGForceGain = ac.StructItem.float(),

  -- ========== 4.0.0 ULTRA ADVANCED CHANNELS (backward compatible) ==========
  -- Spring-Damper Dynamics
  neckSpringDamperEnabled = ac.StructItem.boolean(),
  neckSpringStiffness = ac.StructItem.float(),      -- 8..40 typical
  neckDamperRatio = ac.StructItem.float(),          -- 0.4..1.2 (1 = critical)
  neckInertiaScale = ac.StructItem.float(),         -- overall inertia multiplier
  -- Dual-layer / Impact
  neckImpactLayerEnabled = ac.StructItem.boolean(),
  neckImpactGain = ac.StructItem.float(),
  neckImpactDecay = ac.StructItem.float(),
  neckBumpHighPassHz = ac.StructItem.float(),
  -- Weight Transfer (dive / squat)
  neckWeightTransferEnabled = ac.StructItem.boolean(),
  neckDiveGain = ac.StructItem.float(),
  neckSquatGain = ac.StructItem.float(),
  neckWeightTransferSpeed = ac.StructItem.float(),
  -- Angular Velocity Inertia
  neckAngularInertiaEnabled = ac.StructItem.boolean(),
  neckAngularPitchGain = ac.StructItem.float(),
  neckAngularRollGain = ac.StructItem.float(),
  neckAngularYawGain = ac.StructItem.float(),
  -- Adaptive Damping
  neckAdaptiveDampingEnabled = ac.StructItem.boolean(),
  neckAdaptiveDampingStrength = ac.StructItem.float(),
  -- Gear Shift Punch
  neckGearShiftPunchEnabled = ac.StructItem.boolean(),
  neckGearShiftPunchIntensity = ac.StructItem.float(),
  neckGearShiftPunchDecay = ac.StructItem.float(),
  -- Throttle / Brake Punch
  neckPedalPunchEnabled = ac.StructItem.boolean(),
  neckThrottlePunchGain = ac.StructItem.float(),
  neckBrakePunchGain = ac.StructItem.float(),
  neckPedalPunchSpeed = ac.StructItem.float(),
  -- Predictive Velocity Lead
  neckPredictiveLeadEnabled = ac.StructItem.boolean(),
  neckPredictiveLeadTime = ac.StructItem.float(),   -- seconds of look-ahead
  neckPredictiveLeadGain = ac.StructItem.float(),
  -- Soft Limits
  neckSoftLimitEnabled = ac.StructItem.boolean(),
  neckSoftLimitPosition = ac.StructItem.float(),    -- metres
  neckSoftLimitAngle = ac.StructItem.float(),       -- degrees
  neckSoftLimitSoftness = ac.StructItem.float(),    -- 0..1
  -- Multi-band Micro Vibration
  neckRoadTextureEnabled = ac.StructItem.boolean(),
  neckRoadTextureIntensity = ac.StructItem.float(),
  neckEngineVibeEnabled = ac.StructItem.boolean(),
  neckEngineVibeIntensity = ac.StructItem.float(),
  -- Live telemetry (app readouts)
  neckImpactLevel = ac.StructItem.float(),
  neckWeightTransfer = ac.StructItem.float(),
  neckAdaptiveDamping = ac.StructItem.float(),
  neckGearPunch = ac.StructItem.float(),
  neckPedalPunch = ac.StructItem.float(),
  neckSpringEnergy = ac.StructItem.float(),
  neckYawTwitchEnabled = ac.StructItem.boolean(),
  neckYawTwitchAngle = ac.StructItem.float(),
  neckYawTwitchDuration = ac.StructItem.float(),
  neckYawTwitchThreshold = ac.StructItem.float(),
  neckLateralLiftEnabled = ac.StructItem.boolean(),
  neckLateralLiftDistance = ac.StructItem.float(),
  neckLateralLiftHeight = ac.StructItem.float(),
  neckLateralLiftRoll = ac.StructItem.float(),
  neckLateralLiftFullSteer = ac.StructItem.float(),
  neckLateralLiftDeadzone = ac.StructItem.float(),
  neckLateralLiftMinSpeed = ac.StructItem.float(),
  neckLateralLiftFullSpeed = ac.StructItem.float(),
  neckLateralLiftCycleDistance = ac.StructItem.float(),
  neckLateralLiftResponse = ac.StructItem.float()
}, true, ac.SharedNamespace.Global)

----------------------------------------------------------------------
-- Runtime state
----------------------------------------------------------------------
local state = {
  -- Core filtered pose
  x = 0, y = 0, z = 0,
  yaw = 0, pitch = 0, roll = 0,
  driftYaw = 0, driftYUp = 0, driftPitch = 0, driftRoll = 0,
  roadPitch = 0, bankRoll = 0,
  hiddenYaw = 0, hiddenPitch = 0, hiddenRoll = 0,
  -- History
  lastAccelX = 0, lastAccelY = 0, lastAccelZ = 0,
  lastYawRate = 0, lastPitchRate = 0, lastRollRate = 0,
  lastGas = 0, lastBrake = 0, lastGear = 0,
  -- Handbrake
  handbrakeRoll = 0, handbrakePitch = 0, handbrakeX = 0,
  -- Oscillators
  rollShakePhase = 0,
  ovalPhase = 0,
  microVibPhase = 0,
  roadTexPhase = 0,
  engineVibePhase = 0,
  -- Motion update
  motionUpdateAccumulator = 0,
  speedPitch = 0, speedYaw = 0, speedRoll = 0,
  lastAppSequence = nil, appAge = 0,
  effectStrength = 0,
  outputX = 0, outputY = 0, outputZ = 0,
  outputYaw = 0, outputPitch = 0, outputRoll = 0,
  -- Mirror / Sweep
  mirrorDir = 0, mirrorPeak = 0, mirrorHold = 0, mirrorLevel = 0, mirrorSigned = 0,
  crestLift = 0, sweepCount = 0,
  ready = false,
  -- Predictive
  predictiveFilterAccel = 0,
  -- 4.0 Ultra runtime
  -- Spring-damper state (position + velocity for each DOF)
  sd = {
    x = 0, y = 0, z = 0, yaw = 0, pitch = 0, roll = 0,
    vx = 0, vy = 0, vz = 0, vyaw = 0, vpitch = 0, vroll = 0
  },
  -- High-pass filters for impact layer
  hpAccelY = 0, hpAccelYPrev = 0,
  impactY = 0, impactX = 0, impactZ = 0,
  -- Weight transfer
  weightTransfer = 0,
  -- Gear / pedal punch
  gearPunch = 0, pedalPunch = 0,
  -- Adaptive damping factor (1 = normal)
  adaptiveDamp = 1,
  -- Angular inertia contribution
  angPitch = 0, angRoll = 0, angYaw = 0,
  -- Predictive lead
  leadX = 0, leadY = 0, leadZ = 0
}

----------------------------------------------------------------------
-- Math helpers
----------------------------------------------------------------------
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

local function softLimit(value, limit, softness)
  limit = math.max(finite(limit, 1), 1e-6)
  softness = clamp(finite(softness, 0.3), 0.01, 0.95)
  local absV = math.abs(value)
  if absV <= limit * (1 - softness) then
    return value
  end
  local over = absV - limit * (1 - softness)
  local softZone = limit * softness
  local compressed = softZone * (1 - math.exp(-over / softZone))
  return (value >= 0 and 1 or -1) * (limit * (1 - softness) + compressed)
end

-- Second-order spring-damper integrator (semi-implicit Euler)
local function springDamper(pos, vel, target, stiffness, damping, inertia, dt)
  local steps = math.max(1, math.ceil(dt * 240))
  local step = dt / steps
  for _ = 1, steps do
    local force = (target - pos) * stiffness - vel * damping
    vel = vel + force / math.max(inertia, 0.05) * step
    pos = pos + vel * step
  end
  return pos, vel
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

local function mirrorGain(dir)
  local bias = clamp(finite(link.neckMirrorGlideBias, 0), -1, 1)
  if dir >= 0 then return 1 + bias end
  return 1 - bias
end

local function resetMirror()
  state.mirrorDir = 0
  state.mirrorPeak = 0
  state.mirrorHold = 0
  state.mirrorLevel = 0
end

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
  yawTwitchState = yawTwitch.new()
  lateralLiftState = lateralLift.new()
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
  state.driftRoll = smooth(state.driftRoll or 0, 0, s, dt)
  state.roadPitch = smooth(state.roadPitch, 0, s, dt)
  state.bankRoll = smooth(state.bankRoll, 0, s, dt)
  state.hiddenYaw = smooth(state.hiddenYaw, 0, s, dt)
  state.hiddenPitch = smooth(state.hiddenPitch, 0, s, dt)
  state.hiddenRoll = smooth(state.hiddenRoll, 0, s, dt)
  state.handbrakeRoll, state.handbrakePitch, state.handbrakeX = 0, 0, 0
  state.mirrorSigned = smooth(state.mirrorSigned, 0, s, dt)
  state.crestLift = smooth(state.crestLift, 0, s, dt)
  state.rollShakePhase = 0
  state.ovalPhase = 0
  state.speedPitch, state.speedYaw, state.speedRoll = 0, 0, 0
  state.motionUpdateAccumulator = 0
  state.effectStrength = 0
  state.outputX, state.outputY, state.outputZ = 0, 0, 0
  state.outputYaw, state.outputPitch, state.outputRoll = 0, 0, 0
  state.microVibPhase = 0
  state.roadTexPhase = 0
  state.engineVibePhase = 0
  state.predictiveFilterAccel = 0
  -- Ultra
  state.sd.x, state.sd.y, state.sd.z = 0, 0, 0
  state.sd.yaw, state.sd.pitch, state.sd.roll = 0, 0, 0
  state.sd.vx, state.sd.vy, state.sd.vz = 0, 0, 0
  state.sd.vyaw, state.sd.vpitch, state.sd.vroll = 0, 0, 0
  state.hpAccelY, state.hpAccelYPrev = 0, 0
  state.impactY, state.impactX, state.impactZ = 0, 0, 0
  state.weightTransfer = 0
  state.gearPunch, state.pedalPunch = 0, 0
  state.adaptiveDamp = 1
  state.angPitch, state.angRoll, state.angYaw = 0, 0, 0
  state.leadX, state.leadY, state.leadZ = 0, 0, 0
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
  -- Ultra telemetry
  link.neckImpactLevel = finite(math.abs(state.impactY) + math.abs(state.impactX) * 0.5, 0)
  link.neckWeightTransfer = finite(state.weightTransfer, 0)
  link.neckAdaptiveDamping = finite(state.adaptiveDamp, 1)
  link.neckGearPunch = finite(state.gearPunch, 0)
  link.neckPedalPunch = finite(state.pedalPunch, 0)
  local energy = math.abs(state.sd.vx) + math.abs(state.sd.vy) + math.abs(state.sd.vz)
      + math.abs(state.sd.vyaw) * 0.02 + math.abs(state.sd.vpitch) * 0.02 + math.abs(state.sd.vroll) * 0.02
  link.neckSpringEnergy = finite(energy, 0)
end

----------------------------------------------------------------------
-- Main update
----------------------------------------------------------------------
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

    -- Predictive G-force enhancement (3.9)
    local predGain = finite(link.neckPredictiveGForceGain, 0)
    if predGain > 0 and state.ready then
      state.predictiveFilterAccel = smooth(state.predictiveFilterAccel, ax, 15, dt)
      ax = ax + (ax - state.predictiveFilterAccel) * predGain
    end

    ----------------------------------------------------------------
    -- 4.0 Adaptive Damping
    ----------------------------------------------------------------
    local adaptive = 1
    if link.neckAdaptiveDampingEnabled then
      local speedFactor = saturate(speedKmh / 180)
      local slip = math.abs(finite(car.localVelocity and car.localVelocity.x, 0)
        / math.max(3, math.abs(finite(car.speedMs, 0))))
      local gripLoss = saturate(slip * 2.5)
      local strengthAd = clamp(finite(link.neckAdaptiveDampingStrength, 0.45), 0, 1)
      adaptive = 1 - strengthAd * (0.55 * speedFactor + 0.45 * gripLoss)
      adaptive = clamp(adaptive, 0.35, 1.0)
    end
    state.adaptiveDamp = smooth(state.adaptiveDamp, adaptive, 4 * overall, dt)
    local dampMul = state.adaptiveDamp

    ----------------------------------------------------------------
    -- 4.0 High-pass impact / bump layer
    ----------------------------------------------------------------
    local impactGain = finite(link.neckImpactGain, 0.012)
    local impactDecay = math.max(finite(link.neckImpactDecay, 12), 1)
    local hpHz = clamp(finite(link.neckBumpHighPassHz, 8), 2, 30)
    local hpAlpha = math.exp(-2 * math.pi * hpHz * dt)
    local rawHp = ay - state.hpAccelYPrev
    state.hpAccelY = hpAlpha * state.hpAccelY + (1 - hpAlpha) * rawHp
    state.hpAccelYPrev = ay

    if link.neckImpactLayerEnabled then
      local impactTargetY = clamp(state.hpAccelY * impactGain, -0.08, 0.08)
      local impactTargetX = 0
      local impactTargetZ = 0
      if state.ready and dt > 1e-4 then
        local jerkX = (ax - state.lastAccelX) / dt
        local jerkZ = (az - state.lastAccelZ) / dt
        impactTargetX = clamp(jerkX * impactGain * 0.35, -0.04, 0.04)
        impactTargetZ = clamp(jerkZ * impactGain * 0.25, -0.03, 0.03)
      end
      state.impactY = smooth(state.impactY, impactTargetY, impactDecay * overall, dt)
      state.impactX = smooth(state.impactX, impactTargetX, impactDecay * overall, dt)
      state.impactZ = smooth(state.impactZ, impactTargetZ, impactDecay * overall, dt)
    else
      state.impactY = smooth(state.impactY, 0, impactDecay, dt)
      state.impactX = smooth(state.impactX, 0, impactDecay, dt)
      state.impactZ = smooth(state.impactZ, 0, impactDecay, dt)
    end

    ----------------------------------------------------------------
    -- 4.0 Weight transfer (dive / squat)
    ----------------------------------------------------------------
    local wtTarget = 0
    if link.neckWeightTransferEnabled then
      local longG = clamp(-az / gAtFull, -1.5, 1.5)
      local dive = math.max(0, -longG) * finite(link.neckDiveGain, 0.018)
      local squat = math.max(0, longG) * finite(link.neckSquatGain, 0.012)
      wtTarget = (squat - dive) * strength
    end
    state.weightTransfer = smooth(state.weightTransfer, wtTarget,
      math.max(finite(link.neckWeightTransferSpeed, 9), 1) * overall * dampMul, dt)

    ----------------------------------------------------------------
    -- 4.0 Angular velocity inertia
    ----------------------------------------------------------------
    local pitchRate = finite(car.localAngularVelocity and car.localAngularVelocity.x, 0)
    local yawRate = finite(car.localAngularVelocity and car.localAngularVelocity.y, 0)
    local rollRate = finite(car.localAngularVelocity and car.localAngularVelocity.z, 0)

    if link.neckAngularInertiaEnabled then
      local angSpd = 10 * overall * dampMul
      state.angPitch = smooth(state.angPitch,
        pitchRate * finite(link.neckAngularPitchGain, 4.5) * strength, angSpd, dt)
      state.angRoll = smooth(state.angRoll,
        rollRate * finite(link.neckAngularRollGain, 3.5) * strength, angSpd, dt)
      state.angYaw = smooth(state.angYaw,
        yawRate * finite(link.neckAngularYawGain, 2.0) * strength, angSpd, dt)
    else
      state.angPitch = smooth(state.angPitch, 0, 12, dt)
      state.angRoll = smooth(state.angRoll, 0, 12, dt)
      state.angYaw = smooth(state.angYaw, 0, 12, dt)
    end

    ----------------------------------------------------------------
    -- 4.0 Gear-shift punch
    ----------------------------------------------------------------
    local currentGear = finite(car.gear, 0)
    if link.neckGearShiftPunchEnabled and state.ready then
      if currentGear ~= state.lastGear and math.abs(currentGear - state.lastGear) < 3 then
        local intensity = finite(link.neckGearShiftPunchIntensity, 0.025)
        -- downshifts feel stronger
        if currentGear < state.lastGear then intensity = intensity * 1.35 end
        state.gearPunch = intensity * strength
      end
    end
    state.gearPunch = smooth(state.gearPunch, 0,
      math.max(finite(link.neckGearShiftPunchDecay, 9), 1) * overall, dt)
    state.lastGear = currentGear

    ----------------------------------------------------------------
    -- 4.0 Throttle / brake punch
    ----------------------------------------------------------------
    local gas = saturate(finite(car.gas, 0))
    local brake = saturate(finite(car.brake, 0))
    if link.neckPedalPunchEnabled and state.ready then
      local dGas = gas - state.lastGas
      local dBrake = brake - state.lastBrake
      local punchSpd = math.max(finite(link.neckPedalPunchSpeed, 14), 2) * overall
      local thGain = finite(link.neckThrottlePunchGain, 0.012)
      local brGain = finite(link.neckBrakePunchGain, 0.018)
      local pedalTarget = 0
      if dGas > 0.08 then pedalTarget = pedalTarget - dGas * thGain end   -- accel → slight forward
      if dBrake > 0.08 then pedalTarget = pedalTarget + dBrake * brGain end -- brake → dive
      state.pedalPunch = smooth(state.pedalPunch, pedalTarget * strength, punchSpd, dt)
    else
      state.pedalPunch = smooth(state.pedalPunch, 0, 12, dt)
    end
    state.lastGas, state.lastBrake = gas, brake

    ----------------------------------------------------------------
    -- Classic G-force targets
    ----------------------------------------------------------------
    local lateral = clamp(-ax / gAtFull, -1, 1)
    local vertical = clamp(ay / gAtFull, -1, 1)
    local longitudinal = clamp(-az / gAtFull, -1, 1)

    local sweepOn = link.neckMirrorGlideEnabled or link.neckSweepCrestLiftEnabled
    local sweepLevel = updateMirrorSweep(-ax, dt, overall, sweepOn)
    local mirrorSide = state.mirrorDir * (link.neckMirrorGlideInvert and -1 or 1)
    local mirrorTarget = 0
    if link.neckMirrorGlideEnabled then
      mirrorTarget = mirrorSide * sweepLevel * mirrorGain(state.mirrorDir) * strength
    end
    state.mirrorSigned = smooth(state.mirrorSigned, mirrorTarget,
      math.max(finite(link.neckMirrorGlideSpeed, 6), 0.5) * overall * dampMul, dt)

    local liftTarget = 0
    if link.neckSweepCrestLiftEnabled then
      liftTarget = sweepLevel * strength * math.max(finite(link.neckSweepCrestLiftDistance, 0), 0)
    end
    state.crestLift = smooth(state.crestLift, liftTarget,
      math.max(finite(link.neckSweepCrestLiftSpeed, 8), 0.5) * overall * dampMul, dt)

    local xTarget = lateral * finite(link.neckMoveXDistance, 0) * strength
    local yTarget = vertical * finite(link.neckMoveYDistance, 0) * strength
    local zTarget = longitudinal * finite(link.neckMoveZDistance, 0) * strength

    -- Oval micro-orbit
    if ovalEnabled then
      local direction = ovalClockwise and -1 or 1
      state.ovalPhase = (state.ovalPhase + direction * dt * math.pi * 2
        * math.max(finite(link.neckOvalSpeed, ovalSpeed), 0)) % (math.pi * 2)
      xTarget = xTarget + math.cos(state.ovalPhase)
        * math.max(finite(link.neckOvalWidth, ovalWidth), 0) * strength
      yTarget = yTarget + math.sin(state.ovalPhase)
        * math.max(finite(link.neckOvalHeight, ovalHeight), 0) * strength
    end

    -- Impact + weight transfer + pedal/gear punch injection into translation
    xTarget = xTarget + state.impactX
    yTarget = yTarget + state.impactY + state.weightTransfer
    zTarget = zTarget + state.impactZ + state.pedalPunch + state.gearPunch * 0.6

    ----------------------------------------------------------------
    -- Drift / slide following
    ----------------------------------------------------------------
    local sliding = finite(car.localVelocity and car.localVelocity.x, 0)
      / math.max(3, math.abs(finite(car.speedMs, 0)))
    local slipAngle = math.deg(math.atan(sliding))
    local fullSlip = clamp(finite(link.neckDriftYawFullSlipAngle, 22), 8, 60)
    local slipBlend = saturate(math.abs(slipAngle) / fullSlip)
    slipBlend = slipBlend * slipBlend * (3 - 2 * slipBlend)
    local slideNorm = (slipAngle < 0 and -1 or 1) * slipBlend
    local steerNorm = clamp(finite(car.steer, 0) / 360, -1, 1)

    if not link.neckSlideFollowing or car.justJumped then
      referenceYawState = driftYawReference.new()
    end

    local yawTarget = lateral * finite(link.neckYawAngle, 0) * strength
    local driftYawTarget = 0
    local driftYUpTarget = 0
    local driftPitchTarget = 0
    local driftRollTarget = 0

    if link.neckSlideFollowing then
      local referenceYaw = driftYawReference.update(referenceYawState, dt, sliding, true,
        finite(link.neckSlidingLookMult, 0.8),
        finite(link.neckDriftYawSpeed, 9) * overall,
        finite(link.neckDriftYawAngle, 35) / 35)
      if not link.neckDriftYawCameraActive then driftYawTarget = referenceYaw * strength end
      driftRollTarget = slideNorm * finite(link.neckDriftRollAngle, 0) * strength
      local driftBackDirection = link.neckDriftYawBackReverse and 1 or -1
      zTarget = zTarget + driftBackDirection * math.abs(slideNorm)
        * math.max(finite(link.neckDriftYawBackDistance, 0), 0) * strength
      driftYUpTarget = math.abs(slideNorm)
        * math.max(finite(link.neckDriftYUpDistance, 0), 0) * strength
      local pitchDirection = link.neckDriftPitchReverse and -1 or 1
      driftPitchTarget = pitchDirection * math.abs(slideNorm)
        * finite(link.neckDriftPitchAngle, 0) * 1.5 * strength
    end

    yawTarget = yawTarget + steerNorm * finite(link.neckSteeringMult, 0.7)
      * finite(link.neckYawAngle, 0) * strength
      + state.angYaw

    local speedYawTarget = math.sign(yawRate) * finite(link.neckSpeedYawAngle, 0)
      * angleSpeedBlend * math.min(math.abs(yawRate), 1)

    local pitchTarget = longitudinal * finite(link.neckPitchAngle, 0) * strength
      + state.angPitch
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
        + state.angRoll
    end

    if link.neckRollShakeEnabled then
      state.rollShakePhase = (state.rollShakePhase + dt
        * math.max(finite(link.neckRollShakeSpeed, 0.65), 0) * math.pi * 2) % (math.pi * 2)
      local shakeAmount = math.abs(finite(link.neckRollAngle, 0)) * strength
      if link.neckCombineRollShake then
        shakeAmount = math.max(math.abs(rollTarget), shakeAmount * 0.5)
      end
      rollTarget = rollTarget + math.sin(state.rollShakePhase) * shakeAmount
    end

    ----------------------------------------------------------------
    -- Hidden jerk / yaw-rate layers
    ----------------------------------------------------------------
    local jerkScale = math.max(finite(link.neckHiddenJerkAtFull, 8), 0.1)
    local yawRateScale = math.max(finite(link.neckHiddenYawRateAtFull, 1), 0.05)
    local jerkX, jerkZ = 0, 0
    if state.ready and dt > 0.0001 then
      jerkX = clamp((ax - state.lastAccelX) / dt / jerkScale, -1, 1)
      jerkZ = clamp((az - state.lastAccelZ) / dt / jerkScale, -1, 1)
    end
    local hiddenPitchTarget = -jerkZ * finite(link.neckHiddenPitchAngle, 0) * strength
    local hiddenYawTarget = clamp(yawRate / yawRateScale, -1, 1) * finite(link.neckHiddenYawAngle, 0)
    local hiddenRollTarget = -jerkX * finite(link.neckHiddenRollAngle, 0)

    ----------------------------------------------------------------
    -- Smooth classic layers (still used as targets / fallback)
    ----------------------------------------------------------------
    local spdMul = overall * dampMul
    state.pitch = smooth(state.pitch, pitchTarget, finite(link.neckPitchSpeed, 9) * spdMul, dt)
    state.roadPitch = smooth(state.roadPitch, roadPitchTarget, finite(link.neckRoadPitchSpeed, 7) * spdMul, dt)
    state.hiddenPitch = smooth(state.hiddenPitch, hiddenPitchTarget, finite(link.neckHiddenPitchSpeed, 14) * spdMul, dt)
    state.speedPitch = smooth(state.speedPitch, finite(link.neckSpeedPitchAngle, 0) * angleSpeedBlend,
      finite(link.neckSpeedPitchSpeed, 6) * spdMul, dt)
    state.speedYaw = smooth(state.speedYaw, speedYawTarget, finite(link.neckSpeedYawSpeed, 8) * spdMul, dt)
    state.speedRoll = smooth(state.speedRoll, link.neckTraditionalRollEnabled
      and lateral * finite(link.neckSpeedRollAngle, 0) * angleSpeedBlend or 0,
      finite(link.neckSpeedRollSpeed, 8) * spdMul, dt)

    state.x = smooth(state.x, xTarget, finite(link.neckMoveXSpeed, 9) * spdMul, dt)
    state.y = smooth(state.y, yTarget, finite(link.neckMoveYSpeed, 12) * spdMul, dt)
    state.z = smooth(state.z, zTarget, finite(link.neckMoveZSpeed, 9) * spdMul, dt)
    state.yaw = smooth(state.yaw, yawTarget, finite(link.neckYawSpeed, 8) * spdMul, dt)
    state.driftYaw = driftYawTarget
    state.driftYUp = smooth(state.driftYUp, driftYUpTarget, finite(link.neckDriftYUpSpeed, 9) * spdMul, dt)
    state.driftPitch = smooth(state.driftPitch, driftPitchTarget, finite(link.neckDriftPitchSpeed, 9) * spdMul, dt)
    state.bankRoll = smooth(state.bankRoll, bankRollTarget, finite(link.neckBankRollSpeed, 8) * spdMul, dt)
    state.driftRoll = smooth(state.driftRoll or 0, driftRollTarget, finite(link.neckDriftRollSpeed, 9) * spdMul, dt)
    state.roll = smooth(state.roll, rollTarget, finite(link.neckRollSpeed, 9) * spdMul, dt)
    state.hiddenYaw = smooth(state.hiddenYaw, hiddenYawTarget, finite(link.neckHiddenYawSpeed, 12) * spdMul, dt)
    state.hiddenRoll = smooth(state.hiddenRoll, hiddenRollTarget, finite(link.neckHiddenRollSpeed, 14) * spdMul, dt)

    ----------------------------------------------------------------
    -- Handbrake tilt
    ----------------------------------------------------------------
    local handbrake = saturate(finite(car.handbrake, 0))
    local fullSteer = clamp(link.neckHandbrakeTiltFullSteer, 15, 540)
    local handbrakeBlend = 0
    if link.neckHandbrakeTiltEnabled then
      local direction = link.neckHandbrakeTiltReverse and 1 or -1
      handbrakeBlend = direction * clamp(finite(car.steer, 0) / fullSteer, -1, 1) * handbrake
    end
    local handbrakeResponse = handbrake > 0 and link.neckHandbrakeTiltEnabled
      and link.neckHandbrakeTiltSpeed or link.neckHandbrakeTiltReturnSpeed
    local handbrakeSpeed = clamp(handbrakeResponse, 0.5, 60) * overall * dampMul
    local rollTargetHB = link.neckRollEnabled
      and handbrakeBlend * clamp(link.neckHandbrakeTiltAngle, 0, 90) or 0
    state.handbrakeRoll = smooth(state.handbrakeRoll, rollTargetHB, handbrakeSpeed, dt)
    state.handbrakePitch = smooth(state.handbrakePitch,
      -math.abs(handbrakeBlend) * clamp(link.neckHandbrakeLookDownAngle, 0, 90), handbrakeSpeed, dt)
    state.handbrakeX = smooth(state.handbrakeX,
      handbrakeBlend * clamp(link.neckHandbrakeLateralDistance, 0, 0.40), handbrakeSpeed, dt)

    ----------------------------------------------------------------
    -- Compose pre-spring targets
    ----------------------------------------------------------------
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

    -- Axis mixing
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
    outPitch = outPitch + state.handbrakePitch
    outX = outX + state.handbrakeX
    local yawTransitionSignal = outYaw
    local liftPose = lateralLift.update(lateralLiftState, car, link, dt)

    ----------------------------------------------------------------
    -- 4.0 Spring-Damper second-order layer
    ----------------------------------------------------------------
    if link.neckSpringDamperEnabled then
      local stiff = clamp(finite(link.neckSpringStiffness, 18), 4, 60)
      local ratio = clamp(finite(link.neckDamperRatio, 0.75), 0.2, 2.0)
      local inertia = clamp(finite(link.neckInertiaScale, 1.0), 0.2, 3.0)
      local damp = 2 * math.sqrt(stiff) * ratio   -- critical damping * ratio

      -- Position DOFs (metres)
      state.sd.x, state.sd.vx = springDamper(state.sd.x, state.sd.vx, outX, stiff, damp, inertia, dt)
      state.sd.y, state.sd.vy = springDamper(state.sd.y, state.sd.vy, outY, stiff * 1.15, damp * 1.1, inertia, dt)
      state.sd.z, state.sd.vz = springDamper(state.sd.z, state.sd.vz, outZ, stiff, damp, inertia, dt)
      -- Angular DOFs (degrees) – slightly softer
      local angStiff = stiff * 0.85
      local angDamp = damp * 0.9
      state.sd.yaw, state.sd.vyaw = springDamper(state.sd.yaw, state.sd.vyaw, outYaw, angStiff, angDamp, inertia, dt)
      state.sd.pitch, state.sd.vpitch = springDamper(state.sd.pitch, state.sd.vpitch, outPitch, angStiff, angDamp, inertia, dt)
      state.sd.roll, state.sd.vroll = springDamper(state.sd.roll, state.sd.vroll, outRoll, angStiff, angDamp, inertia, dt)

      outX, outY, outZ = state.sd.x, state.sd.y, state.sd.z
      outYaw, outPitch, outRoll = state.sd.yaw, state.sd.pitch, state.sd.roll
    else
      -- Keep spring state tracking so enabling later is seamless
      state.sd.x, state.sd.y, state.sd.z = outX, outY, outZ
      state.sd.yaw, state.sd.pitch, state.sd.roll = outYaw, outPitch, outRoll
      state.sd.vx, state.sd.vy, state.sd.vz = 0, 0, 0
      state.sd.vyaw, state.sd.vpitch, state.sd.vroll = 0, 0, 0
    end

    ----------------------------------------------------------------
    -- 4.0 Soft progressive limits
    ----------------------------------------------------------------
    if link.neckSoftLimitEnabled then
      local posLim = math.max(finite(link.neckSoftLimitPosition, 0.12), 0.02)
      local angLim = math.max(finite(link.neckSoftLimitAngle, 28), 5)
      local soft = clamp(finite(link.neckSoftLimitSoftness, 0.35), 0.05, 0.9)
      outX = softLimit(outX, posLim, soft)
      outY = softLimit(outY, posLim * 0.85, soft)
      outZ = softLimit(outZ, posLim, soft)
      outYaw = softLimit(outYaw, angLim, soft)
      outPitch = softLimit(outPitch, angLim * 0.9, soft)
      outRoll = softLimit(outRoll, angLim, soft)
    end

    ----------------------------------------------------------------
    -- Micro-vibration layers
    ----------------------------------------------------------------
    if link.neckMicroVibrationEnabled and speedKmh > 5 then
      state.microVibPhase = (state.microVibPhase + dt * 45) % (math.pi * 2)
      local vibIntensity = finite(link.neckMicroVibrationIntensity, 0.001) * strength
      outY = outY + math.sin(state.microVibPhase * 1.7) * vibIntensity
      outX = outX + math.cos(state.microVibPhase) * vibIntensity * 0.5
    end

    -- Road texture (higher frequency, vertical dominant)
    if link.neckRoadTextureEnabled and speedKmh > 8 then
      local roadFreq = 18 + speedKmh * 0.12
      state.roadTexPhase = (state.roadTexPhase + dt * roadFreq) % (math.pi * 2)
      local tex = finite(link.neckRoadTextureIntensity, 0.0008) * strength
      outY = outY + math.sin(state.roadTexPhase) * tex
      outX = outX + math.sin(state.roadTexPhase * 1.37 + 0.6) * tex * 0.35
    end

    -- Engine harmonic vibe (tied to RPM if available)
    if link.neckEngineVibeEnabled and speedKmh > 3 then
      local rpm = finite(car.rpm, 3000)
      local engFreq = clamp(rpm / 60, 20, 120)   -- Hz approx
      state.engineVibePhase = (state.engineVibePhase + dt * engFreq * 2 * math.pi) % (math.pi * 2)
      local engInt = finite(link.neckEngineVibeIntensity, 0.0004) * strength
        * saturate(rpm / 7000)
      outY = outY + math.sin(state.engineVibePhase) * engInt
      outZ = outZ + math.cos(state.engineVibePhase * 2) * engInt * 0.4
    end

    ----------------------------------------------------------------
    -- 4.0 Predictive velocity lead (small anticipation)
    ----------------------------------------------------------------
    if link.neckPredictiveLeadEnabled then
      local leadT = clamp(finite(link.neckPredictiveLeadTime, 0.04), 0, 0.12)
      local leadG = finite(link.neckPredictiveLeadGain, 0.6)
      -- approximate velocity of the filtered targets
      local vx = (outX - state.outputX) / math.max(dt, 1e-4)
      local vy = (outY - state.outputY) / math.max(dt, 1e-4)
      local vz = (outZ - state.outputZ) / math.max(dt, 1e-4)
      state.leadX = smooth(state.leadX, vx * leadT * leadG, 20, dt)
      state.leadY = smooth(state.leadY, vy * leadT * leadG, 20, dt)
      state.leadZ = smooth(state.leadZ, vz * leadT * leadG, 20, dt)
      outX = outX + state.leadX
      outY = outY + state.leadY
      outZ = outZ + state.leadZ
    else
      state.leadX = smooth(state.leadX, 0, 15, dt)
      state.leadY = smooth(state.leadY, 0, 15, dt)
      state.leadZ = smooth(state.leadZ, 0, 15, dt)
    end

    -- Steering-driven outward/up, center/down, opposite/up travel.
    outX, outY = outX + liftPose.x, outY + liftPose.y
    if link.neckRollEnabled then outRoll = outRoll + liftPose.roll end

    -- Twitch follows yaw direction changes and remains inside final limits.
    outYaw = yawTwitch.update(yawTwitchState, yawTransitionSignal, outYaw, link, dt)

    -- Bound the complete pose after predictive lead and vibration.
    if link.neckSoftLimitEnabled then
      local p = math.max(finite(link.neckSoftLimitPosition, 0.12), 0.02)
      local a = math.max(finite(link.neckSoftLimitAngle, 28), 5)
      outX, outY, outZ = clamp(outX, -p, p), clamp(outY, -p, p), clamp(outZ, -p, p)
      outYaw, outPitch, outRoll = clamp(outYaw, -a, a), clamp(outPitch, -a, a), clamp(outRoll, -a, a)
    end

    -- Final roll gate
    if not link.neckRollEnabled then outRoll = 0 end

    state.effectStrength = strength
    state.outputX, state.outputY, state.outputZ = outX, outY, outZ
    state.outputYaw, state.outputPitch, state.outputRoll = outYaw, outPitch, outRoll
    state.lastAccelX, state.lastAccelY, state.lastAccelZ = ax, ay, az
    state.lastYawRate = yawRate
    state.lastPitchRate = pitchRate
    state.lastRollRate = rollRate
    state.ready = true
  end

  if not link.neckRollEnabled then
    state.roll, state.bankRoll, state.hiddenRoll = 0, 0, 0
    state.outputRoll, state.rollShakePhase = 0, 0
    state.driftRoll, state.speedRoll, state.handbrakeRoll = 0, 0, 0
    state.sd.roll, state.sd.vroll = 0, 0
  end

  -- Apply to neck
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
