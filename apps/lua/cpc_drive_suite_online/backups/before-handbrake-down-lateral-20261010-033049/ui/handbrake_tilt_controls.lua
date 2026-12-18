return [====[
      __CPC.section('HANDBRAKE STEERING TILT')
      __CPC.toggle('Enable handbrake tilt', 'neckHandbrakeTiltEnabled',
        'Hold the handbrake: steering left tilts the camera right, and steering right tilts it left. Respects the master roll switch.')
      __CPC.slider('Handbrake tilt angle', 'neckHandbrakeTiltAngle', 0, 45, '%.1f deg')
      __CPC.slider('Handbrake tilt response', 'neckHandbrakeTiltSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Handbrake tilt return speed', 'neckHandbrakeTiltReturnSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Full tilt at steering angle', 'neckHandbrakeTiltFullSteer', 15, 540, '%.0f deg')
      __CPC.reverseToggle('Reverse handbrake tilt', 'neckHandbrakeTiltReverse')

]====]
