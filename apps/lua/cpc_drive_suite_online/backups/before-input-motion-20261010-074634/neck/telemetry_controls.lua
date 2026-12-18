return [====[
    neckLink.neckOverallSpeed = settings.neckOverallSpeed
    neckLink.neckGForceAtFull = settings.neckGForceAtFull
    neckLink.neckEffectSpeedCap = settings.neckEffectSpeedCap
    neckLink.neckEffectSpeedCapMph = settings.neckEffectSpeedCapMph
    neckLink.neckGearFilterEnabled = settings.throttleGearIsolationEnabled
      and settings.throttleGearIsolationGForce
    neckLink.neckGearFilterActive = __CPC.gearIsolationActive
    neckLink.neckMoveXDistance = directionalValue('neckMoveXDistance', 'neckMoveXReverse', moveScale)
    neckLink.neckMoveXSpeed = settings.neckMoveXSpeed
    neckLink.neckMoveYDistance = directionalValue('neckMoveYDistance', 'neckMoveYReverse', moveScale)
    neckLink.neckMoveYSpeed = settings.neckMoveYSpeed
    neckLink.neckMoveZDistance = directionalValue('neckMoveZDistance', 'neckMoveZReverse', moveScale)
    neckLink.neckMoveZSpeed = settings.neckMoveZSpeed
    neckLink.neckOvalWidth = Math.finiteNumber(settings.neckOvalWidth, 0.035) * moveScale
    neckLink.neckOvalHeight = Math.finiteNumber(settings.neckOvalHeight, 0.015) * moveScale
    neckLink.neckOvalSpeed = math.max(Math.finiteNumber(settings.neckOvalSpeed, 0.65), 0)
    neckLink.neckYawAngle = directionalValue('neckYawAngle', 'neckYawReverse', angleScale)
    neckLink.neckYawSpeed = settings.neckYawSpeed
    neckLink.neckPitchAngle = directionalValue('neckPitchAngle', 'neckPitchReverse', angleScale)
    neckLink.neckPitchSpeed = settings.neckPitchSpeed
    neckLink.neckRollAngle = directionalValue('neckRollAngle', 'neckRollReverse', angleScale)
    neckLink.neckRollSpeed = settings.neckRollSpeed
    neckLink.neckTraditionalRollEnabled = settings.neckTraditionalRollEnabled
    neckLink.neckRollEnabled = settings.neckRollEnabled and settings.neckDynamicMovement
    neckLink.neckRollShakeEnabled = settings.neckRollShakeEnabled
    neckLink.neckCombineRollShake = settings.neckCombineRollShake
    neckLink.neckRollShakeSpeed = settings.neckRollShakeSpeed
    neckLink.neckDriftYawAngle = directionalValue('neckDriftYawAngle', 'neckDriftYawReverse', angleScale)
    neckLink.neckDriftYawSpeed = settings.neckDriftYawSpeed
    neckLink.neckDriftYawFullSlipAngle = Math.clamp(
      Math.finiteNumber(settings.neckDriftYawFullSlipAngle, 22), 8, 60)
    neckLink.neckDriftYawCameraActive = __CPC.fovWasApplied == true
    neckLink.neckDriftRollAngle = directionalValue('neckDriftRollAngle', 'neckDriftRollReverse', angleScale)
    neckLink.neckDriftRollSpeed = settings.neckDriftRollSpeed
    local driftTravel = Math.clamp(Math.finiteNumber(settings.neckDriftYawBackDistance, 0), -2.00, 2.00)
    neckLink.neckDriftYawBackDistance = math.abs(driftTravel) * moveScale
    neckLink.neckDriftYawBackReverse = driftTravel > 0
    neckLink.neckDriftYUpDistance = Math.clamp(settings.neckDriftYUpDistance, 0, 0.25) * moveScale
    neckLink.neckDriftYUpSpeed = Math.clamp(settings.neckDriftYUpSpeed, 0.5, 60)
    neckLink.neckDriftPitchAngle = Math.finiteNumber(settings.neckDriftPitchAngle, 0) * angleScale
    neckLink.neckDriftPitchReverse = settings.neckDriftPitchReverse
    neckLink.neckDriftPitchSpeed = Math.clamp(settings.neckDriftPitchSpeed, 0.5, 60)
    neckLink.neckRoadPitchAngle = directionalValue('neckRoadPitchAngle', 'neckRoadPitchReverse', angleScale)
    neckLink.neckRoadPitchSpeed = settings.neckRoadPitchSpeed
    neckLink.neckBankRollAngle = directionalValue('neckBankRollAngle', 'neckBankRollReverse', angleScale)
    neckLink.neckBankRollSpeed = settings.neckBankRollSpeed
    neckLink.neckSpeedAngleStartKmh = settings.neckSpeedAngleStartKmh
    neckLink.neckSpeedAngleFullKmh = settings.neckSpeedAngleFullKmh
    neckLink.neckSpeedPitchAngle = directionalValue('neckSpeedPitchAngle', 'neckSpeedPitchReverse', angleScale)
    neckLink.neckSpeedPitchSpeed = settings.neckSpeedPitchSpeed
    neckLink.neckSpeedYawAngle = directionalValue('neckSpeedYawAngle', 'neckSpeedYawReverse', angleScale)
    neckLink.neckSpeedYawSpeed = settings.neckSpeedYawSpeed
    neckLink.neckSpeedRollAngle = directionalValue('neckSpeedRollAngle', 'neckSpeedRollReverse', angleScale)
    neckLink.neckSpeedRollSpeed = settings.neckSpeedRollSpeed
    neckLink.neckHiddenJerkAtFull = settings.neckHiddenJerkAtFull
    neckLink.neckHiddenYawRateAtFull = settings.neckHiddenYawRateAtFull
    neckLink.neckHiddenYawAngle = directionalValue('neckHiddenYawAngle', 'neckHiddenYawReverse', hiddenScale)
    neckLink.neckHiddenYawSpeed = settings.neckHiddenYawSpeed
    neckLink.neckHiddenPitchAngle = directionalValue('neckHiddenPitchAngle', 'neckHiddenPitchReverse', hiddenScale)
    neckLink.neckHiddenPitchSpeed = settings.neckHiddenPitchSpeed
    neckLink.neckHiddenRollAngle = directionalValue('neckHiddenRollAngle', 'neckHiddenRollReverse', hiddenScale)
    neckLink.neckHiddenRollSpeed = settings.neckHiddenRollSpeed
    neckLink.neckMixYawToRoll = settings.neckMixYawToRoll * mixScale
    neckLink.neckMixRollToYaw = settings.neckMixRollToYaw * mixScale
    neckLink.neckMixPitchToRoll = settings.neckMixPitchToRoll * mixScale
    neckLink.neckMixRollToPitch = settings.neckMixRollToPitch * mixScale
    neckLink.neckMixXToZ = settings.neckMixXToZ * mixScale
    neckLink.neckMixZToX = settings.neckMixZToX * mixScale
    neckLink.neckMixYToZ = settings.neckMixYToZ * mixScale
    neckLink.neckMixZToY = settings.neckMixZToY * mixScale
    neckLink.neckSlideFollowing = settings.neckSlideFollowing
    neckLink.neckSlidingLookMult = settings.neckSlidingLookMult * followScale
    neckLink.neckTrackFollowing = settings.neckTrackFollowing
    neckLink.neckTrackFollowingMult = settings.neckTrackFollowingMult * followScale
    neckLink.neckSteeringMult = settings.neckSteeringMult * followScale
    neckLink.neckLookaheadDistance = settings.neckLookaheadDistance

    neckLink.neckMirrorGlideEnabled = settings.neckMirrorGlideEnabled
    neckLink.neckMirrorGlideDistance = settings.neckMirrorGlideDistance
    neckLink.neckMirrorGlideYawAngle = settings.neckMirrorGlideYawAngle
    neckLink.neckMirrorGlideRollAngle = settings.neckMirrorGlideRollAngle
    neckLink.neckMirrorGlideThreshold = settings.neckMirrorGlideThreshold
    neckLink.neckMirrorGlideHold = settings.neckMirrorGlideHold
    neckLink.neckMirrorGlideSpeed = settings.neckMirrorGlideSpeed
    neckLink.neckMirrorGlideBias = settings.neckMirrorGlideBias
    neckLink.neckMirrorGlideInvert = settings.neckMirrorGlideInvert
    neckLink.neckSweepCrestLiftEnabled = settings.neckSweepCrestLiftEnabled
    neckLink.neckSweepCrestLiftDistance = settings.neckSweepCrestLiftDistance
    neckLink.neckSweepCrestLiftSpeed = settings.neckSweepCrestLiftSpeed
    __CPC.neckTelemetry.mirrorLevel = Math.finiteNumber(neckLink.neckMirrorGlideLevel, 0)
    __CPC.neckTelemetry.mirrorDirection = Math.finiteNumber(neckLink.neckMirrorGlideDirection, 0)
    __CPC.neckTelemetry.crestLift = Math.finiteNumber(neckLink.neckSweepCrestLift, 0)
    __CPC.neckTelemetry.sweepCount = Math.finiteNumber(neckLink.neckSweepCount, 0)

    neckLink.neckHandbrakeTiltEnabled = settings.neckHandbrakeTiltEnabled
    neckLink.neckHandbrakeTiltAngle = Math.clamp(settings.neckHandbrakeTiltAngle, 0, 45) * angleScale
    neckLink.neckHandbrakeLookDownAngle = Math.clamp(settings.neckHandbrakeLookDownAngle, 0, 45) * angleScale
    neckLink.neckHandbrakeLateralDistance = Math.clamp(settings.neckHandbrakeLateralDistance, 0, 0.20) * moveScale
    neckLink.neckHandbrakeTiltSpeed = Math.clamp(settings.neckHandbrakeTiltSpeed, 0.5, 60)
    neckLink.neckHandbrakeTiltReturnSpeed = Math.clamp(settings.neckHandbrakeTiltReturnSpeed, 0.5, 60)
    neckLink.neckHandbrakeTiltFullSteer = Math.clamp(settings.neckHandbrakeTiltFullSteer, 15, 540)
    neckLink.neckHandbrakeTiltReverse = settings.neckHandbrakeTiltReverse

    neckLink.neckMicroVibrationEnabled = settings.neckMicroVibrationEnabled
    neckLink.neckMicroVibrationIntensity = Math.clamp(Math.finiteNumber(settings.neckMicroVibrationIntensity, 0.001), 0, 0.01)
    neckLink.neckPredictiveGForceGain = Math.clamp(Math.finiteNumber(settings.neckPredictiveGForceGain, 0), 0, 2)
    neckLink.neckSpringDamperEnabled = settings.neckSpringDamperEnabled
    neckLink.neckSpringStiffness = Math.clamp(Math.finiteNumber(settings.neckSpringStiffness, 18), 4, 60)
    neckLink.neckDamperRatio = Math.clamp(Math.finiteNumber(settings.neckDamperRatio, 0.75), 0.2, 2.0)
    neckLink.neckInertiaScale = Math.clamp(Math.finiteNumber(settings.neckInertiaScale, 1.0), 0.2, 3.0)
    neckLink.neckImpactLayerEnabled = settings.neckImpactLayerEnabled
    neckLink.neckImpactGain = Math.clamp(Math.finiteNumber(settings.neckImpactGain, 0.012), 0, 0.05)
    neckLink.neckImpactDecay = Math.clamp(Math.finiteNumber(settings.neckImpactDecay, 12), 1, 40)
    neckLink.neckBumpHighPassHz = Math.clamp(Math.finiteNumber(settings.neckBumpHighPassHz, 8), 2, 30)
    neckLink.neckWeightTransferEnabled = settings.neckWeightTransferEnabled
    neckLink.neckDiveGain = Math.clamp(Math.finiteNumber(settings.neckDiveGain, 0.018), 0, 0.08)
    neckLink.neckSquatGain = Math.clamp(Math.finiteNumber(settings.neckSquatGain, 0.012), 0, 0.06)
    neckLink.neckWeightTransferSpeed = Math.clamp(Math.finiteNumber(settings.neckWeightTransferSpeed, 9), 1, 30)
    neckLink.neckAngularInertiaEnabled = settings.neckAngularInertiaEnabled
    neckLink.neckAngularPitchGain = Math.clamp(Math.finiteNumber(settings.neckAngularPitchGain, 4.5), 0, 15)
    neckLink.neckAngularRollGain = Math.clamp(Math.finiteNumber(settings.neckAngularRollGain, 3.5), 0, 15)
    neckLink.neckAngularYawGain = Math.clamp(Math.finiteNumber(settings.neckAngularYawGain, 2.0), 0, 10)
    neckLink.neckAdaptiveDampingEnabled = settings.neckAdaptiveDampingEnabled
    neckLink.neckAdaptiveDampingStrength = Math.clamp(Math.finiteNumber(settings.neckAdaptiveDampingStrength, 0.45), 0, 1)
    neckLink.neckGearShiftPunchEnabled = settings.neckGearShiftPunchEnabled
    neckLink.neckGearShiftPunchIntensity = Math.clamp(Math.finiteNumber(settings.neckGearShiftPunchIntensity, 0.025), 0, 0.08)
    neckLink.neckGearShiftPunchDecay = Math.clamp(Math.finiteNumber(settings.neckGearShiftPunchDecay, 9), 1, 30)
    neckLink.neckPedalPunchEnabled = settings.neckPedalPunchEnabled
    neckLink.neckThrottlePunchGain = Math.clamp(Math.finiteNumber(settings.neckThrottlePunchGain, 0.012), 0, 0.05)
    neckLink.neckBrakePunchGain = Math.clamp(Math.finiteNumber(settings.neckBrakePunchGain, 0.018), 0, 0.06)
    neckLink.neckPedalPunchSpeed = Math.clamp(Math.finiteNumber(settings.neckPedalPunchSpeed, 14), 2, 40)
    neckLink.neckPredictiveLeadEnabled = settings.neckPredictiveLeadEnabled
    neckLink.neckPredictiveLeadTime = Math.clamp(Math.finiteNumber(settings.neckPredictiveLeadTime, 0.04), 0, 0.12)
    neckLink.neckPredictiveLeadGain = Math.clamp(Math.finiteNumber(settings.neckPredictiveLeadGain, 0.6), 0, 1.5)
    neckLink.neckSoftLimitEnabled = settings.neckSoftLimitEnabled
    neckLink.neckSoftLimitPosition = Math.clamp(Math.finiteNumber(settings.neckSoftLimitPosition, 0.12), 0.02, 0.30)
    neckLink.neckSoftLimitAngle = Math.clamp(Math.finiteNumber(settings.neckSoftLimitAngle, 28), 5, 60)
    neckLink.neckSoftLimitSoftness = Math.clamp(Math.finiteNumber(settings.neckSoftLimitSoftness, 0.35), 0.05, 0.9)
    neckLink.neckRoadTextureEnabled = settings.neckRoadTextureEnabled
    neckLink.neckRoadTextureIntensity = Math.clamp(Math.finiteNumber(settings.neckRoadTextureIntensity, 0.0008), 0, 0.008)
    neckLink.neckEngineVibeEnabled = settings.neckEngineVibeEnabled
    neckLink.neckEngineVibeIntensity = Math.clamp(Math.finiteNumber(settings.neckEngineVibeIntensity, 0.0004), 0, 0.005)
    __CPC.neckTelemetry.impactLevel = Math.finiteNumber(neckLink.neckImpactLevel, 0)
    __CPC.neckTelemetry.weightTransfer = Math.finiteNumber(neckLink.neckWeightTransfer, 0)
    __CPC.neckTelemetry.adaptiveDamping = Math.finiteNumber(neckLink.neckAdaptiveDamping, 0)
    __CPC.neckTelemetry.gearPunch = Math.finiteNumber(neckLink.neckGearPunch, 0)
    __CPC.neckTelemetry.pedalPunch = Math.finiteNumber(neckLink.neckPedalPunch, 0)
    __CPC.neckTelemetry.springEnergy = Math.finiteNumber(neckLink.neckSpringEnergy, 0)

    local ack = neckLink.backendSequence
    local previousSequence = __CPC.neckSequence == 0 and 4294967294 or __CPC.neckSequence - 1
    if ack ~= __CPC.neckLastAck and (ack == __CPC.neckSequence or ack == previousSequence) then
      __CPC.neckLastAck = ack
      __CPC.neckLastAckTime = os.preciseClock()
    end
    __CPC.neckTelemetry.effectStrength = Math.finiteNumber(neckLink.neckEffectStrength, 0)
    __CPC.neckTelemetry.outputX = Math.finiteNumber(neckLink.neckOutputX, 0)
    __CPC.neckTelemetry.outputY = Math.finiteNumber(neckLink.neckOutputY, 0)
    __CPC.neckTelemetry.outputZ = Math.finiteNumber(neckLink.neckOutputZ, 0)
    __CPC.neckTelemetry.outputYaw = Math.finiteNumber(neckLink.neckOutputYaw, 0)
    __CPC.neckTelemetry.outputPitch = Math.finiteNumber(neckLink.neckOutputPitch, 0)
    __CPC.neckTelemetry.outputRoll = Math.finiteNumber(neckLink.neckOutputRoll, 0)
  end

  function __CPC.disableNeckLink()
    __CPC.nextNeckSequence()
    __CPC.neckLink.appSequence = __CPC.neckSequence
    __CPC.neckLink.suiteEnabled = false
    __CPC.neckLink.neckEnabled = false
    __CPC.neckLink.neckDynamicMovement = false
    __CPC.neckLink.neckRollEnabled = false
  end

  __CPC.controlsOverride = nil






end
]====]
