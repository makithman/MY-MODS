return [====[
  function __CPC.updateDriftLookCamera(dt, slipAngle, overall)
    local settings = __CPC.settings
    local enabled = settings.neckEnabled and settings.neckSlideFollowing
    -- This pair is owned by drift yaw, not by throttle/speed/FOV gating. It
    -- remains active while the base FOV travels anywhere between its endpoints.
    local fullSlipAngle = __CPC.Math.clamp(settings.neckDriftYawFullSlipAngle or 22, 8, 60)
    local normalizedSlip = __CPC.Math.saturate(math.abs(slipAngle) / fullSlipAngle)
    local slipBlend = normalizedSlip * normalizedSlip * (3 - 2 * normalizedSlip)
    local signedBlend = enabled and (slipAngle < 0 and -slipBlend or slipBlend) or 0
    local response = math.max(settings.neckDriftYawSpeed or 9, 0.5) * overall
    local fovForwardResponse = math.max(settings.neckDriftFovForwardSpeed
      or settings.neckDriftYawSpeed or 9, 0.5) * overall
    local driftTravel = __CPC.Math.clamp(settings.neckDriftYawBackDistance
      or settings.neckDriftForwardDistance or 0, -2.00, 2.00)
    local distanceTarget = slipBlend * driftTravel
    local yawDirection = settings.neckDriftYawReverse and -1 or 1
    local yawTarget = __CPC.Math.clamp(signedBlend * (settings.neckDriftYawAngle or 0)
      * (settings.neckAngleScale or 1) * yawDirection
      + (enabled and slipAngle or 0) * (settings.neckSlidingLookMult or 0)
      * (settings.neckFollowScale or 1), -90, 90)
    local fovTarget = slipBlend
      * __CPC.Math.clamp(settings.neckDriftFovWiden or 0, 0, 80)
    __CPC.renderedDriftDistance = __CPC.Math.expSmooth(__CPC.renderedDriftDistance or 0,
      distanceTarget, fovForwardResponse, dt)
    __CPC.renderedDriftDirectionYaw = __CPC.Math.expSmooth(__CPC.renderedDriftDirectionYaw or 0,
      yawTarget, response, dt)
    local yawRadians = math.rad(__CPC.renderedDriftDirectionYaw)
    __CPC.renderedDriftForward = __CPC.renderedDriftDistance * math.cos(yawRadians)
    __CPC.renderedDriftLateral = __CPC.renderedDriftDistance * math.sin(yawRadians)
    __CPC.renderedDriftFov = __CPC.Math.expSmooth(__CPC.renderedDriftFov or 0,
      fovTarget, fovForwardResponse, dt)
  end
]====]
