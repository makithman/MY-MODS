return [====[
    neckLink.neckLateralLiftEnabled = settings.neckLateralLiftEnabled
    neckLink.neckLateralLiftDistance = Math.clamp(Math.finiteNumber(settings.neckLateralLiftDistance, 0.025), 0, 0.12)
    neckLink.neckLateralLiftHeight = Math.clamp(Math.finiteNumber(settings.neckLateralLiftHeight, 0.012), 0, 0.06)
    neckLink.neckLateralLiftRoll = Math.clamp(Math.finiteNumber(settings.neckLateralLiftRoll, 3), -15, 15)
    neckLink.neckLateralLiftFullSteer = Math.clamp(Math.finiteNumber(settings.neckLateralLiftFullSteer, 180), 15, 540)
    neckLink.neckLateralLiftDeadzone = Math.clamp(Math.finiteNumber(settings.neckLateralLiftDeadzone, 0.04), 0, 0.3)
    neckLink.neckLateralLiftMinSpeed = Math.clamp(Math.finiteNumber(settings.neckLateralLiftMinSpeed, 5), 0, 100)
    neckLink.neckLateralLiftFullSpeed = Math.clamp(Math.finiteNumber(settings.neckLateralLiftFullSpeed, 60), 1, 250)
    neckLink.neckLateralLiftCycleDistance = Math.clamp(Math.finiteNumber(settings.neckLateralLiftCycleDistance, 12), 1, 100)
    neckLink.neckLateralLiftResponse = Math.clamp(Math.finiteNumber(settings.neckLateralLiftResponse, 14), 1, 40)
]====]
