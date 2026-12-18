return [====[
      __CPC.section('HANDBRAKE STEERING TILT')
      __CPC.toggle('Enable handbrake tilt', 'neckHandbrakeTiltEnabled',
        'Hold the handbrake: steering left tilts the camera right, and steering right tilts it left. Adds downward look and sideways movement opposite to steering. The master roll switch controls tilt.')
      __CPC.slider('Handbrake tilt angle', 'neckHandbrakeTiltAngle', 0, 45, '%.1f deg')
      __CPC.slider('Handbrake look down', 'neckHandbrakeLookDownAngle', 0, 45, '%.1f deg')
      __CPC.slider('Handbrake sideways movement', 'neckHandbrakeLateralDistance', 0, 0.20, '%.3f m')
      __CPC.slider('Handbrake tilt response', 'neckHandbrakeTiltSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Handbrake tilt return speed', 'neckHandbrakeTiltReturnSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Full tilt at steering angle', 'neckHandbrakeTiltFullSteer', 15, 540, '%.0f deg')
      __CPC.reverseToggle('Reverse handbrake tilt', 'neckHandbrakeTiltReverse')

]====]
