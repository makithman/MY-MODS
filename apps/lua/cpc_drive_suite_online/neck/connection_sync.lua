return [====[
  __CPC.neckSequence = 0
  __CPC.neckLastAck = 0
  __CPC.neckLastAckTime = -1e9
  __CPC.neckTelemetry = {
    effectStrength = 0,
    outputX = 0,
    outputY = 0,
    outputZ = 0,
    outputYaw = 0,
    outputPitch = 0,
    outputRoll = 0
  }

  __CPC.gearIsolationRemaining = 0
  __CPC.gearIsolationHeldThrottle = 0
  __CPC.gearIsolationLastThrottle = 0
  __CPC.gearIsolationPreviousGear = nil
  __CPC.gearIsolationPreviousEngagedGear = nil
  __CPC.gearIsolationPreviousGearUp = false
  __CPC.gearIsolationPreviousGearDown = false
  __CPC.gearIsolationPreviousRequestedGear = 0
  __CPC.gearIsolationResetCounter = nil
  __CPC.gearIsolationReady = false
  __CPC.gearIsolationActive = false

  -- Speed-forward charge state. Only a real driver throttle-release edge can
  -- start the short reverse Z pulse. Gear changes and handbrake never reset,
  -- reverse or otherwise alter this dedicated speed-forward state.
  __CPC.speedForwardBaselineKmh = 0
  __CPC.speedForwardBaselineReady = false
  __CPC.speedForwardResetRequested = false
  __CPC.speedForwardReverseRemaining = 0
  __CPC.speedForwardThrottleReleased = nil

  __CPC.Math = require('cpc_drive_suite_online_math')

  function __CPC.directedMovement(value, reverseKey, scale)
    local magnitude = __CPC.Math.finiteNumber(value, 0)
    if __CPC.settings[reverseKey] then
      magnitude = -magnitude
    end
    if scale ~= nil then
      magnitude = magnitude * __CPC.Math.finiteNumber(scale, 1)
    end
    return magnitude
  end

  function __CPC.nextNeckSequence()
    __CPC.neckSequence = (__CPC.neckSequence + 1) % 4294967295
    return __CPC.neckSequence
  end

  function __CPC.syncNeckLink()
    local settings = __CPC.settings
    local neckLink = __CPC.neckLink
    local Math = __CPC.Math
    local function directionalValue(settingName, reverseKey, scale)
      return __CPC.directedMovement(settings[settingName], reverseKey, scale)
    end

    local moveScale = math.max(Math.finiteNumber(settings.neckMoveScale, 1), 0)
    local angleScale = math.max(Math.finiteNumber(settings.neckAngleScale, 1), 0)
    local hiddenScale = math.max(Math.finiteNumber(settings.neckHiddenScale, 1), 0)
    local mixScale = math.max(Math.finiteNumber(settings.neckMixScale, 1), 0)
    local followScale = math.max(Math.finiteNumber(settings.neckFollowScale, 1), 0)

    __CPC.nextNeckSequence()
    neckLink.appSequence = __CPC.neckSequence
    neckLink.suiteEnabled = settings.suiteEnabled
    neckLink.neckEnabled = settings.neckEnabled
    neckLink.neckDynamicMovement = settings.neckDynamicMovement
    neckLink.motionUpdateFps = Math.clamp(Math.finiteNumber(settings.motionUpdateFps, 120), 30, 280)
]====]
