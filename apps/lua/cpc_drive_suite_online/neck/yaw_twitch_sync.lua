return [====[
    neckLink.neckYawTwitchEnabled = settings.neckYawTwitchEnabled
    neckLink.neckYawTwitchAngle = Math.clamp(Math.finiteNumber(settings.neckYawTwitchAngle, 6), 0, 30)
    neckLink.neckYawTwitchDuration = Math.clamp(Math.finiteNumber(settings.neckYawTwitchDuration, 0.30), 0.08, 0.8)
    neckLink.neckYawTwitchThreshold = Math.clamp(Math.finiteNumber(settings.neckYawTwitchThreshold, 1.5), 0.2, 10)
]====]
