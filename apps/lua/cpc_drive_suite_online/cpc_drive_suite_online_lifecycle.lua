-- CPC Drive Suite Online 3.9.2 — Per-frame update, recovery and release hooks
-- Generated from the former monolithic core. Shared runtime values live in __CPC.

return function(__CPC)
  -- Initialize all state variables needed by lifecycle callbacks
  __CPC.motionUpdateAccumulator = 0
  __CPC.elapsedTime = 0
  __CPC.actionFlash = 0
  __CPC.throttleWasEnabled = false
  __CPC.motionStats = __CPC.motionStats or {
    lastMs = 0, averageMs = 0, peakMs = 0, ticks = 0,
    activeChannels = 0, skippedChannels = 0, targetFps = 0
  }

  function __CPC.nextMotionDelta(dt, car)
    local fps = __CPC.Math.clamp(__CPC.Math.finiteNumber(__CPC.settings.motionUpdateFps, 120), 30, 280)
    if __CPC.settings.motionAdaptiveEnabled then
      local acceleration = car and car.acceleration or nil
      local load = math.max(
        math.abs(__CPC.Math.finiteNumber(acceleration and acceleration.x, 0)),
        math.abs(__CPC.Math.finiteNumber(acceleration and acceleration.z, 0)))
      local steering = math.abs(__CPC.Math.finiteNumber(car and car.steer, 0)) / 360
      local activity = __CPC.Math.saturate(load * 1.5 + steering * 0.5)
      local minimum = __CPC.Math.clamp(
        __CPC.Math.finiteNumber(__CPC.settings.motionAdaptiveMinFps, 45), 30, fps)
      fps = minimum + (fps - minimum) * activity
    end
    __CPC.motionStats.targetFps = fps
    local step = 1 / fps
    if dt >= step then
      __CPC.motionUpdateAccumulator = 0
      return dt
    end
    __CPC.motionUpdateAccumulator = math.min(__CPC.motionUpdateAccumulator + dt, 0.05)
    if __CPC.motionUpdateAccumulator < step then return 0 end
    local elapsed = __CPC.motionUpdateAccumulator
    __CPC.motionUpdateAccumulator = 0
    return elapsed
  end

  function script.update(dt)
    dt = __CPC.Math.clamp(dt or 0, 0, 0.05)
    __CPC.elapsedTime = __CPC.elapsedTime + dt
    __CPC.actionFlash = math.max(0, __CPC.actionFlash - dt * 1.8)
    local car = ac.getCar(__CPC.PLAYER)
    __CPC.updateFFB(dt, car)
    __CPC.updateGearShiftIsolation(dt, car)
    __CPC.syncNeckLink()
    __CPC.updateOnlineTelemetry(dt, car)
    local motionDt = __CPC.nextMotionDelta(dt, car)
    if motionDt > 0 then
      local started = os.clock and os.clock() or 0
      __CPC.updateThrottleCamera(motionDt, car)
      local elapsed = os.clock and os.clock() - started or 0
      local stats = __CPC.motionStats
      stats.lastMs = elapsed * 1000
      stats.averageMs = stats.averageMs == 0 and stats.lastMs
        or stats.averageMs + (stats.lastMs - stats.averageMs) * 0.08
      stats.peakMs = math.max(stats.peakMs, stats.lastMs)
      stats.ticks = stats.ticks + 1
    end
    __CPC.updateDriftForwardLight(dt, car)
  end

  function script.recover()
    __CPC.releaseFFB()
    __CPC.resetClutchRuntime(nil)
    __CPC.resetThrottleCameraSession()
    __CPC.resetGearShiftIsolation(nil)
    __CPC.resetAutoGearRuntime(nil)
    __CPC.throttleWasEnabled = false
    __CPC.motionUpdateAccumulator = 0
    __CPC.disposeDriftForwardLight()
    __CPC.disableNeckLink()
  end

  ac.onRelease(function()
    __CPC.releaseFFB()
    __CPC.exportSettingsJson()
    __CPC.releaseClutch('App unloaded')
    __CPC.restoreThrottleOutputs()
    __CPC.disposeDriftForwardLight()
    __CPC.disableNeckLink()
  end)

end
