return [====[

  function __CPC.applyNoticeableEffectsPreset()
    local settings = __CPC.settings
    local function apply(values)
      for key, value in pairs(values) do settings[key] = value end
    end

    -- A restrained whole-suite baseline: every change can be felt without
    -- turning the cockpit into an exaggerated chase-camera preset.
    apply{
      suiteEnabled = true, throttleEnabled = true, throttleDynamicsEnabled = true,
      throttleLinearMasterEnabled = true,
      throttleOverallSpeed = 1.0, throttleSmoothingMode = 2,
      throttleMasterTranslationScale = 1.0, throttleMasterAngleScale = 1.0,
      throttleLinearMasterScale = 1.0, throttleOutputLimitX = 0.08,
      throttleOutputLimitY = 0.06, throttleOutputLimitZ = 0.12,
      throttleEffectSpeedFloor = 0, throttleEffectSpeedCap = 35,
      throttleEffectSpeedCapMph = false, throttleSpeedGateCurve = 0.85,
      throttleTransitionSpeed = 8, throttleFovTransitionSpeed = 8,
      throttleFovWidenSpeed = 8, throttleFovReturnSpeed = 7,
      throttleForwardDistance = 0.055, throttleBackDistance = 0.035,
      throttleForwardSpeed = 8, throttleForwardReleaseSpeed = 6,
      throttleForwardCurve = 1.0, throttleForwardLimit = 0.07,
      throttleForwardFovLink = false, throttleVerticalDistance = 0.006,
      throttleVerticalSpeed = 8, throttleLateralDistance = 0.008,
      throttleLateralSpeed = 8, throttleSteeringAtFull = 420,
      throttlePitchAngle = 1.5, throttlePitchSpeed = 8,
      throttleYawAngle = 2.0, throttleYawSpeed = 8,
      throttleSyncedYEnabled = true, throttleSyncedYDownDistance = 0.007,
      throttleSyncedYUpDistance = 0.005,
      throttleSpeedForwardEnabled = true, throttleSpeedForwardDistance = 0.025,
      throttleSpeedFovWiden = 2.0, throttleSpeedForwardStartKmh = 35,
      throttleSpeedForwardFullKmh = 190, throttleSpeedForwardCurve = 1.1,
      throttleSpeedLayerSpeed = 3.5,
      throttleGearAnticipationEnabled = true, throttleGearAnticipationRpm = 0.90,
      throttleGearAnticipationThrottle = 0.40,
      throttleGearAnticipationDistance = -0.004, throttleGearAnticipationFov = 0.35,
      throttleGearAnticipationSpeed = 7,
      throttleCornerEntryEnabled = true, throttleCornerEntryDistance = 0.006,
      throttleCornerEntryFov = -0.35, throttleCornerEntrySpeed = 7,
      throttleCornerExitEnabled = true, throttleCornerExitDistance = -0.006,
      throttleCornerExitFov = 0.35, throttleCornerExitSpeed = 7,
      throttleFovForwardMix = 0.45, throttleFovForwardLimit = 0.75,
      throttleFovVerticalMix = 0.20, throttleFovVerticalLimit = 0.35,
      throttleFovLateralMix = 0.20, throttleFovLateralLimit = 0.35,
      throttleFovPitchMix = 0.20, throttleFovPitchLimit = 0.35,
      throttleFovYawMix = 0.15, throttleFovYawLimit = 0.30,
      throttleFovSpeedMix = 0.45, throttleFovSpeedLimit = 0.75,
      throttleFovSpeedStartKmh = 35, throttleFovSpeedFullKmh = 190,
      throttleFovSpeedCurve = 1.1, throttleFovMixStrength = 0.75,
      throttleFovMixSpeed = 7, throttleFovMixReturnSpeed = 5,
      throttleFovMixDeadzone = 0.05, throttleFovMixLimit = 4
    }

    local fovMin, fovMax = __CPC.fovHardBounds()
    settings.throttleRestingFov = __CPC.Math.clamp(settings.throttleRestingFov, fovMin, fovMax)
    settings.throttleMaximumFov = math.min(settings.throttleRestingFov + 4, fovMax)

    -- Translation and routed FOV values are individually small; their mix is
    -- deliberately capped so simultaneous braking, road and corner events stack safely.
    local linear = {
      AccelG = {-0.009, 0.90, 0.35, 6, 5}, BrakeDive = {0.012, 1.00, -0.45, 7, 5},
      CornerG = {-0.008, 1.40, 0.18, 7, 5}, Heave = {0.004, 0.90, 0.10, 8, 6},
      Downforce = {-0.004, 250, 0.10, 3, 3}, RoadRumble = {0.0015, 0.60, 0.03, 18, 8},
      DriftTranslation = {0.006, 12, 0.20, 7, 5}, SteerKick = {0.0025, 1.50, 0.04, 16, 6},
      YawSway = {0.004, 0.90, 0.06, 8, 6}, SpeedDraw = {-0.006, 250, 0.25, 3, 3},
      Boost = {-0.004, 1.20, 0.12, 9, 5}, RPMShake = {0.0008, 1.00, 0.02, 10, 7},
      Impact = {0.010, 2.40, -0.30, 30, 11}, ShiftJolt = {0, 1, 0, 20, 8},
      SlipJudder = {0.0015, 1.30, 0.03, 12, 6}, BrakePulse = {0.0018, 1.00, -0.05, 20, 9}
    }
    for index = 1, #__CPC.LINEAR_CHANNELS do
      local channel = __CPC.LINEAR_CHANNELS[index]
      local keys, values = channel.keys, linear[channel.base]
      settings[keys.enabled] = channel.base ~= 'ShiftJolt'
      settings[keys.reverse] = false
      if values then
        settings[keys.distance], settings[keys.atFull] = values[1], values[2]
        settings[keys.fovMix] = values[3]
        settings[keys.fovLimit] = math.max(math.abs(values[3]) * 1.5, 0.1)
        settings[keys.speed], settings[keys.releaseSpeed] = values[4], values[5]
        settings[keys.curve], settings[keys.limit] = 1.0, math.abs(values[1]) * 1.6
        settings[keys.gateStart], settings[keys.gateFull], settings[keys.gateCurve] = 0, 25, 1.0
      end
    end
    apply{
      throttleRPMShakeFrequency = 3.5, throttleRoadRumbleFrequency = 17,
      throttleSlipJudderFrequency = 22, throttleBrakePulseFrequency = 13,
      throttleShiftJoltEnabled = false, throttleFovShiftJoltMix = 0,

      neckEnabled = true, neckDynamicMovement = true,
      neckOverallSpeed = 0.9, neckGForceAtFull = 1.7, neckEffectSpeedCap = 35,
      neckEffectSpeedCapMph = false, neckMoveScale = 1.0, neckAngleScale = 1.0,
      neckHiddenScale = 1.0, neckMixScale = 1.0, neckFollowScale = 1.0,
      neckMoveXDistance = 0.012, neckMoveYDistance = 0.006, neckMoveZDistance = 0.015,
      neckMoveXSpeed = 8, neckMoveYSpeed = 10, neckMoveZSpeed = 8,
      neckOvalWidth = 0.006, neckOvalHeight = 0.003, neckOvalSpeed = 0.5,
      neckOvalSuspensionMix = 1.0, neckYawAngle = 3.0, neckPitchAngle = 2.0,
      neckRollAngle = 2.5, neckYawSpeed = 8, neckPitchSpeed = 8, neckRollSpeed = 8,
      neckTraditionalRollEnabled = true, neckRollShakeEnabled = true,
      neckCombineRollShake = true, neckRollShakeSpeed = 0.55,
      neckDriftYawAngle = 6, neckDriftYawSpeed = 7, neckDriftRollAngle = 2.5,
      neckDriftRollSpeed = 8, neckDriftYawBackDistance = 0.005,
      neckDriftFovWiden = 6, neckDriftForwardDistance = 0.04,
      neckRoadPitchAngle = 2, neckRoadPitchSpeed = 7, neckBankRollAngle = 2.5,
      neckBankRollSpeed = 7, neckSuspensionRollAngle = 3,
      neckSuspensionRollSpeed = 10, neckSuspensionRollAtFull = 0.05,
      neckSpeedAngleStartKmh = 45, neckSpeedAngleFullKmh = 190,
      neckSpeedPitchAngle = 1, neckSpeedYawAngle = 1.2, neckSpeedRollAngle = 1.2,
      neckSpeedPitchSpeed = 6, neckSpeedYawSpeed = 7, neckSpeedRollSpeed = 7,
      neckHiddenJerkAtFull = 8, neckHiddenYawRateAtFull = 1.1,
      neckHiddenYawAngle = 0.8, neckHiddenPitchAngle = 0.7, neckHiddenRollAngle = 0.8,
      neckHiddenYawSpeed = 11, neckHiddenPitchSpeed = 12, neckHiddenRollSpeed = 12,
      neckMixYawToRoll = 0.04, neckMixRollToYaw = 0.03,
      neckMixPitchToRoll = 0.02, neckMixRollToPitch = 0.03,
      neckMixXToZ = 0.04, neckMixZToX = 0.03,
      neckMixYToZ = 0.04, neckMixZToY = 0.05,
      neckSlideFollowing = true, neckSlidingLookMult = 0.25,
      neckTrackFollowing = true, neckTrackFollowingMult = 0.20,
      neckSteeringMult = 0.15, neckLookaheadDistance = 24
    }

    for key in pairs(__CPC.DEFAULTS) do
      if string.sub(key, -7) == 'Reverse' then settings[key] = false end
    end
    __CPC.presetStatus = 'Noticeable effects enabled'
    __CPC.resetThrottleMotion()
  end

end
]====]
