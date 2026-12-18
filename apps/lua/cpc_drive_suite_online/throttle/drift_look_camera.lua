return [====[
  -- Lazily loaded once, then reused on every frame.
  local driftYawReference

  function __CPC.updateDriftLookCamera(dt, slipAngle, overall)
    local settings = __CPC.settings
    local Math = __CPC.Math

    -- This pair is owned by drift yaw, not throttle/speed/FOV gating. It stays
    -- active while the base FOV travels anywhere between its endpoints.
    local enabled = settings.neckEnabled and settings.neckDynamicMovement and settings.neckSlideFollowing

    local fullSlipAngle = Math.clamp(settings.neckDriftYawFullSlipAngle or 22, 8, 60)
    local normalizedSlip = Math.saturate(math.abs(slipAngle) / fullSlipAngle)
    local slipBlend = normalizedSlip * normalizedSlip * (3 - 2 * normalizedSlip)

    local yawResponse = math.max(settings.neckDriftYawSpeed or 9, 0.5) * overall
    local fovForwardResponse = math.max(
      settings.neckDriftFovForwardSpeed or settings.neckDriftYawSpeed or 9, 0.5) * overall

    local driftTravel = Math.clamp(
      settings.neckDriftYawBackDistance or settings.neckDriftForwardDistance or 0, -2.00, 2.00)
    local distanceTarget = enabled and slipBlend * driftTravel or 0

    local yawDirection = settings.neckDriftYawReverse and -1 or 1
    local yawAmount = (settings.neckDriftYawAngle or 35) / 35
      * (settings.neckAngleScale or 1)
      * (settings.neckFollowScale or 1)
      * yawDirection

    driftYawReference = driftYawReference or require('drift_yaw_reference')
    __CPC.referenceDriftYaw = __CPC.referenceDriftYaw or driftYawReference.new()

    local sliding = math.tan(math.rad(Math.clamp(slipAngle, -85, 85)))
    local yawTarget = driftYawReference.update(__CPC.referenceDriftYaw, dt, sliding, enabled,
      settings.neckSlidingLookMult or 0.8, yawResponse, yawAmount)

    local fovTarget = enabled and slipBlend * Math.clamp(settings.neckDriftFovWiden or 0, 0, 80) or 0

    __CPC.renderedDriftDistance = Math.expSmooth(__CPC.renderedDriftDistance or 0,
      distanceTarget, fovForwardResponse, dt)
    __CPC.renderedDriftDirectionYaw = yawTarget

    local yawRadians = math.rad(yawTarget)
    __CPC.renderedDriftForward = __CPC.renderedDriftDistance * math.cos(yawRadians)
    __CPC.renderedDriftLateral = __CPC.renderedDriftDistance * math.sin(yawRadians)

    __CPC.renderedDriftFov = Math.expSmooth(__CPC.renderedDriftFov or 0,
      fovTarget, fovForwardResponse, dt)
  end
]====]