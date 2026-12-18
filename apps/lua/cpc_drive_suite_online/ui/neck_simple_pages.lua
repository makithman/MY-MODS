return [====[
      __CPC.slider('Entry response speed', 'throttleCornerEntrySpeed', 0.1, 30, '%.1f')
      ui.separator()
      __CPC.toggle('Enable corner-exit response', 'throttleCornerExitEnabled')
      __CPC.slider('Exit camera movement', 'throttleCornerExitDistance', -0.10, 0.10, '%+.3f m')
      __CPC.slider('Exit view-width change', 'throttleCornerExitFov', -10, 10, '%+.1f deg')
      __CPC.slider('Exit response speed', 'throttleCornerExitSpeed', 0.1, 30, '%.1f')
      ui.text(string.format('Entry / exit: %.0f%% / %.0f%%',
        __CPC.renderedCornerEntry * 100, __CPC.renderedCornerExit * 100))

    elseif __CPC.settings.throttlePage == 8 then
      __CPC.drawThrottleAdvancedPage()

    else
      __CPC.drawThrottleAdvancedPage()
    end

    __CPC.section('THROTTLE TOUCH BUMP',
      'A short forward nudge on the first pedal touch. Release the throttle to rearm it.')
    __CPC.toggle('Enable throttle touch bump', 'throttleTouchBumpEnabled')
    __CPC.slider('Touch bump distance', 'throttleTouchBumpDistance', 0, 0.06, '%.3f m')
    __CPC.slider('Touch bump duration', 'throttleTouchBumpDuration', 0.10, 0.80, '%.2f s')
    __CPC.slider('Touch activation threshold', 'throttleTouchBumpThreshold', 0.01, 0.25, '%.2f')

    __CPC.section('THROTTLE CAMERA CONTROLS')
    if ui.button('RETURN TO REST') then
      __CPC.resetThrottleMotion()
      if __CPC.settings.throttleEnabled and __CPC.sim.cameraMode == ac.CameraMode.Cockpit then
        local fovMin, fovMax = __CPC.fovHardBounds()
        ac.setFirstPersonCameraFOV(__CPC.Math.clamp(__CPC.settings.throttleRestingFov, fovMin, fovMax))
        __CPC.fovWasApplied = true
        __CPC.applyCameraPose(0, 0, 0, 0, 0)
      end
    end
    ui.sameLine()
    if ui.button('RESET THROTTLE') then
      __CPC.copyDefaultsWithPrefix('throttle')
      __CPC.resetThrottleMotion()
    end
  end

  function __CPC.drawDriftForwardLightControls()
    __CPC.section('DRIFT FORWARD LIGHT',
      'A taxi-style point light moves ahead of the car and fades in with drift yaw.')
    __CPC.toggle('Enable drift forward light', 'driftForwardLightEnabled')
    if ui.button('TEST DRIFT LIGHT') then __CPC.driftForwardLightTestTime = 2.5 end
    ui.sameLine()
    ui.textColored(__CPC.driftForwardLightStatus or 'Waiting for drift yaw',
      __CPC.driftForwardLightActive and __CPC.Theme.COLOR_ACTIVE or __CPC.Theme.COLOR_MUTED)
    __CPC.slider('Light starts at slip angle', 'driftForwardLightActivationAngle', 0, 45, '%.0f deg')
    __CPC.slider('Light reaches full at', 'driftForwardLightFullAngle', 1, 60, '%.0f deg')
    if __CPC.settings.driftForwardLightFullAngle
        <= __CPC.settings.driftForwardLightActivationAngle then
      __CPC.settings.driftForwardLightFullAngle =
        __CPC.settings.driftForwardLightActivationAngle + 1
    end
    __CPC.slider('Minimum road speed', 'driftForwardLightMinSpeedKmh', 0, 120, '%.0f km/h')
    __CPC.slider('Light brightness', 'driftForwardLightBrightness', 0, 80, '%.1fx')
    __CPC.slider('Light range', 'driftForwardLightRange', 1, 45, '%.1f m')
    __CPC.slider('Forward position', 'driftForwardLightForwardOffset', 0, 25, '%.1f m')
    __CPC.slider('Height', 'driftForwardLightHeight', 0, 3, '%.2f m')
    __CPC.slider('Side position', 'driftForwardLightSideOffset', -3, 3, '%+.2f m')
    __CPC.slider('Fade response', 'driftForwardLightFadeSpeed', 0.5, 20, '%.1f')
    __CPC.slider('Light red', 'driftForwardLightColorR', 0, 1, '%.2f')
    __CPC.slider('Light green', 'driftForwardLightColorG', 0, 1, '%.2f')
    __CPC.slider('Light blue', 'driftForwardLightColorB', 0, 1, '%.2f')
  end

  function __CPC.drawNeckPage()
    if not __CPC.drawingSubwheelSettings then
      __CPC.section('DYNAMIC 6DOF NECKFX')
      __CPC.toggle('Enable NeckFX output', 'neckEnabled')
      ui.sameLine()
      ui.textColored(__CPC.neckIsOnline() and 'BACKEND ONLINE' or 'BACKEND OFFLINE',
        __CPC.neckIsOnline() and __CPC.Theme.COLOR_ACTIVE or __CPC.Theme.COLOR_WARNING)
    end

    if __CPC.settings.neckPage == 1 then
      __CPC.section('MASTER EFFECTS')
      __CPC.drawSectionPresets('neckMaster')
      __CPC.toggle('Enable all six dynamic axes', 'neckDynamicMovement')
      __CPC.slider('Overall effects speed', 'neckOverallSpeed', 0.1, 3.0, '%.1fx')
      __CPC.slider('Full movement at G-force', 'neckGForceAtFull', 0.2, 6.0, '%.2f G')
      __CPC.slider('Position master scale', 'neckMoveScale', 0, 3.0, '%.2fx')
      __CPC.slider('Angle master scale', 'neckAngleScale', 0, 3.0, '%.2fx')
      __CPC.slider('Hidden-jerk master scale', 'neckHiddenScale', 0, 3.0, '%.2fx')
      __CPC.slider('Cross-axis mix master scale', 'neckMixScale', 0, 3.0, '%.2fx')
      __CPC.slider('Following master scale', 'neckFollowScale', 0, 3.0, '%.2fx')
      __CPC.toggle('Use mph for effects cap', 'neckEffectSpeedCapMph')
      local unit = __CPC.settings.neckEffectSpeedCapMph and 'mph' or 'km/h'
      __CPC.slider('Effects reach full at', 'neckEffectSpeedCap', 1,
        __CPC.settings.neckEffectSpeedCapMph and 120 or 200, '%.0f ' .. unit)
      ui.textWrapped('Overall speed multiplies every individual response speed plus slide, steering and track-following response. Amounts remain unchanged.')

      __CPC.section('LIVE BACKEND OUTPUT')
      ui.progressBar(__CPC.neckTelemetry.effectStrength, vec2(ui.availableSpaceX(), 18),
        string.format('Road-speed effect strength %.0f%%', __CPC.neckTelemetry.effectStrength * 100))
      ui.text(string.format('Position X/Y/Z: %+.1f / %+.1f / %+.1f mm',
        __CPC.neckTelemetry.outputX * 1000, __CPC.neckTelemetry.outputY * 1000,
        __CPC.neckTelemetry.outputZ * 1000))
      ui.text(string.format('Yaw / pitch / roll: %+.2f / %+.2f / %+.2f deg',
        __CPC.neckTelemetry.outputYaw, __CPC.neckTelemetry.outputPitch, __CPC.neckTelemetry.outputRoll))
      ui.text(string.format('Sweep level %.0f%%, direction %+.0f, crest lift %.1f mm',
        (__CPC.neckTelemetry.mirrorLevel or 0) * 100,
        __CPC.neckTelemetry.mirrorDirection or 0,
        (__CPC.neckTelemetry.crestLift or 0) * 1000))
      ui.text(string.format('Sweeps counted: %d',
        math.floor(__CPC.neckTelemetry.sweepCount or 0)))
      ui.text(string.format('Car acceleration X/Y/Z: %+.2f / %+.2f / %+.2f G',
        __CPC.telemetry.accelerationX, __CPC.telemetry.accelerationY, __CPC.telemetry.accelerationZ))
      if not __CPC.neckIsOnline() then
        ui.textColored('Select CPC Drive Suite Online - NeckFX Backend in CSP and reload the session.',
          __CPC.Theme.COLOR_WARNING)
      end

    elseif __CPC.settings.neckPage == 2 then
      __CPC.section('X — LATERAL HEAD MOVEMENT')
      __CPC.drawSectionPresets('neckX')
      __CPC.slider('X movement distance', 'neckMoveXDistance', 0, 0.15, '%.3f m')
      __CPC.reverseToggle('Reverse X movement', 'neckMoveXReverse')
      __CPC.slider('X response speed', 'neckMoveXSpeed', 0.5, 30, '%.1f')
      __CPC.section('Y — VERTICAL HEAD MOVEMENT')
      __CPC.drawSectionPresets('neckY')
      __CPC.slider('Y movement distance', 'neckMoveYDistance', 0, 0.10, '%.3f m')
      __CPC.reverseToggle('Reverse Y movement', 'neckMoveYReverse')
      __CPC.slider('Y response speed', 'neckMoveYSpeed', 0.5, 30, '%.1f')
      __CPC.section('Z — FORWARD / BACK MOVEMENT')
      __CPC.drawSectionPresets('neckZ')
      __CPC.slider('Z movement distance', 'neckMoveZDistance', 0, 0.15, '%.3f m')
      __CPC.reverseToggle('Reverse Z movement', 'neckMoveZReverse')
      __CPC.slider('Z response speed', 'neckMoveZSpeed', 0.5, 30, '%.1f')
      __CPC.section('OVAL XY MOVEMENT')
      __CPC.slider('Oval width', 'neckOvalWidth', 0, 0.15, '%.3f m')
      __CPC.slider('Oval height', 'neckOvalHeight', 0, 0.10, '%.3f m')
      __CPC.slider('Oval rotation speed', 'neckOvalSpeed', 0, 5, '%.2f rotations/s')

      __CPC.section('SWEEP MOTION',
        'Left-to-right and right-to-left sweeps of the car drive symmetric head motion.')
      __CPC.toggle('Enable Mirror Glide', 'neckMirrorGlideEnabled',
        'Mirrored X, yaw and roll on each sweep. Sweep direction sets the sign.')
      __CPC.slider('Mirror Glide X distance', 'neckMirrorGlideDistance', 0, 0.10, '%.3f m')
      __CPC.slider('Sweep threshold', 'neckMirrorGlideThreshold', 0.05, 1.5, '%.2f G')
      __CPC.slider('Sweep hold time', 'neckMirrorGlideHold', 0.1, 3, '%.1f s')
      __CPC.slider('Mirror Glide response', 'neckMirrorGlideSpeed', 0.5, 30, '%.1f')
      __CPC.slider('Direction bias', 'neckMirrorGlideBias', -1, 1, '%+.2f')
      __CPC.toggle('Invert Mirror Glide', 'neckMirrorGlideInvert')
      __CPC.toggle('Enable Sweep Crest Lift', 'neckSweepCrestLiftEnabled',
        'Same vertical lift on every sweep, regardless of direction.')
      __CPC.slider('Crest lift height', 'neckSweepCrestLiftDistance', 0, 0.06, '%.3f m')
      __CPC.slider('Crest lift response', 'neckSweepCrestLiftSpeed', 0.5, 30, '%.1f')

    elseif __CPC.settings.neckPage == 3 then
      __CPC.section('PRIMARY ROTATION')
      __CPC.drawSectionPresets('neckPrimaryRotation')
      __CPC.slider('Wheel yaw angle', 'neckYawAngle', 0, 360, '%.1f deg')
      __CPC.reverseToggle('Reverse yaw movement', 'neckYawReverse')
      __CPC.slider('Wheel yaw response speed', 'neckYawSpeed', 0.5, 30, '%.1f')
      ui.textWrapped('Primary yaw follows only the wheel: full angle at 360 degrees of steering, including at rest. Other yaw layers add their own effects.')
      __CPC.slider('Roll angle', 'neckRollAngle', 0, 180, '%.1f deg')
      __CPC.toggle('Enable roll (all roll effects)', 'neckRollEnabled',
        'Master roll switch: disables normal, drift, banking, speed, hidden, shake and mixed roll together.')
      __CPC.reverseToggle('Reverse roll movement', 'neckRollReverse')
      __CPC.slider('Roll response speed', 'neckRollSpeed', 0.5, 30, '%.1f')
      __CPC.toggle('Traditional roll', 'neckTraditionalRollEnabled')
      __CPC.toggle('Roll shake', 'neckRollShakeEnabled')
      __CPC.toggle('Combine roll + shake', 'neckCombineRollShake')
      __CPC.slider('Roll shake speed', 'neckRollShakeSpeed', 0, 5, '%.2f cycles/s')

]====]
