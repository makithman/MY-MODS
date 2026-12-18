return [====[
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

]====]
