return [====[
    local ack = neckLink.backendSequence
    local previousSequence = __CPC.neckSequence == 0 and 4294967294 or __CPC.neckSequence - 1
    if ack ~= __CPC.neckLastAck and (ack == __CPC.neckSequence or ack == previousSequence) then
      __CPC.neckLastAck = ack
      __CPC.neckLastAckTime = os.preciseClock()
    end
    __CPC.neckTelemetry.effectStrength = Math.finiteNumber(neckLink.neckEffectStrength, 0)
    __CPC.neckTelemetry.outputX = Math.finiteNumber(neckLink.neckOutputX, 0)
    __CPC.neckTelemetry.outputY = Math.finiteNumber(neckLink.neckOutputY, 0)
    __CPC.neckTelemetry.outputZ = Math.finiteNumber(neckLink.neckOutputZ, 0)
    __CPC.neckTelemetry.outputYaw = Math.finiteNumber(neckLink.neckOutputYaw, 0)
    __CPC.neckTelemetry.outputPitch = Math.finiteNumber(neckLink.neckOutputPitch, 0)
    __CPC.neckTelemetry.outputRoll = Math.finiteNumber(neckLink.neckOutputRoll, 0)
  end

  function __CPC.disableNeckLink()
    __CPC.nextNeckSequence()
    __CPC.neckLink.appSequence = __CPC.neckSequence
    __CPC.neckLink.suiteEnabled = false
    __CPC.neckLink.neckEnabled = false
    __CPC.neckLink.neckDynamicMovement = false
    __CPC.neckLink.neckRollEnabled = false
  end

  __CPC.controlsOverride = nil






end
]====]
