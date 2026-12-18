return [====[
    neckLink.neckWheelMotionEnabled = settings.neckWheelMotionEnabled
    neckLink.neckWheelFullSteer = Math.clamp(Math.finiteNumber(settings.neckWheelFullSteer, 180), 15, 540)
    neckLink.neckWheelSway = Math.clamp(Math.finiteNumber(settings.neckWheelSway, 0.012), -0.06, 0.06)
    neckLink.neckWheelYaw = Math.clamp(Math.finiteNumber(settings.neckWheelYaw, 2), -15, 15)
    neckLink.neckWheelRoll = Math.clamp(Math.finiteNumber(settings.neckWheelRoll, 1.5), -12, 12)
    neckLink.neckWheelFlick = Math.clamp(Math.finiteNumber(settings.neckWheelFlick, 0.008), -0.04, 0.04)
    neckLink.neckHandbrakeMotionEnabled = settings.neckHandbrakeMotionEnabled
    neckLink.neckHandbrakePull = Math.clamp(Math.finiteNumber(settings.neckHandbrakePull, 0.018), -0.08, 0.08)
    neckLink.neckHandbrakeLift = Math.clamp(Math.finiteNumber(settings.neckHandbrakeLift, 0.006), -0.04, 0.04)
    neckLink.neckHandbrakeYaw = Math.clamp(Math.finiteNumber(settings.neckHandbrakeYaw, 3), -20, 20)
    neckLink.neckHandbrakeRelease = Math.clamp(Math.finiteNumber(settings.neckHandbrakeRelease, 0.012), -0.06, 0.06)
    neckLink.neckPedalLoadEnabled = settings.neckPedalLoadEnabled
    neckLink.neckThrottleLoad = Math.clamp(Math.finiteNumber(settings.neckThrottleLoad, 0.012), -0.06, 0.06)
    neckLink.neckBrakeLoad = Math.clamp(Math.finiteNumber(settings.neckBrakeLoad, 0.022), -0.08, 0.08)
    neckLink.neckBrakePitch = Math.clamp(Math.finiteNumber(settings.neckBrakePitch, 2), -15, 15)
    neckLink.neckPedalRelease = Math.clamp(Math.finiteNumber(settings.neckPedalRelease, 0.01), -0.04, 0.04)
    neckLink.neckClutchMotionEnabled = settings.neckClutchMotionEnabled
    neckLink.neckClutchTravel = Math.clamp(Math.finiteNumber(settings.neckClutchTravel, 0.008), -0.04, 0.04)
    neckLink.neckClutchEngage = Math.clamp(Math.finiteNumber(settings.neckClutchEngage, 0.012), -0.05, 0.05)
    neckLink.neckInputMotionAttack = Math.clamp(Math.finiteNumber(settings.neckInputMotionAttack, 14), 1, 40)
    neckLink.neckInputMotionRelease = Math.clamp(Math.finiteNumber(settings.neckInputMotionRelease, 9), 1, 40)
    neckLink.neckInputMotionCurve = Math.clamp(Math.finiteNumber(settings.neckInputMotionCurve, 1.4), 0.3, 3)
    neckLink.neckInputMotionDeadzone = Math.clamp(Math.finiteNumber(settings.neckInputMotionDeadzone, 0.02), 0, 0.2)
    neckLink.neckInputMotionFullSpeed = Math.clamp(Math.finiteNumber(settings.neckInputMotionFullSpeed, 30), 1, 200)
]====]
