-- Native FFB is processed at physics rate by the companion CSP script.
return function(C)
  local elapsed = 1
  local event = 'cpc.drive-suite.ffb.v1'
  C.ffbStatus = 'Waiting for FFB processor'
  function C.releaseFFB()
    ac.broadcastSharedEvent(event, { enabled = false })
    elapsed = 1
  end
  function C.updateFFB(dt, car)
    elapsed = elapsed + dt
    if elapsed < 0.25 then return end
    elapsed = 0
    local s = C.settings
    local listeners = ac.broadcastSharedEvent(event, {
      enabled = s.suiteEnabled and s.ffbEnabled and car ~= nil,
      gain = s.ffbGain, gamma = s.ffbSmallForce, minimum = s.ffbMinimum,
      damping = s.ffbDamping, friction = s.ffbFriction, smoothing = s.ffbSmoothing
    })
    C.ffbStatus = listeners == 0 and 'Processor offline: restart the driving session'
      or (s.suiteEnabled and s.ffbEnabled and 'Strong FFB active' or 'Original FFB')
  end
  function C.drawFFBControls()
    C.section('WHEEL FORCE FEEDBACK',
      'Keep normal car feedback with stronger small forces and steady steering resistance.')
    C.toggle('Enable wheel FFB tweaks', 'ffbEnabled')
    ui.textWrapped(C.ffbStatus)
    if ui.button('STRONG AND STIFF##ffb', vec2(ui.availableSpaceX(), 26)) then
      local s = C.settings
      s.ffbEnabled, s.ffbGain, s.ffbSmallForce = true, 1.20, 0.85
      s.ffbMinimum, s.ffbDamping, s.ffbFriction, s.ffbSmoothing = 0.04, 0.15, 0.04, 0.004
      elapsed = 1
    end
    C.slider('FFB strength', 'ffbGain', 0.5, 1.6, '%.2fx')
    C.slider('Small-force curve (lower = stronger)', 'ffbSmallForce', 0.65, 1, '%.2f')
    C.slider('Dead-force compensation', 'ffbMinimum', 0, 0.12, '%.3f')
    C.slider('Wheel damping', 'ffbDamping', 0, 0.4, '%.2f')
    C.slider('Wheel friction', 'ffbFriction', 0, 0.10, '%.3f')
    C.slider('Brief force smoothing', 'ffbSmoothing', 0, 0.015, '%.3f s')
    ui.textWrapped('Compensation fades smoothly through zero. Friction resists movement; tyre grip loss still comes through. Reduce compensation if the wheel chatters, or gain if cornering forces become flat.')
  end
end
