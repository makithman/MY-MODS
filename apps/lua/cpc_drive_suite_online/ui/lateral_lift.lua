return [====[
  function __CPC.drawLateralLiftPage()
    __CPC.section('STEERING LATERAL LIFT', 'Turn side and up, down through center, opposite side and up, then center.')
    __CPC.toggle('Enable steering lateral lift sweep', 'neckLateralLiftEnabled')
    __CPC.slider('Lateral travel each side (m)', 'neckLateralLiftDistance', 0, 0.12, '%.3f')
    __CPC.slider('Lift above center (m)', 'neckLateralLiftHeight', 0, 0.06, '%.3f')
    __CPC.slider('Lean toward sweep side (deg)', 'neckLateralLiftRoll', -15, 15, '%.3f')
    __CPC.slider('Steering angle for full travel (deg)', 'neckLateralLiftFullSteer', 15, 540, '%.3f')
    __CPC.slider('Steering deadzone', 'neckLateralLiftDeadzone', 0, 0.3, '%.3f')
    __CPC.slider('Road speed where sweep starts (km/h)', 'neckLateralLiftMinSpeed', 0, 100, '%.3f')
    __CPC.slider('Road speed for full travel (km/h)', 'neckLateralLiftFullSpeed', 1, 250, '%.3f')
    __CPC.slider('Road distance for a complete sweep cycle (m)', 'neckLateralLiftCycleDistance', 1, 100, '%.3f')
    __CPC.slider('Travel and return response speed', 'neckLateralLiftResponse', 1, 40, '%.3f')
    ui.textWrapped('The cycle repeats while steering. Road distance drives the cycle; speed scales travel. Center the wheel to return to rest.')
  end
]====]
