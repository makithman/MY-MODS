-- CPC drift-yaw forward light. Uses the same regular point-light behavior as
-- the Backfire Only taxi light, but places the source ahead of the player car.

return function(__CPC)
  __CPC.driftForwardLight = nil
  __CPC.driftForwardLightIntensity = 0
  __CPC.driftForwardLightAngle = 0
  __CPC.driftForwardLightActive = false
  __CPC.driftForwardLightTestTime = 0
  __CPC.driftForwardLightStatus = 'Waiting for drift yaw'

  local function disposeLight()
    if __CPC.driftForwardLight then
      __CPC.driftForwardLight:dispose()
      __CPC.driftForwardLight = nil
    end
  end

  local function createLight()
    if not ac.LightSource or not ac.LightType then
      __CPC.driftForwardLightStatus = 'CSP LightSource API unavailable'
      return nil
    end

    local light = ac.LightSource(ac.LightType.Regular)
    light.rangeGradientOffset = 0
    light.spot = 0
    light.shadows = false
    light.specularMultiplier = 0.45
    light.diffuseConcentration = 0.05
    light.fadeAt = 90
    light.fadeSmooth = 25
    light.skipLightMap = false
    light.affectsCars = true
    light.showInReflections = true
    light.longSpecular = 0.4
    return light
  end

  function __CPC.disposeDriftForwardLight()
    disposeLight()
    __CPC.driftForwardLightIntensity = 0
    __CPC.driftForwardLightActive = false
  end

  function __CPC.updateDriftForwardLight(dt, car)
    local settings = __CPC.settings
    __CPC.driftForwardLightTestTime = math.max(
      (__CPC.driftForwardLightTestTime or 0) - dt, 0)

    if not settings.suiteEnabled
        or (not settings.driftForwardLightEnabled
          and __CPC.driftForwardLightTestTime <= 0) then
      __CPC.disposeDriftForwardLight()
      __CPC.driftForwardLightStatus = settings.suiteEnabled
        and 'Drift forward light disabled' or 'Suite paused'
      return
    end

    if not car then
      __CPC.disposeDriftForwardLight()
      __CPC.driftForwardLightStatus = 'Waiting for player car'
      return
    end

    local sideSpeed = __CPC.Math.finiteNumber(
      car.localVelocity and car.localVelocity.x, 0)
    local speedMs = math.abs(__CPC.Math.finiteNumber(car.speedMs, 0))
    local slipAngle = math.deg(math.atan(sideSpeed / math.max(speedMs, 3)))
    local absoluteAngle = math.abs(slipAngle)
    local activationAngle = __CPC.Math.clamp(
      settings.driftForwardLightActivationAngle or 8, 0, 60)
    local fullAngle = math.max(
      settings.driftForwardLightFullAngle or 25, activationAngle + 1)
    local angleMix = __CPC.Math.saturate(
      (absoluteAngle - activationAngle) / (fullAngle - activationAngle))
    angleMix = angleMix * angleMix * (3 - 2 * angleMix)
    local minSpeed = math.max(settings.driftForwardLightMinSpeedKmh or 15, 0)
    local speedMix = __CPC.Math.saturate(
      (math.abs(car.speedKmh or 0) - minSpeed) / 12)
    local target = angleMix * speedMix

    if __CPC.driftForwardLightTestTime > 0 then target = 1 end

    local fadeSpeed = math.max(settings.driftForwardLightFadeSpeed or 8, 0.1)
    __CPC.driftForwardLightIntensity = __CPC.Math.expSmooth(
      __CPC.driftForwardLightIntensity or 0, target, fadeSpeed, dt)
    __CPC.driftForwardLightAngle = slipAngle
    __CPC.driftForwardLightActive = target > 0.01

    if __CPC.driftForwardLightIntensity <= 0.005 then
      disposeLight()
      __CPC.driftForwardLightStatus = 'Waiting for drift yaw'
      return
    end

    if not __CPC.driftForwardLight then
      __CPC.driftForwardLight = createLight()
      if not __CPC.driftForwardLight then return end
    end

    local light = __CPC.driftForwardLight
    local intensity = __CPC.driftForwardLightIntensity
      * math.max(settings.driftForwardLightBrightness or 18, 0)
    light.range = math.max(settings.driftForwardLightRange or 18, 0.5)
    light.position:set(car.position)
    light.position:addScaled(car.up, settings.driftForwardLightHeight or 0.60)
    light.position:addScaled(car.look, settings.driftForwardLightForwardOffset or 8.0)
    light.position:addScaled(car.side, settings.driftForwardLightSideOffset or 0)
    light.color = rgb(
      __CPC.Math.clamp(settings.driftForwardLightColorR or 1, 0, 1) * intensity,
      __CPC.Math.clamp(settings.driftForwardLightColorG or 0.94, 0, 1) * intensity,
      __CPC.Math.clamp(settings.driftForwardLightColorB or 0.78, 0, 1) * intensity)
    __CPC.driftForwardLightStatus = string.format(
      'Active: slip %+.1f deg, light %.0f%%', slipAngle,
      __CPC.driftForwardLightIntensity * 100)
  end
end
