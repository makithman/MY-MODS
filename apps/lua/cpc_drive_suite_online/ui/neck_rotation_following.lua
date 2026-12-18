return [====[
      __CPC.section('EXTRA ROAD AND SLIDE ROTATION')
      __CPC.drawSectionPresets('neckRoadRotation')
      __CPC.slider('Drift yaw angle', 'neckDriftYawAngle', 0, 360, '%.1f deg')
      __CPC.reverseToggle('Reverse drift yaw movement', 'neckDriftYawReverse')
      __CPC.slider('Drift yaw response', 'neckDriftYawSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Full yaw at slip angle', 'neckDriftYawFullSlipAngle', 8, 60, '%.0f deg')
      __CPC.slider('Drift roll angle', 'neckDriftRollAngle', 0, 180, '%.1f deg')
      __CPC.reverseToggle('Reverse drift roll movement', 'neckDriftRollReverse')
      __CPC.slider('Drift roll response', 'neckDriftRollSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Drift travel - back / forward', 'neckDriftYawBackDistance', -2.00, 2.00, '%+.3f m')
      __CPC.slider('Drift FOV widen', 'neckDriftFovWiden', 0, 80, '%.1f deg')
      __CPC.slider('Drift FOV + travel speed', 'neckDriftFovForwardSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Drift move upward', 'neckDriftYUpDistance', 0, 0.25, '%.3f m')
      __CPC.slider('Drift upward response', 'neckDriftYUpSpeed', 0.5, 60, '%.1f')
      __CPC.slider('Drift pitch downward', 'neckDriftPitchAngle', 0, 90, '%.1f deg')
      __CPC.reverseToggle('Reverse drift pitch', 'neckDriftPitchReverse')
      __CPC.slider('Drift pitch response', 'neckDriftPitchSpeed', 0.5, 60, '%.1f')
      __CPC.drawDriftForwardLightControls()
      __CPC.slider('Track banking roll', 'neckBankRollAngle', 0, 180, '%.1f deg')
      __CPC.reverseToggle('Reverse banking roll movement', 'neckBankRollReverse')
      __CPC.slider('Banking roll response', 'neckBankRollSpeed', 0.5, 30, '%.1f')

      __CPC.section('SWEEP MOTION ROTATION',
        'Mirror Glide yaw and roll. The sign follows the sweep direction, so left and right sweeps mirror each other.')
      __CPC.slider('Mirror Glide yaw angle', 'neckMirrorGlideYawAngle', 0, 20, '%.1f deg')
      __CPC.slider('Mirror Glide roll angle', 'neckMirrorGlideRollAngle', 0, 20, '%.1f deg')

    elseif __CPC.settings.neckPage == 4 then
      __CPC.section('HIGH-SPEED ANGLE WINDOW')
      __CPC.drawSectionPresets('neckSpeedWindow')
      __CPC.slider('Speed angles begin', 'neckSpeedAngleStartKmh', 0, 200, '%.0f km/h')
      if __CPC.settings.neckSpeedAngleFullKmh <= __CPC.settings.neckSpeedAngleStartKmh then
        __CPC.settings.neckSpeedAngleFullKmh = __CPC.settings.neckSpeedAngleStartKmh + 10
      end
      __CPC.slider('Speed angles reach full', 'neckSpeedAngleFullKmh',
        __CPC.settings.neckSpeedAngleStartKmh + 10, 400, '%.0f km/h')
      __CPC.slider('Speed yaw angle', 'neckSpeedYawAngle', -45, 45, '%+.1f deg')
      __CPC.reverseToggle('Reverse speed yaw movement', 'neckSpeedYawReverse')
      __CPC.slider('Speed yaw response', 'neckSpeedYawSpeed', 0.5, 30, '%.1f')
      __CPC.slider('Speed roll angle', 'neckSpeedRollAngle', -45, 45, '%+.1f deg')
      __CPC.reverseToggle('Reverse speed roll movement', 'neckSpeedRollReverse')
      __CPC.slider('Speed roll response', 'neckSpeedRollSpeed', 0.5, 30, '%.1f')

      __CPC.section('HIDDEN TRANSIENT NECK LAG')
      __CPC.drawSectionPresets('neckTransient')
      __CPC.slider('Full response at acceleration jerk', 'neckHiddenJerkAtFull', 1, 30, '%.1f G/s')
      __CPC.slider('Full response at yaw rate', 'neckHiddenYawRateAtFull', 0.2, 3.0, '%.1f rad/s')
      __CPC.slider('Hidden yaw angle', 'neckHiddenYawAngle', -20, 20, '%+.1f deg')
      __CPC.reverseToggle('Reverse hidden yaw movement', 'neckHiddenYawReverse')
      __CPC.slider('Hidden yaw response', 'neckHiddenYawSpeed', 0.5, 30, '%.1f')
      __CPC.slider('Hidden roll angle', 'neckHiddenRollAngle', -20, 20, '%+.1f deg')
      __CPC.reverseToggle('Reverse hidden roll movement', 'neckHiddenRollReverse')
      __CPC.slider('Hidden roll response', 'neckHiddenRollSpeed', 0.5, 30, '%.1f')

    elseif __CPC.settings.neckPage == 8 then
      __CPC.drawLateralLiftPage()
    elseif __CPC.settings.neckPage == 7 then
      __CPC.drawYawTwitchPage()
    elseif __CPC.settings.neckPage == 6 then
      __CPC.drawNeckUltraPage()
    else
      __CPC.section('NON-RECURSIVE ANGLE MIXES')
      __CPC.drawSectionPresets('neckAngleMix')
      __CPC.slider('Yaw into roll', 'neckMixYawToRoll', -2, 2, '%+.2f')
      __CPC.slider('Roll into yaw', 'neckMixRollToYaw', -2, 2, '%+.2f')
      __CPC.section('NON-RECURSIVE POSITION MIXES')
      __CPC.drawSectionPresets('neckPositionMix')
      __CPC.slider('X lateral into Z forward/back', 'neckMixXToZ', -2, 2, '%+.2f')
      __CPC.slider('Z forward/back into X lateral', 'neckMixZToX', -2, 2, '%+.2f')
      __CPC.slider('Y vertical into Z forward/back', 'neckMixYToZ', -2, 2, '%+.2f')
      __CPC.slider('Z forward/back into Y vertical', 'neckMixZToY', -2, 2, '%+.2f')

      __CPC.section('DIRECTION FOLLOWING')
      __CPC.drawSectionPresets('neckFollow')
      __CPC.toggle('Follow car sliding direction', 'neckSlideFollowing')
      __CPC.slider('Slide following amount', 'neckSlidingLookMult', 0, 1.5, '%.2f')
      __CPC.toggle('Follow track trajectory', 'neckTrackFollowing')
      __CPC.slider('Track following amount', 'neckTrackFollowingMult', 0, 1.5, '%.2f')
      __CPC.slider('Track look-ahead distance', 'neckLookaheadDistance', 5, 50, '%.0f m')
      __CPC.slider('Steering fallback amount', 'neckSteeringMult', 0, 2, '%.2f')
    end

    __CPC.section('NECKFX CONTROLS')
    if ui.button('STATIC HEAD') then __CPC.setStaticNeck() end
    ui.sameLine()
    if ui.button('RESET NECKFX') then __CPC.copyDefaultsWithPrefix('neck') end
  end

  function __CPC.drawSimpleSuitePanel()
    __CPC.section('SIMPLE SUITE',
      'A minimal setup for drivers who only want throttle FOV, one forward motion and four neck axes. Applying it clears every other camera channel.')
    if ui.button('APPLY SIMPLE SUITE', vec2(ui.availableSpaceX(), 32)) then
]====]