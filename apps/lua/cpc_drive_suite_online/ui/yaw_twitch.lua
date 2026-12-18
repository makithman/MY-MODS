return [====[
  function __CPC.drawYawTwitchPage()
    __CPC.section('YAW TRANSITION TWITCH',
      'On a yaw side change: new side, previous side, new side, then settle.')
    __CPC.toggle('Enable yaw transition twitch', 'neckYawTwitchEnabled')
    __CPC.slider('Minimum twitch angle', 'neckYawTwitchAngle', 0, 30, '%.1f deg')
    __CPC.slider('Complete twitch duration', 'neckYawTwitchDuration', 0.08, 0.8, '%.2f s')
    __CPC.slider('Side-change threshold', 'neckYawTwitchThreshold', 0.2, 10, '%.1f deg')
    ui.text('Set the angle to zero to disable. Small yaw changes inside the threshold do not trigger.')
  end
]====]
