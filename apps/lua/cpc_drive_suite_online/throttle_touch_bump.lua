-- A single short forward pulse on a fresh accelerator press.
return function(C)
  function C.resetThrottleTouchBump()
    C.touchBumpArmed = nil
    C.touchBumpReleaseTime = 0
    C.touchBumpTime = nil
    C.renderedThrottleTouchBump = 0
  end

  function C.updateThrottleTouchBump(dt, gas)
    local M, s = C.Math, C.settings
    gas = M.saturate(gas)
    dt = M.clamp(dt, 0, 0.05)
    if not s.throttleTouchBumpEnabled then
      C.resetThrottleTouchBump()
      return
    end
    local threshold = M.clamp(s.throttleTouchBumpThreshold, 0.01, 0.25)
    local released = gas <= threshold * 0.35
    if C.touchBumpArmed == nil then
      -- Loading while the pedal is already held must not trigger a surge.
      C.touchBumpArmed = released
    end
    if released then
      C.touchBumpReleaseTime = C.touchBumpReleaseTime + dt
      if C.touchBumpReleaseTime >= 0.12 then C.touchBumpArmed = true end
    else
      C.touchBumpReleaseTime = 0
    end
    if gas >= threshold and C.touchBumpArmed then
      C.touchBumpArmed = false
      C.touchBumpTime = 0
    end
    local duration = M.clamp(s.throttleTouchBumpDuration, 0.10, 0.80)
    if C.touchBumpTime ~= nil then
      C.touchBumpTime = C.touchBumpTime + dt
      if C.touchBumpTime >= duration then
        C.touchBumpTime = nil
        C.renderedThrottleTouchBump = 0
      else
        local pulse = math.sin(math.pi * C.touchBumpTime / duration)
        C.renderedThrottleTouchBump = pulse * pulse
          * M.clamp(s.throttleTouchBumpDistance, 0, 0.06)
      end
    end
  end
  C.resetThrottleTouchBump()
end
