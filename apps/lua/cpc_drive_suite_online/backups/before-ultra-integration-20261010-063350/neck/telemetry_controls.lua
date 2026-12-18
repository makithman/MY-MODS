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
