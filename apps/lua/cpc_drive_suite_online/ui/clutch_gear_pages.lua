return [====[
      [8] = 'Help: choose Big Panel for all settings or Compact for the essential controls while driving.'
    }
    ui.textWrapped(guide[__CPC.settings.uiPage] or '')
    ui.separator()
  end

  function __CPC.drawClutchPage()
    ui.textWrapped('Driving assists are removed in the online edition.')
  end
  __CPC.drawAutoGearPage = __CPC.drawClutchPage

  function __CPC.drawLinearChannel(channel)
    local keys = channel.keys
    local state = __CPC.linearState[channel.base]
    __CPC.section(channel.label .. ' - ' .. string.upper(channel.axis) .. ' AXIS',
      channel.hint)
    __CPC.drawLinearChannelPresets(channel)
    __CPC.toggle('Enable', keys.enabled)
    ui.sameLine()
    ui.textColored(string.format('%+0.2f mm live', state.value * 1000),
      math.abs(state.value) > 0.00005 and __CPC.Theme.COLOR_ACTIVE or __CPC.Theme.COLOR_MUTED)
    __CPC.slider('Movement amount', keys.distance, -channel.distRange, channel.distRange, '%+.4f m',
      'Sets how far this effect can move the camera.')
    __CPC.reverseToggle('Reverse direction', keys.reverse)
    local atFullFormat = (channel.atFullMax > 20 and '%.0f ' or '%.3f ') .. channel.unit
    __CPC.slider('Reaches full at', keys.atFull, channel.atFullMin, channel.atFullMax,
      atFullFormat)
    __CPC.slider('How the effect builds', keys.curve, 0.20, 4.0, '%.2f',
      'Lower values start the movement sooner. Higher values hold it back until the input is stronger.')
    __CPC.slider('Move-in speed', keys.speed, 0.1, 60, '%.1f',
      'Sets how quickly this effect begins.')
    __CPC.slider('Return speed', keys.releaseSpeed, 0, 60, '%.1f',
      'Sets how quickly this effect returns to rest. Zero uses the move-in speed.')
    if channel.oscillator then
      if channel.frequency then
        __CPC.slider('Frequency per 1000 rpm', keys.frequency, 0.1, 20, '%.2f Hz')
      else
        __CPC.slider('Vibration frequency', keys.frequency, 0.5, 60, '%.1f Hz')
      end
    end
    __CPC.slider('Maximum movement (zero is unlimited)', keys.limit, 0, channel.distRange * 2, '%.4f m',
      'Limits the movement from this effect. Zero leaves it unlimited.')
    __CPC.slider('Start effect at speed', keys.gateStart, 0, 300, '%.0f km/h',
      'This effect begins to fade in at this road speed.')
    __CPC.slider('Full effect at speed', keys.gateFull, 1, 400, '%.0f km/h',
      'This effect reaches full strength at this road speed.')
    __CPC.slider('Speed build-up', keys.gateCurve, 0.20, 4.0, '%.2f',
      'Lower values build the effect sooner; higher values delay it to faster speeds.')
    if __CPC.settings[keys.fovMix] ~= nil then
      __CPC.slider('Into FOV', keys.fovMix, -20, 20, '%+.2f deg')
      __CPC.slider('FOV source limit', keys.fovLimit, 0, 20, '%.1f deg')
    end
    ui.text(string.format('Shaped input %+.0f%%   target %+0.2f mm',
      state.norm * 100, state.target * 1000))
  end
]====]
