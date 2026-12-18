-- ============================================================
-- ENGINE SOUND LAB v1.0.0
-- XHOMAS
-- Live engine sound editor for Assetto Corsa (CSP Lua app)
--
-- Tabs:
--   Engine        volume, pitch, RPM and throttle mapping, rev
--                 preview, fade distance, position, cockpit mix
--   Effects       FMOD DSP chain per sound: filters, EQ,
--                 distortion, limiter, echo, reverb and more
--   Other sounds  volume and pitch of every other car sound
--   Parameters    live FMOD parameters, overrides, custom curves
--   Swap          play sounds from any other installed car
--   Profile       per-car autosave, presets, INI export, reset
--
-- Uses CSP's ac.CarAudioTweak on the player's car. Nothing in
-- the car folder is written; profiles, presets and exports live
-- in Documents\Assetto Corsa\cfg\extension\state\lua\app\...
-- ============================================================

local D = require('esl_defs')
local C = require('esl_core')
local T = ac.CarAudioTweak

local EMPTY = {}

local COLOR_DIM = rgbm(1, 1, 1, 0.55)
local COLOR_WARN = rgbm(1, 0.75, 0.3, 1)
local COLOR_ERR = rgbm(1, 0.38, 0.38, 1)
local COLOR_OK = rgbm(0.45, 1, 0.55, 1)
local COLOR_ACCENT = rgbm(0.4, 0.78, 1, 1)
local COLOR_GRID = rgbm(1, 1, 1, 0.12)
local COLOR_CURVE = rgbm(0.4, 0.78, 1, 1)
local COLOR_MARK = rgbm(1, 0.75, 0.3, 1)

local S = {
  engineSel = 'engine_ext',
  fxTarget = 'engine_both',
  paramSlot = 'engine_ext',
  curveParam = nil,
  customParam = '',
  extraParams = {},
  carFilter = '',
  assignSlot = 'auto',
  presetName = '',
  showIni = false,
  iniText = nil,
  confirmReset = -100,
  confirmDelete = -100,
}

-- ------------------------------------------------------------
-- UI helpers
-- ------------------------------------------------------------

local function trim(s)
  return (s or ''):match('^%s*(.-)%s*$')
end

local function section(title)
  ui.offsetCursorY(6)
  ui.textColored(title, COLOR_ACCENT)
  ui.separator()
end

local function hint(text)
  ui.pushStyleColor(ui.StyleColor.Text, COLOR_DIM)
  ui.textWrapped(text)
  ui.popStyleColor()
end

local function tooltip(text)
  if ui.itemHovered() then ui.setTooltip(text) end
end

-- Full-width slider; right-click puts it back to `default`.
local function slider(id, value, min, max, fmt, power, default)
  ui.setNextItemWidth(ui.availableSpaceX())
  local v, changed = ui.slider(id, value, min, max, fmt, power)
  if default ~= nil and ui.itemClicked(ui.MouseButton.Right, true) then
    v, changed = default, true
  end
  return v, changed
end

local function sliderW(id, width, value, min, max, fmt, power, default)
  ui.setNextItemWidth(width)
  local v, changed = ui.slider(id, value, min, max, fmt, power)
  if default ~= nil and ui.itemClicked(ui.MouseButton.Right, true) then
    v, changed = default, true
  end
  return v, changed
end

local function engineKeys()
  if C.settings.link then return D.ENGINE_KEYS end
  return { S.engineSel }
end

local function eachEdit(keys, fn)
  for _, k in ipairs(keys) do fn(C.edit(k), k) end
  C.touch()
end

local function ensureFx(cfg, name)
  cfg.dsp = cfg.dsp or {}
  local x = cfg.dsp[name]
  if not x then
    x = { on = true, p = {}, mix = 1 }
    cfg.dsp[name] = x
  end
  x.p = x.p or {}
  return x
end

local function rpmLimit()
  local car = ac.getCar(0)
  if car and car.rpmLimiter and car.rpmLimiter > 0 then return car.rpmLimiter end
  return 8000
end

local function paramRange(name, v)
  v = math.abs(v or 0)
  if name == 'rpms' or name == 'rpm' then return 0, math.max(10000, rpmLimit() * 1.3) end
  if name == 'throttle' or name == 'load' or name == 'brake' or name == 'clutch' then return 0, 1 end
  if name == 'boost' or name == 'turbo' then return 0, math.max(2, v * 1.5) end
  if name == 'gear' then return -1, 10 end
  if name:find('speed', 1, true) or name == 'kmh' or name == 'velocity' then return 0, 400 end
  return 0, math.max(1, v * 2)
end

-- The raw value AC would feed into a parameter, when the app can read it.
local function liveInput(name)
  local car = ac.getCar(0)
  if not car then return nil end
  if name == 'rpms' or name == 'rpm' then return car.rpm end
  if name == 'throttle' then return car.gas end
  if name == 'boost' or name == 'turbo' then return car.turboBoost end
  if name == 'gear' then return car.gear end
  if name == 'speed' or name == 'kmh' then return car.speedKmh end
  return nil
end

local function slotMenu(id, current, includeBoth, onlyPresent)
  local function label(k)
    if k == 'engine_both' then return 'Engine (exterior + interior)' end
    local s = D.SLOT_BY_KEY[k]
    return s and s.name or k
  end
  local picked = current
  ui.setNextItemWidth(ui.availableSpaceX())
  ui.combo(id, label(current), ui.ComboFlags.None, function()
    if includeBoth and ui.selectable(label('engine_both'), current == 'engine_both') then picked = 'engine_both' end
    for _, s in ipairs(D.SLOTS) do
      if not onlyPresent or C.present(s.key) then
        if ui.selectable(s.name, current == s.key) then picked = s.key end
      end
    end
  end)
  return picked
end

local function gearText(g)
  if g == nil then return '-' end
  if g < 0 then return 'R' end
  if g == 0 then return 'N' end
  return tostring(g)
end

-- ------------------------------------------------------------
-- Header
-- ------------------------------------------------------------

local function drawHeader()
  local car = ac.getCar(0)
  ui.header(C.carName ~= '' and C.carName or 'Engine Sound Lab')

  local statusColor = C.ready and COLOR_OK or COLOR_WARN
  ui.textColored(C.status, statusColor)
  if C.dirty then
    ui.sameLine()
    ui.textColored(C.blockAutosave and '  unsaved (autosave paused)' or (C.settings.autoSave and '  saving...' or '  unsaved'), COLOR_DIM)
  end

  if car then
    local lim = rpmLimit()
    local frac = C.clamp(car.rpm / lim, 0, 1)
    ui.progressBar(frac, vec2(ui.availableSpaceX(), 16), string.format('%.0f / %.0f rpm', car.rpm, lim))
    ui.textColored(string.format('Throttle %3.0f%%   Boost %.2f   Gear %s   %.0f km/h',
      car.gas * 100, car.turboBoost or 0, gearText(car.gear), car.speedKmh), COLOR_DIM)
  end

  if C.preview.on then
    ui.textColored(string.format('Rev preview on: %.0f rpm, %.0f%% throttle', C.preview.rpm, C.preview.throttle * 100), COLOR_WARN)
  end
  if C.note ~= '' and C.time - C.noteTime < 6 then
    ui.textColored(C.note, COLOR_ACCENT)
  end
  -- keep every distinct error so it can still be copied after it changes
  S.errLog = S.errLog or {}
  if C.err ~= '' and S.errLog[#S.errLog] ~= C.err then
    S.errLog[#S.errLog + 1] = C.err
    if #S.errLog > 20 then table.remove(S.errLog, 1) end
  end
  if C.err ~= '' then
    ui.pushStyleColor(ui.StyleColor.Text, COLOR_ERR)
    ui.textWrapped('Last error: ' .. C.err)
    ui.popStyleColor()
    if ui.smallButton('Copy error##err') then
      ac.setClipboardText(C.err)
      C.info('Error copied to the clipboard.')
    end
    ui.sameLine(0, 6)
    if ui.smallButton('Copy all##err') then
      ac.setClipboardText(table.concat(S.errLog, '\n\n'))
      C.info('All ' .. #S.errLog .. ' errors copied.')
    end
    ui.sameLine(0, 6)
    if ui.smallButton('Clear##err') then C.err = ''; S.errLog = {} end
  end
end

-- ------------------------------------------------------------
-- Engine tab
-- ------------------------------------------------------------

local function drawEngineTab()
  if not C.present('engine_ext') and not C.present('engine_int') then
    hint('This car has no engine sound events to edit.')
    return
  end

  if ui.checkbox('Edit exterior and interior together', C.settings.link) then
    C.settings.link = not C.settings.link
  end
  tooltip('When on, every change on this tab goes to both the exterior and the interior engine sound.')
  if not C.settings.link then
    if ui.radioButton('Exterior', S.engineSel == 'engine_ext') then S.engineSel = 'engine_ext' end
    ui.sameLine(0, 16)
    if ui.radioButton('Interior', S.engineSel == 'engine_int') then S.engineSel = 'engine_int' end
  end

  local keys = engineKeys()
  local c = C.cfg(keys[1])

  -- Level
  section('Level')
  local v, ch = slider('##vol', c.volume or 1, 0, 4, 'Volume  x%.2f', nil, 1)
  if ch then
    eachEdit(keys, function(e) e.volume = v end)
    for _, k in ipairs(keys) do C.applyLevel(k) end
  end
  local p, chp = slider('##pitch', c.pitch or 1, 0.5, 2, 'Pitch  x%.3f', nil, 1)
  if chp then
    eachEdit(keys, function(e) e.pitch = p end)
    for _, k in ipairs(keys) do C.applyLevel(k) end
  end
  do
    local parts = {}
    for _, k in ipairs(D.ENGINE_KEYS) do
      if C.present(k) then
        local o, ck = C.orig[k], C.cfg(k)
        parts[#parts + 1] = string.format('%s %.2f / pitch %.2f (car %.2f / %.2f)',
          k == 'engine_ext' and 'ext' or 'int', o.volume * (ck.volume or 1), o.pitch * (ck.pitch or 1), o.volume, o.pitch)
      end
    end
    hint('Final: ' .. table.concat(parts, ',  ') .. '. Right-click any slider to reset it.')
  end

  -- RPM mapping
  section('RPM mapping')
  local customRpm = c.luts and c.luts.rpms
  if customRpm then
    ui.textColored('A custom "rpms" curve from the Parameters tab is active and wins over these sliders.', COLOR_WARN)
  end
  local sh = c.shape or EMPTY
  local sc, ch1 = slider('##rpmScale', sh.rpmScale or 1, 0.5, 1.5, 'RPM scale  x%.3f', nil, 1)
  local off, ch2 = slider('##rpmOff', sh.rpmOffset or 0, -3000, 3000, 'RPM offset  %+.0f rpm', nil, 0)
  if ch1 or ch2 then
    eachEdit(keys, function(e)
      e.shape = e.shape or {}
      if ch1 then e.shape.rpmScale = sc end
      if ch2 then e.shape.rpmOffset = off end
    end)
    for _, k in ipairs(keys) do C.queueTransforms(k) end
  end
  local lim = rpmLimit()
  hint(string.format('The sound plays as if the engine were at real RPM x scale + offset. At %.0f rpm it now sounds like %.0f rpm. Lower it if the sound hits its top too early, raise it for a busier note.',
    lim, math.max(0, lim * (sh.rpmScale or 1) + (sh.rpmOffset or 0))))

  -- Throttle response
  section('Throttle response')
  local tg, cg = slider('##thrGain', sh.thrGain or 1, 0.25, 3, 'Throttle gain  x%.2f', nil, 1)
  local tc, cc = slider('##thrCurve', sh.thrCurve or 1, 0.3, 3, 'Curve  %.2f  (below 1 = on-load sooner)', nil, 1)
  local tm, cm = slider('##thrMin', (sh.thrMin or 0) * 100, 0, 100, 'Minimum load  %.0f%%', nil, 0)
  if cg or cc or cm then
    eachEdit(keys, function(e)
      e.shape = e.shape or {}
      if cg then e.shape.thrGain = tg end
      if cc then e.shape.thrCurve = tc end
      if cm then e.shape.thrMin = tm / 100 end
    end)
    for _, k in ipairs(keys) do C.queueTransforms(k) end
  end
  hint('Changes how hard the sound thinks you are pushing. A minimum load keeps the on-throttle sound even when you lift.')

  -- Rev preview
  section('Rev preview (parked)')
  if ui.checkbox('Hold the engine sound at these values', C.preview.on) then
    C.setPreview(not C.preview.on)
  end
  local pr, chr = slider('##prevRpm', C.preview.rpm, 0, math.max(10000, lim * 1.15), 'RPM  %.0f', nil, 3000)
  if chr then
    C.preview.rpm = pr
    if C.preview.on then for _, k in ipairs(D.ENGINE_KEYS) do C.setOverride(k, 'rpms', pr) end end
  end
  local pt, cht = slider('##prevThr', C.preview.throttle * 100, 0, 100, 'Throttle  %.0f%%', nil, 40)
  if cht then
    C.preview.throttle = pt / 100
    if C.preview.on then for _, k in ipairs(D.ENGINE_KEYS) do C.setOverride(k, 'throttle', pt / 100) end end
  end
  hint('Lets you hear every change without driving. It releases by itself as soon as the car moves.')

  -- Fade distance
  section('Fade distance (exterior)')
  if C.present('engine_ext') then
    local ce, oe = C.cfg('engine_ext'), C.orig.engine_ext
    local custom = ce.distMin ~= nil or ce.distMax ~= nil
    if ui.checkbox('Custom fade distance', custom) then
      local e = C.edit('engine_ext')
      if custom then
        e.distMin, e.distMax = nil, nil
      else
        e.distMin = (not C.isnan(oe.distMin) and oe.distMin > 0) and oe.distMin or 5
        e.distMax = (not C.isnan(oe.distMax) and oe.distMax > 0) and oe.distMax or 250
      end
      C.applyDistance('engine_ext')
      C.touch()
    end
    if custom then
      local dmin, c1 = slider('##dmin', ce.distMin or 5, 0, 100, 'Full volume up to  %.1f m', 2, 5)
      local dmax, c2 = slider('##dmax', ce.distMax or 250, 10, 3000, 'Fades out by  %.0f m', 2, 250)
      if c1 or c2 then
        local e = C.edit('engine_ext')
        if c1 then e.distMin = dmin end
        if c2 then e.distMax = math.max(dmax, (e.distMin or 0) + 1) end
        C.applyDistance('engine_ext')
        C.touch()
      end
    else
      local function d(x) return (C.isnan(x) or x < 0) and 'sound default' or string.format('%.0f m', x) end
      hint('Using the sound\'s own distances: ' .. d(oe.distMin) .. ' to ' .. d(oe.distMax) .. '. Mostly matters for replays, chase cameras and other drivers hearing you online.')
    end
  end

  -- Position
  section('Sound position')
  local pos = c.pos
  if ui.checkbox('Move the engine sound', pos ~= nil) then
    if pos then
      eachEdit(keys, function(e) e.pos = nil end)
      C.info('The sound position goes back to stock when the session restarts.')
    else
      eachEdit(keys, function(e) e.pos = { 0, 0.5, 1.5 } end)
      for _, k in ipairs(keys) do C.applyPosition(k) end
    end
  end
  if pos then
    local labels = { 'Sideways  %+.2f m', 'Height  %+.2f m', 'Back / front  %+.2f m' }
    local ranges = { { -2, 2, 0 }, { -1, 3, 0.5 }, { -4, 4, 1.5 } }
    for i = 1, 3 do
      local r = ranges[i]
      local nv, cv = slider('##pos' .. i, pos[i] or r[3], r[1], r[2], labels[i], nil, r[3])
      if cv then
        eachEdit(keys, function(e)
          e.pos = e.pos or { 0, 0.5, 1.5 }
          e.pos[i] = nv
        end)
        for _, k in ipairs(keys) do C.applyPosition(k) end
      end
    end
    hint('Relative to the centre of the car, front is positive. Try the rear axle (negative) for a rear-engined feel, or move it up front for an intake-heavy cockpit. Turning this off takes effect after a session restart.')
  end

  -- Interior mix
  section('Cockpit')
  local mix = C.profile.extMix
  if ui.checkbox('Mix the exterior sound into cockpit views (windows down)', mix ~= nil) then
    C.profile.extMix = (mix == nil) and 0.5 or nil
    C.applyExtMix()
    C.touch()
  end
  if mix ~= nil then
    local mv, chm = slider('##extMix', mix * 100, 0, 100, 'Exterior mix  %.0f%%', nil, 50)
    if chm then
      C.profile.extMix = mv / 100
      C.applyExtMix()
      C.touch()
    end
  end

  ui.offsetCursorY(8)
  if ui.button('Reset engine sound to stock') then
    if C.preview.on then C.setPreview(false) end
    for _, k in ipairs(D.ENGINE_KEYS) do C.resetSlot(k) end
    C.touch()
  end
  tooltip('Volume, pitch, mapping, effects, curves, distance and swaps of both engine sounds.')
end

-- ------------------------------------------------------------
-- Effects tab
-- ------------------------------------------------------------

local function drawEffectsTab()
  hint('Effects run on the sound itself, in the game\'s audio engine. Hover a name for what it does, right-click a slider to reset it.')
  ui.offsetCursorY(4)

  S.fxTarget = slotMenu('##fxTarget', S.fxTarget, true, true)
  local keys = {}
  local wanted = S.fxTarget == 'engine_both' and D.ENGINE_KEYS or { S.fxTarget }
  for _, k in ipairs(wanted) do if C.present(k) then keys[#keys + 1] = k end end
  if #keys == 0 then
    hint('That sound is not used by this car.')
    return
  end

  local c = C.cfg(keys[1])
  local active = 0
  if c.dsp then for _, e in pairs(c.dsp) do if e.on then active = active + 1 end end end
  ui.text(string.format('%d effect%s on', active, active == 1 and '' or 's'))
  if active > 0 then
    ui.sameLine()
    if ui.smallButton('Remove all') then
      eachEdit(keys, function(e) if e.dsp then for _, x in pairs(e.dsp) do x.on = false end end end)
      for _, k in ipairs(keys) do C.applyAllDsp(k) end
    end
  end
  ui.separator()

  for _, def in ipairs(D.DSP) do
    ui.pushID(def.name)
    local e = (c.dsp or EMPTY)[def.name]
    local on = e ~= nil and e.on == true
    if ui.checkbox(def.label, on) then
      eachEdit(keys, function(cfg) ensureFx(cfg, def.name).on = not on end)
      for _, k in ipairs(keys) do C.applyDspEffect(k, def.name) end
    end
    tooltip(def.hint)
    if on then
      ui.indent(18)
      for _, p in ipairs(def.params) do
        local v, ch = slider('##p' .. p.i, C.dspValue(e, p), p.min, p.max, p.label .. '  ' .. p.fmt, p.power, p.def)
        if ch then
          eachEdit(keys, function(cfg) ensureFx(cfg, def.name).p['p' .. p.i] = v end)
          for _, k in ipairs(keys) do C.applyDspParam(k, def.name, p.i, v) end
        end
      end
      local m, chm = slider('##mix', (e.mix or 1) * 100, 0, 100, 'Mix (wet)  %.0f%%', nil, 100)
      if chm then
        eachEdit(keys, function(cfg) ensureFx(cfg, def.name).mix = m / 100 end)
        for _, k in ipairs(keys) do C.applyDspMix(k, def.name) end
      end
      if ui.smallButton('Defaults') then
        eachEdit(keys, function(cfg)
          local x = ensureFx(cfg, def.name)
          x.p = {}
          x.mix = 1
        end)
        for _, k in ipairs(keys) do C.applyDspEffect(k, def.name) end
      end
      ui.unindent(18)
      ui.offsetCursorY(4)
    end
    ui.popID()
  end
end

-- ------------------------------------------------------------
-- Other sounds tab
-- ------------------------------------------------------------

local function drawOtherTab()
  hint('Volume and pitch for everything else the car plays. Effects and curves for these are on the Effects and Parameters tabs.')
  ui.offsetCursorY(4)
  for _, s in ipairs(D.SLOTS) do
    if not s.engine then
      ui.pushID(s.key)
      if not C.present(s.key) then
        ui.textDisabled(s.name .. ': not used by this car')
      else
        local c = C.cfg(s.key)
        ui.text(s.name)
        local tags = {}
        if c.swap then tags[#tags + 1] = 'swapped' end
        if c.dsp then for _, e in pairs(c.dsp) do if e.on then tags[#tags + 1] = 'effects'; break end end end
        if c.luts and next(c.luts) then tags[#tags + 1] = 'curve' end
        if #tags > 0 then
          ui.sameLine()
          ui.textColored('  ' .. table.concat(tags, ', '), COLOR_ACCENT)
        end
        local w = (ui.availableSpaceX() - 8) / 2
        local v, ch = sliderW('##v', w, c.volume or 1, 0, 4, 'Volume  x%.2f', nil, 1)
        if ch then
          C.edit(s.key).volume = v
          C.applyLevel(s.key)
          C.touch()
        end
        ui.sameLine(0, 8)
        local p, chp = sliderW('##p', ui.availableSpaceX(), c.pitch or 1, 0.5, 2, 'Pitch  x%.3f', nil, 1)
        if chp then
          C.edit(s.key).pitch = p
          C.applyLevel(s.key)
          C.touch()
        end
      end
      ui.popID()
    end
  end
  ui.offsetCursorY(8)
  if ui.button('Reset all other sounds') then
    for _, s in ipairs(D.SLOTS) do
      if not s.engine then C.resetSlot(s.key) end
    end
    C.touch()
  end
end

-- ------------------------------------------------------------
-- Parameters tab
-- ------------------------------------------------------------

local function drawCurve(points, lo, hi, ylo, yhi, marker)
  local w = ui.availableSpaceX()
  local h = 120
  local p0 = ui.getCursor()
  local p1 = p0 + vec2(w, h)
  ui.drawRectFilled(p0, p1, rgbm(0, 0, 0, 0.3))
  for i = 1, 3 do
    local x = p0.x + w * i / 4
    local y = p0.y + h * i / 4
    ui.drawSimpleLine(vec2(x, p0.y), vec2(x, p1.y), COLOR_GRID)
    ui.drawSimpleLine(vec2(p0.x, y), vec2(p1.x, y), COLOR_GRID)
  end
  local function map(px, py)
    local tx = (px - lo) / math.max(1e-9, hi - lo)
    local ty = (py - ylo) / math.max(1e-9, yhi - ylo)
    return vec2(p0.x + C.clamp(tx, 0, 1) * w, p1.y - C.clamp(ty, 0, 1) * h)
  end
  -- Identity line for reference.
  ui.drawLine(map(lo, lo), map(hi, hi), rgbm(1, 1, 1, 0.2), 1)
  local pts = C.sortedPoints(points)
  for i = 2, #pts do
    ui.drawLine(map(pts[i - 1][1], pts[i - 1][2]), map(pts[i][1], pts[i][2]), COLOR_CURVE, 2)
  end
  for i = 1, #pts do
    ui.drawCircleFilled(map(pts[i][1], pts[i][2]), 3, COLOR_CURVE, 12)
  end
  if marker then
    local x = map(marker, 0).x
    ui.drawSimpleLine(vec2(x, p0.y), vec2(x, p1.y), COLOR_MARK, 1)
  end
  ui.dummy(vec2(w, h))
end

local function evalPoints(points, x)
  local pts = C.sortedPoints(points)
  if #pts == 0 then return x end
  if x <= pts[1][1] then return pts[1][2] end
  for i = 2, #pts do
    if x <= pts[i][1] then
      local a, b = pts[i - 1], pts[i]
      local t = (x - a[1]) / math.max(1e-9, b[1] - a[1])
      return a[2] + (b[2] - a[2]) * t
    end
  end
  return pts[#pts][2]
end

local function drawParamsTab()
  hint('Every FMOD event has inputs that AC feeds each frame (rpms, throttle and so on). See them live, pin them to a value, or reshape how AC\'s value maps onto the sound.')
  ui.offsetCursorY(4)

  S.paramSlot = slotMenu('##paramSlot', S.paramSlot, false, true)
  local key = S.paramSlot
  local s = D.SLOT_BY_KEY[key]
  if not s or not C.present(key) then
    hint('That sound is not used by this car.')
    return
  end
  local id = s.ids[1]

  -- Discover parameters.
  local found, seen = {}, {}
  local function probe(name)
    if seen[name] then return end
    seen[name] = true
    local ok, v = pcall(T.getParameter, id, name)
    if ok and not C.isnan(v) then found[#found + 1] = { name = name, value = v } end
  end
  for _, n in ipairs(D.PROBE_PARAMS) do probe(n) end
  for _, n in ipairs(S.extraParams) do probe(n) end

  section('Live parameters')
  if #found == 0 then
    hint('None of the usual names exist on this event. If you know a parameter name from the soundbank, add it below.')
  end
  for _, f in ipairs(found) do
    ui.pushID(f.name)
    local ov = C.getOverride(key, f.name)
    ui.text(f.name)
    ui.sameLine(140)
    ui.textColored(string.format('%.3f', f.value), ov ~= nil and COLOR_WARN or COLOR_DIM)
    ui.sameLine(240)
    if ui.checkbox('Pin', ov ~= nil) then
      if ov ~= nil then C.setOverride(key, f.name, nil) else C.setOverride(key, f.name, f.value) end
    end
    tooltip('Hold this parameter at a fixed value instead of what AC sends. Not saved: pins are cleared when the session ends.')
    if ov ~= nil then
      local lo, hi = paramRange(f.name, ov)
      local nv, ch = slider('##ov', ov, lo, math.max(hi, ov), f.name .. '  %.3f')
      if ch then C.setOverride(key, f.name, nv) end
    end
    ui.popID()
  end

  ui.offsetCursorY(4)
  ui.setNextItemWidth(ui.availableSpaceX() - 90)
  S.customParam = ui.inputText('##customParam', S.customParam)
  ui.sameLine(0, 6)
  if ui.button('Add name', vec2(ui.availableSpaceX(), 0)) then
    local n = trim(S.customParam)
    if n ~= '' then
      S.extraParams[#S.extraParams + 1] = n
      S.customParam = ''
    end
  end
  tooltip('Type an FMOD parameter name to look for on this event.')

  -- Curves
  section('Response curve')
  local c = C.cfg(key)
  local names, nseen = {}, {}
  for _, f in ipairs(found) do if not nseen[f.name] then nseen[f.name] = true; names[#names + 1] = f.name end end
  if c.luts then for n in pairs(c.luts) do if not nseen[n] then nseen[n] = true; names[#names + 1] = n end end end
  if #names == 0 then
    hint('No parameters to shape on this event.')
    return
  end
  if not S.curveParam or not nseen[S.curveParam] then S.curveParam = names[1] end

  ui.setNextItemWidth(ui.availableSpaceX())
  ui.combo('##curveParam', S.curveParam, ui.ComboFlags.None, function()
    for _, n in ipairs(names) do
      local label = n
      if c.luts and c.luts[n] then label = n .. '  (custom curve)' end
      if ui.selectable(label, S.curveParam == n) then S.curveParam = n end
    end
  end)
  local param = S.curveParam
  local liveV
  for _, f in ipairs(found) do if f.name == param then liveV = f.value end end
  local pts = c.luts and c.luts[param]

  if not pts then
    local active, kind = C.activePoints(key, param)
    local cp = C.configPoints(s, param)
    if kind == 'shape' then
      hint('Shaped by the RPM / throttle sliders on the Engine tab right now.')
    elseif cp then
      hint('The car\'s config already maps this parameter. A custom curve replaces it while the app runs.')
    else
      hint('AC\'s value reaches the sound unchanged.')
    end
    if active or cp then
      local lo, hi = paramRange(param, liveV)
      for _, q in ipairs(active or cp) do hi = math.max(hi, q[1], q[2]) end
      drawCurve(active or cp, lo, hi, lo, hi, liveInput(param))
    end
    if ui.button('Create a custom curve') then
      local start = active or cp
      if not start then
        local lo, hi = paramRange(param, liveV)
        start = { { lo, lo }, { hi, hi } }
      end
      local e = C.edit(key)
      e.luts = e.luts or {}
      e.luts[param] = C.sortedPoints(start)
      C.queueTransforms(key)
      C.touch()
    end
    return
  end

  local lo, hi = paramRange(param, liveV)
  for _, q in ipairs(pts) do hi = math.max(hi, q[1], q[2]) end
  local mk = liveInput(param)
  drawCurve(pts, lo, hi, lo, hi, mk)
  if mk then
    hint(string.format('Orange line: AC now sends %.3f, the sound gets %.3f.', mk, evalPoints(pts, mk)))
  end

  local changed = false
  local removeAt = nil
  local needSort = false
  local w = (ui.availableSpaceX() - 44) / 2
  for i, q in ipairs(pts) do
    ui.pushID(i)
    local x, cx = sliderW('##x', w, q[1], lo, hi, 'in  %.3f')
    if cx then q[1] = x; changed = true end
    if ui.itemDeactivatedAfterEdit() then needSort = true end
    ui.sameLine(0, 4)
    local y, cy = sliderW('##y', w, q[2], lo, hi, 'out  %.3f')
    if cy then q[2] = y; changed = true end
    ui.sameLine(0, 4)
    if ui.button('X', vec2(32, 0)) and #pts > 2 then removeAt = i end
    tooltip('Remove this point')
    ui.popID()
  end
  if removeAt then
    table.remove(pts, removeAt)
    changed = true
  end
  if needSort then
    table.sort(pts, function(a, b) return a[1] < b[1] end)
  end

  if ui.button('Add point') then
    local sorted = C.sortedPoints(pts)
    local bi, gap = 1, -1
    for i = 2, #sorted do
      local g = sorted[i][1] - sorted[i - 1][1]
      if g > gap then gap, bi = g, i end
    end
    local a, b = sorted[bi - 1] or sorted[1], sorted[bi]
    pts[#pts + 1] = { (a[1] + b[1]) / 2, (a[2] + b[2]) / 2 }
    table.sort(pts, function(m, n) return m[1] < n[1] end)
    changed = true
  end
  ui.sameLine()
  if ui.button('Straight line') then
    local sorted = C.sortedPoints(pts)
    local x0, x1 = sorted[1][1], sorted[#sorted][1]
    for i = #pts, 1, -1 do pts[i] = nil end
    pts[1] = { x0, x0 }
    pts[2] = { x1, x1 }
    changed = true
  end
  tooltip('Output equals input: same as having no curve.')
  ui.sameLine()
  if ui.button('Remove curve') then
    local e = C.edit(key)
    e.luts[param] = nil
    if next(e.luts) == nil then e.luts = nil end
    C.queueTransforms(key)
    C.touch()
    return
  end
  hint('Ctrl+click a slider to type a number. Points are sorted by input when applied.')

  if changed then
    C.queueTransforms(key)
    C.touch()
  end
end

-- ------------------------------------------------------------
-- Swap tab
-- ------------------------------------------------------------

local function swapKeys(keys)
  local donor = C.donor
  local done, failed, missing = 0, 0, 0
  for _, k in ipairs(keys) do
    local s = D.SLOT_BY_KEY[k]
    local ek = s.fmod and donor.byShort[s.fmod]
    if not C.present(k) then
      -- this car does not play that sound at all
    elseif not ek then
      missing = missing + 1
    else
      local st = C.setSwap(k, donor.id, ek)
      if st and st.ok then done = done + 1 else failed = failed + 1 end
    end
  end
  local msg = string.format('Swapped %d sound%s from %s.', done, done == 1 and '' or 's', donor.name)
  if failed > 0 then msg = msg .. string.format(' %d failed (see above).', failed) end
  if missing > 0 then msg = msg .. string.format(' %d not in that car.', missing) end
  C.info(msg)
end

local function drawSwapTab()
  hint('Play another installed car\'s sounds on this car. The other car\'s soundbank is loaded into the game for this session. Swaps are saved in this car\'s profile and come back next time.')

  section('Swapped now')
  local any = false
  for _, s in ipairs(D.SLOTS) do
    local c, st = C.cfg(s.key), C.swapState[s.key]
    if c.swap or st then
      any = true
      ui.pushID(s.key)
      ui.text(s.name)
      ui.sameLine()
      if ui.smallButton('Restore') then C.clearSwap(s.key) end
      ui.textColored('   ' .. tostring(c.swap or (st and st.key) or ''), COLOR_DIM)
      if st and st.ok then
        ui.textColored('   playing', COLOR_OK)
      elseif st then
        ui.textColored('   failed: ' .. tostring(st.msg), COLOR_ERR)
      end
      ui.popID()
    end
  end
  if not any then
    hint('Nothing swapped: the car plays its own sounds.')
  else
    if ui.button('Restore all') then
      for _, s in ipairs(D.SLOTS) do
        if C.cfg(s.key).swap or C.swapState[s.key] then C.clearSwap(s.key) end
      end
    end
  end

  section('Take sounds from another car')
  if not C.cars then
    if ui.button('Find installed cars') then C.scanCars() end
    hint('Lists every car in content\\cars that has its own soundbank.')
    return
  end

  ui.setNextItemWidth(ui.availableSpaceX() - 70)
  S.carFilter = ui.inputText('##carFilter', S.carFilter)
  ui.sameLine(0, 6)
  if ui.button('Rescan', vec2(ui.availableSpaceX(), 0)) then C.scanCars() end
  tooltip('Type to filter by name or folder.')

  local filter = trim(S.carFilter):lower()
  ui.childWindow('##cars', vec2(ui.availableSpaceX(), 150), true, function()
    local shown = 0
    for _, car in ipairs(C.cars) do
      if filter == '' or car.search:find(filter, 1, true) then
        shown = shown + 1
        if ui.selectable(car.name .. '##' .. car.id, C.donor ~= nil and C.donor.id == car.id) then
          C.selectDonor(car.id)
        end
        tooltip(car.id)
      end
    end
    if shown == 0 then ui.textDisabled('No match.') end
  end)
  ui.textColored(string.format('%d cars with a soundbank', #C.cars), COLOR_DIM)

  local donor = C.donor
  if not donor then return end

  section('From: ' .. donor.name)
  ui.textColored(donor.id, COLOR_DIM)
  if not donor.bank then
    ui.textColored('No .bank file next to its GUIDs.txt, so it cannot be loaded.', COLOR_ERR)
    return
  end
  if donor.id == C.carId then
    hint('That is this car: use these buttons to put its own sounds back in any slot.')
  end

  local w3 = (ui.availableSpaceX() - 12) / 3
  if ui.button('Engine', vec2(w3, 0)) then swapKeys(D.ENGINE_KEYS) end
  tooltip('Exterior and interior engine sound.')
  ui.sameLine(0, 6)
  if ui.button('Engine + extras', vec2(w3, 0)) then
    swapKeys({ 'engine_ext', 'engine_int', 'turbo', 'limiter', 'backfire_ext', 'backfire_int', 'transmission' })
  end
  tooltip('Engine, turbo, limiter, backfire and transmission whine.')
  ui.sameLine(0, 6)
  if ui.button('Everything', vec2(ui.availableSpaceX(), 0)) then
    local keys = {}
    for _, s in ipairs(D.SLOTS) do if s.fmod then keys[#keys + 1] = s.key end end
    swapKeys(keys)
  end
  tooltip('Every sound this app can swap that the other car has.')
  hint('Loading a soundbank can freeze the game for a second the first time.')

  ui.offsetCursorY(4)
  ui.text('Or click one of its sounds to put it into:')
  local assignLabel = S.assignSlot == 'auto' and 'The matching slot (same name)' or D.SLOT_BY_KEY[S.assignSlot].name
  ui.setNextItemWidth(ui.availableSpaceX())
  ui.combo('##assign', assignLabel, ui.ComboFlags.None, function()
    if ui.selectable('The matching slot (same name)', S.assignSlot == 'auto') then S.assignSlot = 'auto' end
    for _, s in ipairs(D.SLOTS) do
      if s.fmod and C.present(s.key) then
        if ui.selectable(s.name, S.assignSlot == s.key) then S.assignSlot = s.key end
      end
    end
  end)

  ui.childWindow('##events', vec2(ui.availableSpaceX(), 140), true, function()
    for _, e in ipairs(donor.events) do
      local target
      if S.assignSlot == 'auto' then target = D.SLOT_BY_FMOD[e.short] else target = D.SLOT_BY_KEY[S.assignSlot] end
      local usable = target ~= nil and C.present(target.key)
      local label = e.short .. (usable and ('  ->  ' .. target.name) or '')
      if usable then
        if ui.selectable(label .. '##' .. e.key, false) then
          local st = C.setSwap(target.key, donor.id, e.key)
          if st and st.ok then C.info(target.name .. ' now plays ' .. e.key) end
        end
      else
        ui.textDisabled(label)
      end
    end
  end)

  if ui.checkbox('Skip the check that the sound exists', C.settings.skipSwapCheck) then
    C.settings.skipSwapCheck = not C.settings.skipSwapCheck
  end
  tooltip('Only if a swap reports "event was not found" but you know the soundbank has it.')
end

-- ------------------------------------------------------------
-- Profile tab
-- ------------------------------------------------------------

local function wrapButtons(items, onClick)
  local avail = ui.availableSpaceX()
  local x = 0
  for i, it in ipairs(items) do
    local w = ui.measureText(it.name).x + 24
    if i > 1 then
      if x + 6 + w <= avail then
        ui.sameLine(0, 6)
        x = x + 6
      else
        x = 0
      end
    end
    if ui.button(it.name .. '##' .. i) then onClick(it) end
    if it.hint then tooltip(it.hint) end
    x = x + w
  end
end

local function drawProfileTab()
  ui.text(C.carName)
  ui.textColored(tostring(C.carId), COLOR_DIM)

  section('Saving')
  if ui.checkbox('Save changes for this car automatically', C.settings.autoSave) then
    C.settings.autoSave = not C.settings.autoSave
  end
  if ui.checkbox('Apply the saved profile when a session starts', C.settings.autoApply) then
    C.settings.autoApply = not C.settings.autoApply
  end
  if C.blockAutosave then
    ui.textColored('This car has a saved profile that was not loaded, so autosave is paused to keep it.', COLOR_WARN)
  end
  local w3 = (ui.availableSpaceX() - 12) / 3
  if ui.button('Save now', vec2(w3, 0)) then
    if C.saveProfile() then C.info('Profile saved.') else C.info('Could not write the profile file.') end
  end
  ui.sameLine(0, 6)
  if ui.button('Load saved', vec2(w3, 0)) then C.reloadProfile() end
  tooltip('Undo everything since the last save.')
  ui.sameLine(0, 6)
  local armed = C.time - S.confirmDelete < 3
  if ui.button(armed and 'Click again' or 'Delete saved', vec2(ui.availableSpaceX(), 0)) then
    if armed then
      C.deleteProfile()
      S.confirmDelete = -100
      C.info('Saved profile deleted. What you hear now stays until the session ends.')
    else
      S.confirmDelete = C.time
    end
  end
  hint('Saved in ' .. C.profilePath(C.carId))

  section('Engine presets')
  hint('Each replaces the volume, pitch and effects of both engine sounds. Mapping, swaps and the other sounds stay.')
  wrapButtons(D.PRESETS, function(p) C.applyBuiltinPreset(p) end)

  section('Your presets')
  if not C.userPresets then C.loadUserPresets() end
  ui.setNextItemWidth(ui.availableSpaceX() - 110)
  S.presetName = ui.inputText('##presetName', S.presetName)
  ui.sameLine(0, 6)
  if ui.button('Save as preset', vec2(ui.availableSpaceX(), 0)) then
    local n = trim(S.presetName)
    if n == '' then n = C.carName .. ' engine' end
    C.captureUserPreset(n)
    S.presetName = ''
    C.info('Preset saved: ' .. n)
  end
  tooltip('Stores the engine volume, pitch, mapping, curves and effects so you can put them on any car.')
  if #C.userPresets == 0 then
    hint('None yet.')
  end
  local removeAt
  for i, p in ipairs(C.userPresets) do
    ui.pushID('up' .. i)
    if ui.smallButton('Apply') then C.applyUserPreset(p) end
    ui.sameLine()
    if ui.smallButton('Delete') then removeAt = i end
    ui.sameLine()
    ui.text(tostring(p.name))
    ui.popID()
  end
  if removeAt then C.deleteUserPreset(removeAt) end

  section('Export to car config')
  hint('Writes volume, pitch, fade distance and curves as CSP config sections, so the car sounds like this without the app. Effects, position and swaps only work with the app running; the export lists them as comments.')
  if ui.button('Copy INI', vec2(w3, 0)) then
    ac.setClipboardText(C.buildIni())
    C.info('INI copied to the clipboard.')
  end
  ui.sameLine(0, 6)
  if ui.button('Save INI file', vec2(w3, 0)) then
    local ok, path = C.saveIni()
    C.info(ok and ('Saved ' .. path) or 'Could not write the INI file.')
  end
  ui.sameLine(0, 6)
  if ui.button('Open folder', vec2(ui.availableSpaceX(), 0)) then
    os.showInExplorer(C.configFolder())
  end
  if ui.checkbox('Show the INI here', S.showIni) then S.showIni = not S.showIni end
  if S.showIni then
    local text = C.buildIni()
    ui.childWindow('##ini', vec2(ui.availableSpaceX(), 200), true, function()
      ui.pushFont(ui.Font.Monospace)
      for line in (text .. '\n'):gmatch('(.-)\n') do ui.text(line) end
      ui.popFont()
    end)
  end

  section('Reset')
  local armedReset = C.time - S.confirmReset < 3
  if ui.button(armedReset and 'Click again to reset everything' or 'Reset every sound to stock', vec2(ui.availableSpaceX(), 0)) then
    if armedReset then
      C.resetAll()
      S.confirmReset = -100
      C.info('Everything is back to stock.')
    else
      S.confirmReset = C.time
    end
  end
  tooltip('Volume, pitch, effects, curves, distance and swaps of every sound. A moved sound position needs a session restart.')
end

-- ------------------------------------------------------------
-- Entry points
-- ------------------------------------------------------------

local function drawContent()
  drawHeader()
  ui.offsetCursorY(4)
  if not C.ready then
    hint('The editor opens as soon as the car\'s audio is loaded.')
    return
  end
  ui.tabBar('eslTabs', function()
    ui.tabItem('Engine', drawEngineTab)
    ui.tabItem('Effects', drawEffectsTab)
    ui.tabItem('Other', drawOtherTab)
    ui.tabItem('Parameters', drawParamsTab)
    ui.tabItem('Swap', drawSwapTab)
    ui.tabItem('Profile', drawProfileTab)
  end)
end

function windowMain(dt)
  local ok, err = pcall(drawContent)
  if not ok then
    C.err = tostring(err)
    pcall(function()
      ui.textColored('Engine Sound Lab hit an error:', COLOR_ERR)
      ui.textWrapped(C.err)
      if ui.button('Copy error') then ac.setClipboardText(C.err) end
    end)
  end
end

function script.update(dt)
  local ok, err = pcall(C.update, dt)
  if not ok then C.err = tostring(err) end
end
