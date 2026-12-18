return [====[
  -- Slider debug states: 0 = inactive, 1 = enabled/idle, 2 = live output.
  local debugLinearChannel = {}
  for index = 1, #__CPC.LINEAR_CHANNELS do
    local channel = __CPC.LINEAR_CHANNELS[index]
    for _, key in pairs(channel.keys) do debugLinearChannel[key] = channel end
  end

  local function debugStatus(enabled, live)
    if not enabled then return 0 end
    return live and 2 or 1
  end

  local function debugLive(value, threshold)
    return math.abs(tonumber(value) or 0) > (threshold or 0.0001)
  end

  local function debugAny(...)
    for index = 1, select('#', ...) do
      if debugLive(select(index, ...)) then return true end
    end
    return false
  end

  local function debugNeckAxis(key)
    local output = __CPC.neckTelemetry or {}
    if string.find(key, 'MoveX', 1, true) then return output.outputX end
    if string.find(key, 'MoveY', 1, true) then return output.outputY end
    if string.find(key, 'MoveZ', 1, true) then return output.outputZ end
    if string.find(key, 'Oval', 1, true) then
      return debugAny(output.outputX, output.outputY) and 1 or 0
    end
    if string.find(key, 'YawBack', 1, true) then return output.outputZ end
    if string.find(key, 'Yaw', 1, true) or string.find(key, 'Sliding', 1, true)
        or string.find(key, 'Following', 1, true) or string.find(key, 'Steering', 1, true)
        or string.find(key, 'Lookahead', 1, true) then return output.outputYaw end
    if string.find(key, 'Pitch', 1, true) then return output.outputPitch end
    if string.find(key, 'Roll', 1, true) then return output.outputRoll end
    if string.find(key, 'Mix', 1, true) then
      return debugAny(output.outputX, output.outputY, output.outputZ,
        output.outputYaw, output.outputPitch, output.outputRoll) and 1 or 0
    end
    return debugAny(output.outputX, output.outputY, output.outputZ,
      output.outputYaw, output.outputPitch, output.outputRoll) and 1 or 0
  end

  function __CPC.sliderDebugStatus(key)
    if type(key) ~= 'string' then return nil end
    local settings = __CPC.settings
    local suiteOn = settings.suiteEnabled == true
    local channel = debugLinearChannel[key]
    if channel then
      local enabled = suiteOn and settings.throttleEnabled and settings.throttleDynamicsEnabled
        and settings[channel.keys.enabled] ~= false
        and (not channel.extended or settings.throttleLinearMasterEnabled)
      local state = __CPC.linearState[channel.base] or {}
      return debugStatus(enabled, debugLive(state.norm, 0.01))
    end

    if string.sub(key, 1, 8) == 'throttle' then
      local enabled = suiteOn and settings.throttleEnabled
      local live = false
      if string.find(key, 'GearAnticipation', 1, true) then
        enabled = enabled and settings.throttleGearAnticipationEnabled
        live = debugLive(__CPC.renderedGearAnticipation, 0.01)
      elseif string.find(key, 'CornerEntry', 1, true) then
        enabled = enabled and settings.throttleCornerEntryEnabled
        live = debugLive(__CPC.renderedCornerEntry, 0.01)
      elseif string.find(key, 'CornerExit', 1, true) then
        enabled = enabled and settings.throttleCornerExitEnabled
        live = debugLive(__CPC.renderedCornerExit, 0.01)
      elseif string.find(key, 'SpeedForward', 1, true) or key == 'throttleSpeedFovWiden' then
        enabled = enabled and settings.throttleSpeedForwardEnabled
        live = debugAny(__CPC.renderedSpeedForward, __CPC.renderedSpeedForwardFov)
      elseif string.find(key, 'SyncedY', 1, true) then
        enabled = enabled and settings.throttleSyncedYEnabled
        live = debugLive(__CPC.outputVertical)
      elseif string.find(key, 'Vertical', 1, true) then live = debugLive(__CPC.renderedVertical)
      elseif string.find(key, 'Lateral', 1, true) then live = debugLive(__CPC.renderedLateral)
      elseif string.find(key, 'Pitch', 1, true) then live = debugLive(__CPC.renderedPitch, 0.01)
      elseif string.find(key, 'Yaw', 1, true) then live = debugLive(__CPC.renderedYaw, 0.01)
      elseif string.find(key, 'Fov', 1, true) or string.find(key, 'FOV', 1, true) then
        live = debugAny(__CPC.renderedFovMix, __CPC.renderedSpeedForwardFov, __CPC.renderedDriftFov)
          or debugLive((__CPC.renderedFov or 0) - (settings.throttleRestingFov or 0), 0.02)
      else
        live = debugAny(__CPC.outputForward, __CPC.outputVertical, __CPC.outputLateral,
          __CPC.outputPitch, __CPC.outputYaw)
      end
      return debugStatus(enabled, live)
    end

    if string.sub(key, 1, 4) == 'neck' then
      local enabled = suiteOn and settings.neckEnabled and settings.neckDynamicMovement
        and __CPC.neckIsOnline()
      if string.find(key, 'RollShakeSpeed', 1, true) then
        enabled = enabled and settings.neckRollShakeEnabled
      elseif string.find(key, 'Sliding', 1, true) then
        enabled = enabled and settings.neckSlideFollowing
      elseif string.find(key, 'TrackFollowing', 1, true) or key == 'neckLookaheadDistance' then
        enabled = enabled and settings.neckTrackFollowing
      end
      return debugStatus(enabled, debugLive(debugNeckAxis(key)))
    end

    if string.sub(key, 1, 6) == 'clutch' then
      local enabled = suiteOn and settings.clutchEnabled
      if string.find(key, 'Launch', 1, true) then enabled = enabled and settings.clutchLaunchEnabled
      elseif string.find(key, 'AntiStall', 1, true) then enabled = enabled and settings.clutchAntiStallEnabled
      elseif string.find(key, 'Shift', 1, true) then enabled = enabled and settings.clutchShiftEnabled
      elseif string.find(key, 'Kick', 1, true) then enabled = enabled and settings.clutchKickEnabled end
      local live = __CPC.clutchStatusKind == 'action'
        or (__CPC.telemetry and __CPC.telemetry.clutchOverrideActive == true)
      return debugStatus(enabled, live)
    end

    return nil
  end

  function __CPC.drawSliderDebugCircle(key, center)
    local state = __CPC.sliderDebugStatus(key)
    if state == nil then return end
    local color = state == 2 and __CPC.Theme.COLOR_ACTIVE
      or (state == 1 and __CPC.Theme.COLOR_ACTION or __CPC.Theme.COLOR_WARNING)
    local pulse = state == 2 and __CPC.uiPulse(4.5, 0.55) or 0.45
    ui.drawCircleFilled(center, 4, rgbm(color.r, color.g, color.b, 0.96), 16)
    ui.drawCircle(center, 6, rgbm(color.r, color.g, color.b, pulse), 20, 1.2)
  end

  function __CPC.drawEffectDebugLegend()
    local page = __CPC.settings.uiPage
    if page ~= 2 and page ~= 3 and page ~= 4 and page ~= 7 then return end
    ui.textColored('● ACTIVE', __CPC.Theme.COLOR_ACTIVE)
    ui.sameLine(0, 10)
    ui.textColored('● READY', __CPC.Theme.COLOR_ACTION)
    ui.sameLine(0, 10)
    ui.textColored('● INACTIVE', __CPC.Theme.COLOR_WARNING)
    ui.separator()
  end

]====]
