return [====[
      __CPC.shapeBlend(throttleSteering, 'throttleLateralCurve') * __CPC.directedMovement(
        __CPC.Math.clamp(__CPC.settings.throttleLateralDistance, -0.40, 0.40),
        'throttleLateralReverse'),
      'throttleLateralSpeed', 'throttleLateralReleaseSpeed',
      'throttleLateralLimit', overall, dt)

    local settings = __CPC.settings
    local Math = __CPC.Math
    local fovStrength = math.max(settings.throttleFovMixStrength or 0, 0)

    -- Shared helper for the repeated "normalize, then limit into an FOV mix" pattern.
    local function fovContribution(value, distance, mix, limit)
      return __CPC.limitedFovSource(__CPC.normalizedMagnitude(value, distance), mix, limit, fovStrength)
    end

    local reversePitchUp = settings.throttleReverseFovForwardEffects
      and (settings.throttleReverseFovForwardPitchUp or 0) or 0
    __CPC.renderedPitch = __CPC.advanceBase(__CPC.renderedPitch,
      __CPC.shapeBlend(__CPC.throttleInput, 'throttlePitchCurve') * (
        __CPC.directedMovement(Math.clamp(settings.throttlePitchAngle, -90, 90), 'throttlePitchReverse')
        + Math.clamp(reversePitchUp, 0, 30)),
      'throttlePitchSpeed', 'throttlePitchReleaseSpeed',
      'throttlePitchLimit', overall, dt)
    __CPC.renderedYaw = __CPC.advanceBase(__CPC.renderedYaw,
      __CPC.shapeBlend(throttleSteering, 'throttleYawCurve') * __CPC.directedMovement(
        Math.clamp(settings.throttleYawAngle, -90, 90), 'throttleYawReverse'),
      'throttleYawSpeed', 'throttleYawReleaseSpeed',
      'throttleYawLimit', overall, dt)

    -- Corner and gear anticipation
    local brakeInput = Math.saturate(pedalControls and (pedalControls.brake or 0) or (car.brake or 0))
    local steeringStrength = math.abs(__CPC.steeringInput)

    local gearAnticipationTarget = 0
    if settings.throttleGearAnticipationEnabled and (car.gear or 0) > 0 then
      local _, limiter = __CPC.rpmBounds(car)
      local rpmRatio = Math.saturate((car.rpm or 0) / math.max(limiter, 1000))
      local rpmStart = Math.clamp(settings.throttleGearAnticipationRpm or 0.88, 0.50, 0.99)
      local throttleStart = Math.clamp(settings.throttleGearAnticipationThrottle or 0.35, 0, 0.95)
      gearAnticipationTarget = Math.saturate((rpmRatio - rpmStart) / math.max(1 - rpmStart, 0.01))
        * Math.saturate((rawThrottleInput - throttleStart) / math.max(1 - throttleStart, 0.01))
    end
    local cornerEntryTarget = settings.throttleCornerEntryEnabled and brakeInput * steeringStrength or 0
    local cornerExitTarget = settings.throttleCornerExitEnabled and rawThrottleInput * steeringStrength or 0

    __CPC.renderedGearAnticipation = Math.expSmooth(__CPC.renderedGearAnticipation,
      gearAnticipationTarget, math.max(settings.throttleGearAnticipationSpeed or 7, 0.1) * overall, dt)
    __CPC.renderedCornerEntry = Math.expSmooth(__CPC.renderedCornerEntry,
      cornerEntryTarget, math.max(settings.throttleCornerEntrySpeed or 7, 0.1) * overall, dt)
    __CPC.renderedCornerExit = Math.expSmooth(__CPC.renderedCornerExit,
      cornerExitTarget, math.max(settings.throttleCornerExitSpeed or 7, 0.1) * overall, dt)

    -- Linear frame and drift look
    local filterDynamicG = __CPC.gearIsolationActive and settings.throttleGearIsolationGForce
    __CPC.updateLinearFrame(dt, car, filterDynamicG)
    local linearFrame = __CPC.linearFrame
    __CPC.filteredLongitudinalG = linearFrame.longG
    __CPC.dynamicVerticalG = linearFrame.vertG
    __CPC.dynamicSlipAngle = linearFrame.slipAngle
    if __CPC.updateDriftLookCamera then
      __CPC.updateDriftLookCamera(dt, linearFrame.slipAngle or 0, overall)
    end

    -- Linear channels
    local dynamicsEnabled = settings.throttleDynamicsEnabled
    local masterLinear = settings.throttleLinearMasterEnabled
    local linearAxis = __CPC.linearAxis
    local linearRuntime = __CPC.linearRuntime
    local motionStats = __CPC.motionStats
    local linearState = __CPC.linearState

    linearAxis.x, linearAxis.y, linearAxis.z = 0, 0, 0
    linearRuntime.fovMix = 0
    motionStats.activeChannels, motionStats.skippedChannels = 0, 0

    for index = 1, #__CPC.LINEAR_CHANNELS do
      local channel = __CPC.LINEAR_CHANNELS[index]
      -- ShiftJolt is permanently disabled so gear changes cannot touch Z or FOV here.
      local isShiftJolt = channel.base == 'ShiftJolt'
      local channelOn = dynamicsEnabled and not isShiftJolt
        and (not channel.extended or masterLinear)
      local state = linearState[channel.base]
      local settling = state and (math.abs(state.value) > 0.000001
        or math.abs(state.target) > 0.000001 or math.abs(state.amp) > 0.000001)

      local value
      if not channelOn and not settling then
        value = 0
        motionStats.skippedChannels = motionStats.skippedChannels + 1
      else
        value = __CPC.updateLinearChannel(channel, linearFrame, dt, overall, channelOn)
        if channelOn then motionStats.activeChannels = motionStats.activeChannels + 1 end
      end

      linearAxis[channel.axis] = linearAxis[channel.axis] + value

      local mix = settings[channel.keys.fovMix]
      if mix ~= nil and not isShiftJolt then
        linearRuntime.fovMix = linearRuntime.fovMix
          + fovContribution(value, settings[channel.keys.distance], mix, settings[channel.keys.fovLimit])
      end
    end

    -- Optional total-motion budget across all three axes
    local motionBudget = math.max(settings.throttleLinearMotionBudget or 0, 0)
    local motionTotal = math.abs(linearAxis.x) + math.abs(linearAxis.y) + math.abs(linearAxis.z)
    if motionBudget > 0 and motionTotal > motionBudget then
      local budgetScale = motionBudget / motionTotal
      linearAxis.x = linearAxis.x * budgetScale
      linearAxis.y = linearAxis.y * budgetScale
      linearAxis.z = linearAxis.z * budgetScale
    end

    __CPC.renderedAccelGZ = __CPC.linearValue('AccelG')
    __CPC.renderedBrakeDiveZ = __CPC.linearValue('BrakeDive')
    __CPC.renderedHeaveY = __CPC.linearValue('Heave')
    __CPC.renderedDriftX = __CPC.linearValue('DriftTranslation')
    __CPC.renderedImpactZ = __CPC.linearValue('Impact')

    -- Speed-FOV state for HUD/debug. Z and FOV share the speed curve but keep
    -- separate full-scale amounts (metres for Z, degrees for FOV).
    local speedFovAmount = math.abs(settings.throttleSpeedFovWiden or 0)
    if settings.throttleSpeedForwardEnabled and speedFovAmount > 0.0001 then
      __CPC.fovSpeedBlend = Math.clamp(__CPC.renderedSpeedForwardFov / speedFovAmount, 0, 1)
    else
      __CPC.fovSpeedBlend = 0
    end

    -- Position, angle, dynamic and motion FOV contributions. Base forward Z already
    -- handles Resting <-> Full FOV, so forward motion is not mixed in again here.
    local verticalIntensity = __CPC.normalizedMagnitude(__CPC.renderedVertical, settings.throttleVerticalDistance)
    local lateralIntensity = __CPC.normalizedMagnitude(__CPC.renderedLateral, settings.throttleLateralDistance)
    local motionIntensity = Math.saturate(math.sqrt(
      verticalIntensity * verticalIntensity + lateralIntensity * lateralIntensity) / math.sqrt(2))

    __CPC.fovMixPositionTarget =
      __CPC.limitedFovSource(verticalIntensity, settings.throttleFovVerticalMix,
        settings.throttleFovVerticalLimit, fovStrength)
      + __CPC.limitedFovSource(lateralIntensity, settings.throttleFovLateralMix,
        settings.throttleFovLateralLimit, fovStrength)
    __CPC.fovMixAngleTarget =
      fovContribution(__CPC.renderedPitch, settings.throttlePitchAngle,
        settings.throttleFovPitchMix, settings.throttleFovPitchLimit)
      + fovContribution(__CPC.renderedYaw, settings.throttleYawAngle,
        settings.throttleFovYawMix, settings.throttleFovYawLimit)
    __CPC.fovMixDynamicTarget = linearRuntime.fovMix
    __CPC.fovMixMotionTarget = __CPC.limitedFovSource(motionIntensity,
      settings.throttleFovMotionMagnitudeMix, settings.throttleFovMotionMagnitudeLimit, fovStrength)
    -- Speed-forward Z/FOV is solved geometrically below; keep this at zero to avoid double counting.
    __CPC.fovMixSpeedTarget = 0

    local mixTarget = __CPC.fovMixPositionTarget + __CPC.fovMixAngleTarget
      + __CPC.fovMixDynamicTarget + __CPC.fovMixMotionTarget
    local mixLimit = math.max(settings.throttleFovMixLimit or 0, 0)
    mixTarget = Math.clamp(mixTarget, -mixLimit, mixLimit)

    local mixDeadzone = math.max(settings.throttleFovMixDeadzone or 0, 0)
    if mixDeadzone > 0 then
      if math.abs(mixTarget) <= mixDeadzone then
        mixTarget = 0
      else
        mixTarget = mixTarget - (mixTarget > 0 and mixDeadzone or -mixDeadzone)
      end
    end

    __CPC.renderedFovMix = Math.expSmooth(__CPC.renderedFovMix, mixTarget,
      __CPC.channelSpeed('throttleFovMixSpeed', 'throttleFovMixReturnSpeed',
        math.abs(mixTarget) >= math.abs(__CPC.renderedFovMix), overall), dt)

    -- Output assembly
    local translationScale = math.max(settings.throttleMasterTranslationScale or 0, 0)
    local angleScale = math.max(settings.throttleMasterAngleScale or 0, 0)
    local limitX = __CPC.axisLimitValue('throttleOutputLimitX')
    local limitY = __CPC.axisLimitValue('throttleOutputLimitY')
    local limitZ = __CPC.axisLimitValue('throttleOutputLimitZ')
    local effectScale = __CPC.throttleEffectScale

    local drivingForwardOffset = (__CPC.renderedGearAnticipation * (settings.throttleGearAnticipationDistance or 0)
      + __CPC.renderedCornerEntry * (settings.throttleCornerEntryDistance or 0)
      + __CPC.renderedCornerExit * (settings.throttleCornerExitDistance or 0)) * effectScale
    local gearChangeForwardOffset = __CPC.renderedGearChangeSurge
      * Math.clamp(settings.throttleGearChangeSurgeDistance or 0, 0, 0.30)

    local baseForwardOutput = __CPC.renderedForward * translationScale
      + Math.clamp((linearAxis.z * effectScale + drivingForwardOffset) * translationScale, -limitZ, limitZ)
    -- Speed push stacks on top of the synced forward output; the wide hard limit only guards pathological values.
    __CPC.outputForward = Math.clamp(baseForwardOutput
      + (__CPC.renderedSpeedForward + gearChangeForwardOffset
        + (__CPC.renderedThrottleTouchBump or 0)) * translationScale, -2.00, 2.00)

    -- Legacy Y channels keep their normal clamp; synced Y force stacks outside it.
    local baseVerticalOutput = Math.clamp((__CPC.renderedVertical + linearAxis.y)
      * effectScale * translationScale, -limitY, limitY)
    __CPC.outputVertical = Math.clamp(baseVerticalOutput + syncedVerticalY * translationScale, -1.50, 1.50)

    __CPC.outputLateral = Math.clamp((__CPC.renderedLateral + linearAxis.x)
      * effectScale * translationScale, -limitX, limitX)
    __CPC.outputPitch = __CPC.renderedPitch * effectScale * angleScale
    __CPC.outputYaw = __CPC.renderedYaw * effectScale * angleScale

    -- FOV: resting/max endpoints, live start FOV, and travel-based interpolation
    local restFov = Math.clamp(settings.throttleRestingFov, fovMin, fovMax)
    local maxFov = Math.clamp(settings.throttleMaximumFov, fovMin, fovMax)

    -- If either endpoint was edited since the cockpit pose was captured, switch to live endpoints.
    if not __CPC.cameraFovEndpointsLive then
      local capturedRest = __CPC.cameraStartRestingFov or restFov
      local capturedMax = __CPC.cameraStartMaximumFov or maxFov
      if math.abs(restFov - capturedRest) > 0.001 or math.abs(maxFov - capturedMax) > 0.001 then
        __CPC.cameraFovEndpointsLive = true
      end
    end

    local configuredStartFov = restFov + (maxFov - restFov) * Math.clamp(__CPC.cameraStartThrottleBlend or 0, 0, 1)
    local startFovTarget = __CPC.cameraFovEndpointsLive
      and configuredStartFov
      or Math.clamp(__CPC.cameraStartFov or __CPC.originalFov or configuredStartFov, fovMin, fovMax)
    __CPC.cameraLiveStartFov = Math.expSmooth(
      Math.clamp(__CPC.cameraLiveStartFov or startFovTarget, fovMin, fovMax),
      startFovTarget, fovTransitionSpeed, dt)
    local liveStartFov = Math.clamp(__CPC.cameraLiveStartFov, fovMin, fovMax)

    -- Z and FOV share one signed travel coordinate:
    --   -1 => -backDistance / Resting FOV, 0 => start pose, +1 => +forwardDistance / Full FOV
    local reverseFovForward = settings.throttleReverseFovForwardEffects == true
    local baseFov
    if fovStartTravel >= 0 then
      local widen = (maxFov - liveStartFov) * fovStartTravel
      baseFov = liveStartFov + (reverseFovForward and -widen or widen)
    else
      local releaseTravel = (liveStartFov - restFov) * fovStartTravel
      baseFov = liveStartFov + (reverseFovForward and -releaseTravel or releaseTravel)
    end

    -- Speed-FOV widening (degrees), decaying to zero on release.
    local speedFovDelta = reverseFovForward
      and math.min(__CPC.renderedSpeedForwardFov, 0)
      or math.max(__CPC.renderedSpeedForwardFov, 0)

    local drivingFovOffset = (__CPC.renderedGearAnticipation * (settings.throttleGearAnticipationFov or 0)
      + __CPC.renderedCornerEntry * (settings.throttleCornerEntryFov or 0)
      + __CPC.renderedCornerExit * (settings.throttleCornerExitFov or 0)) * effectScale
    local gearChangeFovDelta = __CPC.renderedGearChangeSurge
      * Math.clamp(settings.throttleGearChangeSurgeFov or 0, 0, 30)

    local driftFov = __CPC.renderedDriftFov or 0
    local driftForward = __CPC.renderedDriftForward or 0
    local driftLateral = __CPC.renderedDriftLateral or 0
    local driftYaw = __CPC.renderedDriftDirectionYaw or 0

    __CPC.renderedFov = Math.clamp(baseFov + speedFovDelta
      + __CPC.renderedFovMix * effectScale + drivingFovOffset
      + gearChangeFovDelta + driftFov, fovMin, fovMax)
    ac.setFirstPersonCameraFOV(__CPC.renderedFov)
    __CPC.fovWasApplied = true

    __CPC.applyCameraPose(__CPC.outputForward + driftForward,
      __CPC.outputLateral + driftLateral,
      __CPC.outputVertical, __CPC.outputPitch, __CPC.outputYaw + driftYaw)
    __CPC.throttleStatus = 'Active in cockpit'
  end

end
]====]