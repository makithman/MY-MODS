return [====[
-- Reads the current car's steering data and applies camera-safe values.
  __CPC.carControlsStatus = 'Waiting for current car data'
  __CPC.carControlsData = nil
  __CPC.carControlsCarID = nil
  __CPC.carControlsWasEnabled = false

  local function controlsValue(ini, key, fallback)
    local ok, value = pcall(ini.get, ini, 'CONTROLS', key, fallback)
    if not ok then return fallback end
    return __CPC.Math.finiteNumber(tonumber(value), fallback)
  end

  function __CPC.applyCurrentCarControls()
    local carID = ac.getCarID and ac.getCarID(__CPC.PLAYER) or nil
    if not carID or carID == '' then
      __CPC.carControlsStatus = 'Current car is not available yet'
      return false
    end

    local ok, ini = pcall(ac.INIConfig.carData, __CPC.PLAYER, 'controls.ini')
    if not ok then ini = nil end

    local data = {
      carID = carID,
      ffMult = ini and controlsValue(ini, 'FFMULT', 0) or 0,
      steerAssist = ini and controlsValue(ini, 'STEER_ASSIST', 0) or 0,
      steerLock = ini and controlsValue(ini, 'STEER_LOCK', 0) or 0,
      steerRatio = ini and controlsValue(ini, 'STEER_RATIO', 0) or 0,
      linearRodRatio = ini and controlsValue(ini, 'LINEAR_STEER_ROD_RATIO', 0) or 0
    }
    data.steerLockSource = 'controls.ini'
    if data.steerLock < 30 or data.steerLock > 1440 then
      local car = ac.getCar(__CPC.PLAYER)
      data.steerLock = car and __CPC.Math.finiteNumber(car.steerLock, 0) or 0
      data.steerLockSource = 'live car data'
    end
    __CPC.carControlsData = data

    if data.steerLock < 30 or data.steerLock > 1440 then
      __CPC.carControlsStatus = 'STEER_LOCK unavailable in controls.ini and live car data for ' .. carID
      return false
    end

    __CPC.settings.throttleSteeringAtFull = data.steerLock
    __CPC.carControlsStatus = string.format('Applied %s steering lock: %.0f deg (%s)',
      carID, data.steerLock, data.steerLockSource)
    return true
  end

  function __CPC.updateCarControlsAutoSet()
    local carID = ac.getCarID and ac.getCarID(__CPC.PLAYER) or nil
    if not carID or carID == '' then return end
    local enabled = __CPC.settings.carControlsAutoSet
    local shouldApply = carID ~= __CPC.carControlsCarID or (enabled and not __CPC.carControlsWasEnabled)
    __CPC.carControlsCarID = carID
    __CPC.carControlsWasEnabled = enabled
    if not shouldApply then return end
    if enabled then
      __CPC.applyCurrentCarControls()
    else
      __CPC.carControlsStatus = 'Auto-set is off for ' .. carID
    end
  end
]====]
