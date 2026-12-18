return [====[
-- CPC Drive Suite Online 3.9.2 — NeckFX shared-link and bootstrap state
-- Generated from the former monolithic core. Shared runtime values live in __CPC.

return function(__CPC)
  -- CPC Drive Suite Online 3.9.2 — Throttle-Release Z Kick Core
  -- One CSP shelf app for adaptive clutch control, a table-driven advanced
  -- linear (translation) camera engine, throttle camera effects, live NeckFX
  -- tuning and a custom-drawn telemetry HUD.
  --
  -- 3.5.0 adds per-channel curves, split attack/release, speed gates, output
  -- clamps and FOV routing to every movement channel, plus eleven new linear
  -- effects: cornering G sway, steering-rate kick, yaw sway, downforce squat,
  -- high-speed drawback, boost surge, engine shake, road rumble, slip judder,
  -- brake-lock pulse and gear-shift jolt.

  __CPC.PLAYER = 0
  __CPC.sim = ac.getSim()

  __CPC.Settings = require('cpc_drive_suite_online_settings')
  __CPC.DEFAULTS = __CPC.Settings.defaults
  __CPC.settings = __CPC.Settings.settings

  -- Storage is persistent but separate Lua runtimes do not get a live view of
  -- each other's storage proxies. Use a typed CSP connection for live NeckFX
  -- settings, heartbeat acknowledgement and rendered output telemetry.
  __CPC.neckLink = ac.connect({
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
  neckSpringEnergy = ac.StructItem.float()


  }, true, ac.SharedNamespace.Global)

]====]
