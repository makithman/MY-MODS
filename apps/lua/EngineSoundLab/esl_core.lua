-- ============================================================
-- Engine Sound Lab: audio core
-- Applies the profile to the player's car through CSP's
-- ac.CarAudioTweak, keeps the per-car profile on disk, swaps
-- sounds in from other cars and writes the config export.
--
-- Everything here is live: no car file, soundbank or CSP config
-- is ever written. The INI export is saved to the app's own
-- folder in Documents for you to merge by hand.
-- ============================================================

local D = require('esl_defs')
local T = ac.CarAudioTweak

local C = {}

C.settings = ac.storage({
  autoSave = true,
  autoApply = true,
  link = true,
  skipSwapCheck = false,
}, 'esl_')

C.carId = nil
C.carName = ''
C.ready = false
C.status = 'Waiting for a car...'
C.err = ''
C.note = ''
C.noteTime = -100
C.time = 0
C.waitTime = 0

C.orig = {}             -- orig[slotKey] = { present, volume, pitch, distMin, distMax }
C.profile = { version = 1, slots = {} }
C.dirty = false
C.dirtyAt = 0
C.blockAutosave = false -- set when a saved profile exists but was not loaded
C.savedAvailable = false

C.overrides = {}        -- overrides[slotKey][param] = value (runtime only, never saved)
C.appliedLuts = {}      -- appliedLuts[slotKey][param] = true while a curve of ours is active
C.lutRefs = {}
C.appliedDsp = {}       -- appliedDsp[slotKey][dspName] = true while the effect exists
C.positionTouched = {}
C.swapState = {}        -- swapState[slotKey] = { key, ok, msg }
C.loadedBanks = {}
C.ownEvents = {}
C.carIni = nil
C.extMixTouched = false
C.pendingTransforms = {}
C.lastTransformApply = 0
C.lastExtMix = 0
C.reapplyAt = nil

C.preview = { on = false, rpm = 3000, throttle = 0.4 }
C.cars = nil
C.donor = nil
C.userPresets = nil

local EMPTY = {}
local carsDir = ac.getFolder(ac.FolderID.ContentCars)

-- ------------------------------------------------------------
-- Small helpers
-- ------------------------------------------------------------

local function isnan(v)
  return v == nil or v ~= v
end
C.isnan = isnan

local function clamp(x, a, b)
  if x < a then return a elseif x > b then return b end
  return x
end
C.clamp = clamp

local function try(fn, ...)
  local ok, err = pcall(fn, ...)
  if not ok then C.err = tostring(err) end
  return ok, err
end

function C.info(msg)
  C.note = msg
  C.noteTime = C.time
end

local function fmtNum(v)
  if isnan(v) then return '0' end
  local r = math.floor(v + 0.5)
  if math.abs(v - r) < 1e-6 then return string.format('%d', r) end
  local s = string.format('%.4f', v)
  s = s:gsub('0+$', '')
  s = s:gsub('%.$', '')
  return s
end
C.fmtNum = fmtNum

local configDir
local function getConfigDir()
  if not configDir then
    configDir = ac.getFolder(ac.FolderID.ScriptConfig)
    if not io.dirExists(configDir) then io.createDir(configDir) end
  end
  return configDir
end

local subDirs = {}
local function subDir(name)
  local d = subDirs[name]
  if not d then
    d = getConfigDir() .. '/' .. name
    if not io.dirExists(d) then io.createDir(d) end
    subDirs[name] = d
  end
  return d
end

function C.cfg(key)
  return C.profile.slots[key] or EMPTY
end

function C.edit(key)
  local c = C.profile.slots[key]
  if not c then
    c = {}
    C.profile.slots[key] = c
  end
  return c
end

function C.present(key)
  local o = C.orig[key]
  return o ~= nil and o.present
end

function C.touch()
  C.dirty = true
  C.dirtyAt = C.time
end

-- ------------------------------------------------------------
-- Volume, pitch, distance, position
-- ------------------------------------------------------------

function C.applyLevel(key)
  if not C.present(key) then return end
  local s, o, c = D.SLOT_BY_KEY[key], C.orig[key], C.cfg(key)
  local vol = o.volume * (c.volume or 1)
  local pitch = o.pitch * (c.pitch or 1)
  for _, id in ipairs(s.ids) do
    try(T.setVolume, id, vol)
    try(T.setPitch, id, pitch)
  end
end

function C.applyDistance(key)
  if not C.present(key) then return end
  local s, o, c = D.SLOT_BY_KEY[key], C.orig[key], C.cfg(key)
  local dmin = c.distMin or o.distMin
  local dmax = c.distMax or o.distMax
  for _, id in ipairs(s.ids) do
    if not isnan(dmin) then try(T.setDistanceMin, id, dmin) end
    if not isnan(dmax) then try(T.setDistanceMax, id, dmax) end
  end
end

function C.applyPosition(key)
  if not C.present(key) then return end
  local s, c = D.SLOT_BY_KEY[key], C.cfg(key)
  if c.pos then
    local m = mat4x4.translation(vec3(c.pos[1] or 0, c.pos[2] or 0, c.pos[3] or 0))
    for _, id in ipairs(s.ids) do try(T.setTransform, id, m) end
    C.positionTouched[key] = true
  end
end

-- ------------------------------------------------------------
-- Parameter curves ([AUDIO_PARAMETER_TRANSFORM])
-- ------------------------------------------------------------

local IDENTITY_LUT = '-1000000|-1000000\n1000000|1000000'

local function sortedPoints(points)
  local list = {}
  for _, p in ipairs(points) do
    if type(p) == 'table' and tonumber(p[1]) and tonumber(p[2]) then
      list[#list + 1] = { tonumber(p[1]), tonumber(p[2]) }
    end
  end
  table.sort(list, function(a, b) return a[1] < b[1] end)
  local out = {}
  for _, p in ipairs(list) do
    if #out > 0 and math.abs(out[#out][1] - p[1]) < 1e-9 then
      out[#out] = p
    else
      out[#out + 1] = p
    end
  end
  if #out == 1 then out[2] = { out[1][1] + 1, out[1][2] } end
  return out
end
C.sortedPoints = sortedPoints

local function lutData(points)
  local lines = {}
  for i, p in ipairs(sortedPoints(points)) do
    lines[i] = fmtNum(p[1]) .. '|' .. fmtNum(p[2])
  end
  return table.concat(lines, '\n')
end

-- Curves generated by the Engine tab's RPM and throttle sliders.
function C.shapePoints(c, param)
  local sh = c.shape
  if not sh then return nil end
  if param == 'rpms' then
    local sc, off = sh.rpmScale or 1, sh.rpmOffset or 0
    if math.abs(sc - 1) < 0.0005 and math.abs(off) < 1 then return nil end
    local top = 30000
    local pts = {}
    if off >= 0 then
      pts[1] = { 0, off }
    else
      pts[1] = { 0, 0 }
      local x0 = -off / sc
      if x0 < top then pts[2] = { x0, 0 } end
    end
    pts[#pts + 1] = { top, math.max(0, top * sc + off) }
    return pts
  elseif param == 'throttle' then
    local g, cv, mn = sh.thrGain or 1, sh.thrCurve or 1, sh.thrMin or 0
    if math.abs(g - 1) < 0.005 and math.abs(cv - 1) < 0.005 and mn < 0.005 then return nil end
    local pts = {}
    for i = 0, 20 do
      local x = i / 20
      pts[#pts + 1] = { x, mn + (1 - mn) * (clamp(x * g, 0, 1) ^ cv) }
    end
    return pts
  end
  return nil
end

-- The car's own curve from its CSP config, used to put things back.
function C.configPoints(slot, param)
  local ini = C.carIni
  local sec = ini and ini.sections and ini.sections.AUDIO_PARAMETER_TRANSFORM
  local v = sec and sec[slot.ini .. '_' .. param:upper()]
  if not v then return nil end
  local s = type(v) == 'table' and table.concat(v, ',') or tostring(v)
  local pts = {}
  for a, b in s:gmatch('(%-?[%d%.]+)%s*=%s*(%-?[%d%.]+)') do
    local x, y = tonumber(a), tonumber(b)
    if x and y then pts[#pts + 1] = { x, y } end
  end
  return #pts > 0 and pts or nil
end

-- The curve this app wants for a parameter, or nil when it should be left alone.
function C.activePoints(key, param)
  local s, c = D.SLOT_BY_KEY[key], C.cfg(key)
  local pts = c.luts and c.luts[param]
  if pts and #pts > 0 then return pts, 'custom' end
  if s.engine then
    pts = C.shapePoints(c, param)
    if pts then return pts, 'shape' end
  end
  return nil
end

-- Software curves: used when the game's own curve call fails.
C.softCurves = {}
C.softNote = ''

-- The value AC itself would feed the parameter, for the ones we can read off the car.
function C.softInput(param)
  local car = ac.getCar(0)
  if not car then return nil end
  if param == 'rpms' or param == 'rpm' then return car.rpm end
  if param == 'throttle' then return car.gas end
  if param == 'brake' then return car.brake end
  if param == 'speed' or param == 'kmh' then return car.speedKmh end
  if param == 'boost' or param == 'turbo' then return car.turboBoost or 0 end
  if param == 'gear' then return car.gear end
  if param == 'clutch' then return car.clutch end
  return nil
end

local function softMap(pts, x)
  local n = #pts
  if n == 0 then return x end
  if x <= pts[1][1] then return pts[1][2] end
  if x >= pts[n][1] then return pts[n][2] end
  for i = 2, n do
    local a, b = pts[i - 1], pts[i]
    if x <= b[1] then
      local span = b[1] - a[1]
      if span <= 0 then return b[2] end
      return a[2] + (b[2] - a[2]) * (x - a[1]) / span
    end
  end
  return pts[n][2]
end

-- Curve for (key, param) applied to a value, or nil when there is no software curve.
function C.softValue(key, param, x)
  local sc = C.softCurves[key .. '/' .. param]
  return sc and softMap(sc.pts, x) or nil
end

function C.updateSoftCurves()
  for _, sc in pairs(C.softCurves) do
    local ov = C.overrides[sc.key]
    if not (ov and ov[sc.param] ~= nil) then   -- preview overrides are mapped in updateOverrides
      local x = C.softInput(sc.param)
      if x then
        local y = softMap(sc.pts, x)
        for _, id in ipairs(D.SLOT_BY_KEY[sc.key].ids) do
          pcall(T.setParameter, id, sc.param, y, true)
        end
      end
    end
  end
end

function C.applyTransforms(key)
  if not C.present(key) then return end
  local s, c = D.SLOT_BY_KEY[key], C.cfg(key)
  local applied = C.appliedLuts[key] or {}
  C.appliedLuts[key] = applied

  local params = {}
  if c.luts then for p in pairs(c.luts) do params[p] = true end end
  if s.engine and c.shape then params.rpms = true; params.throttle = true end
  for p in pairs(applied) do params[p] = true end

  for p in pairs(params) do
    local pts = C.activePoints(key, p)
    local data
    if pts then
      data = sortedPoints(pts)
    elseif applied[p] then
      local cp = C.configPoints(s, p)
      data = cp and sortedPoints(cp) or { { -1000000, -1000000 }, { 1000000, 1000000 } }
    end
    if data then
      -- CarAudioTweak.setParameterTransform wants the native ac.DataLUT11 (a plain
      -- ac.Lut gives "cannot convert struct numlut to const struct lua_lut").
      -- Different CSP builds want different LUT types here, so try each in turn
      -- and keep every error, so the message shows what actually failed.
      local builders = {
        { 'DataLUT11', function()
          local l = ac.DataLUT11()
          for _, pt in ipairs(data) do l:add(pt[1], pt[2]) end
          return l
        end },
        { 'DataLUT11.parse', function()
          local parts = { '(' }
          for _, pt in ipairs(data) do parts[#parts + 1] = '|' .. fmtNum(pt[1]) .. '=' .. fmtNum(pt[2]) end
          parts[#parts + 1] = '|)'
          return ac.DataLUT11.parse(table.concat(parts))
        end },
        { 'Lut', function() return ac.Lut(lutData(data), {}) end },
      }
      local done, errs = false, {}
      for _, b in ipairs(builders) do
        local ok, lut = pcall(b[2])
        if ok and lut then
          local allOk, firstErr = true, nil
          for _, id in ipairs(s.ids) do
            local ok2, e2 = pcall(T.setParameterTransform, id, p, lut)
            if not ok2 then allOk = false; firstErr = firstErr or tostring(e2) end
          end
          if allOk then
            C.lutRefs[key .. '/' .. p] = lut
            C.softCurves[key .. '/' .. p] = nil
            applied[p] = pts and true or nil
            done = true
            break
          end
          errs[#errs + 1] = b[1] .. ': ' .. tostring(firstErr)
        else
          errs[#errs + 1] = b[1] .. ': ' .. tostring(lut)
        end
      end
      if not done then
        -- This CSP build's curve call is broken (its Lua wrapper wants an ac.Lut,
        -- its native side refuses one). Run the curve ourselves every frame instead.
        if C.softInput(p) then
          if pts then
            C.softCurves[key .. '/' .. p] = { key = key, param = p, pts = data }
            applied[p] = true
            C.softNote = 'Curves run in software mode (this CSP build cannot set them natively).'
            C.info(C.softNote)
          else
            -- going back to the car's own curve: stop overriding the parameter
            if C.softCurves[key .. '/' .. p] then
              for _, id in ipairs(s.ids) do pcall(T.setParameter, id, p, 0, false) end
              C.softCurves[key .. '/' .. p] = nil
            end
            applied[p] = nil
          end
        else
          C.err = 'Curve error (' .. p .. ') - no software fallback for this parameter - '
            .. table.concat(errs, ' | ')
        end
      end
    end
  end
end

-- Curves are slower to set, so slider drags are batched a few times a second.
function C.queueTransforms(key)
  C.pendingTransforms[key] = true
end

-- ------------------------------------------------------------
-- DSP effects
-- ------------------------------------------------------------

function C.dspValue(e, p)
  local v = e and e.p and e.p['p' .. p.i]
  if v == nil then return p.def end
  return v
end

function C.applyDspParam(key, name, index, value)
  if not C.present(key) then return end
  for _, id in ipairs(D.SLOT_BY_KEY[key].ids) do try(T.setDSP, id, name, index, value) end
end

function C.applyDspMix(key, name)
  if not C.present(key) then return end
  local c = C.cfg(key)
  local e = c.dsp and c.dsp[name]
  local mix = clamp(e and e.mix or 1, 0, 1)
  for _, id in ipairs(D.SLOT_BY_KEY[key].ids) do
    try(T.setDSP, id, name, 'wetDry', { prewet = 1, postwet = mix, dry = 1 - mix })
  end
end

function C.applyDspEffect(key, name)
  if not C.present(key) then return end
  local s, c, def = D.SLOT_BY_KEY[key], C.cfg(key), D.DSP_BY_NAME[name]
  if not def then return end
  local e = c.dsp and c.dsp[name]
  local applied = C.appliedDsp[key] or {}
  C.appliedDsp[key] = applied
  if e and e.on then
    for _, p in ipairs(def.params) do C.applyDspParam(key, name, p.i, C.dspValue(e, p)) end
    C.applyDspMix(key, name)
    for _, id in ipairs(s.ids) do try(T.setDSP, id, name, 'enable') end
    applied[name] = true
  elseif applied[name] then
    for _, id in ipairs(s.ids) do try(T.setDSP, id, name, 'remove') end
    applied[name] = nil
  end
end

function C.applyAllDsp(key)
  for _, def in ipairs(D.DSP) do C.applyDspEffect(key, def.name) end
end

-- ------------------------------------------------------------
-- FMOD parameter overrides (runtime only)
-- ------------------------------------------------------------

function C.getOverride(key, param)
  local t = C.overrides[key]
  return t and t[param]
end

function C.setOverride(key, param, value)
  local s = D.SLOT_BY_KEY[key]
  local t = C.overrides[key]
  if value == nil then
    if t and t[param] ~= nil then
      for _, id in ipairs(s.ids) do try(T.setParameter, id, param, t[param], false) end
      t[param] = nil
      if next(t) == nil then C.overrides[key] = nil end
    end
    return
  end
  if not t then
    t = {}
    C.overrides[key] = t
  end
  t[param] = value
end

function C.releaseOverrides(key)
  local t = C.overrides[key]
  if not t then return end
  local names = {}
  for p in pairs(t) do names[#names + 1] = p end
  for _, p in ipairs(names) do C.setOverride(key, p, nil) end
end

local function updateOverrides()
  for key, t in pairs(C.overrides) do
    local ids = D.SLOT_BY_KEY[key].ids
    for p, v in pairs(t) do
      v = C.softValue(key, p, v) or v     -- the preview value goes through the curve too
      for i = 1, #ids do T.setParameter(ids[i], p, v, true) end
    end
  end
end

function C.setPreview(on)
  C.preview.on = on
  for _, key in ipairs(D.ENGINE_KEYS) do
    if not C.present(key) then
      -- nothing to hold on a sound the car does not have
    elseif on then
      C.setOverride(key, 'rpms', C.preview.rpm)
      C.setOverride(key, 'throttle', C.preview.throttle)
    else
      C.setOverride(key, 'rpms', nil)
      C.setOverride(key, 'throttle', nil)
    end
  end
end

-- ------------------------------------------------------------
-- Exterior mix for interior views
-- ------------------------------------------------------------

function C.applyExtMix()
  local v = C.profile.extMix
  if v ~= nil then
    try(ac.setExteriorAudioMix, v)
    C.extMixTouched = true
  elseif C.extMixTouched then
    try(ac.setExteriorAudioMix, 0)
    C.extMixTouched = false
  end
end

-- ------------------------------------------------------------
-- Sound swaps from other cars
-- ------------------------------------------------------------

function C.parseGuids(path)
  local list = {}
  local data = path and io.load(path)
  if not data then return list end
  for line in data:gmatch('[^\r\n]+') do
    local key = line:match('event:(/cars/%S+)')
    if key then
      local short = key:match('^/cars/[^/]+/(.+)$')
      if short then list[#list + 1] = { key = key, short = short } end
    end
  end
  table.sort(list, function(a, b) return a.short < b.short end)
  return list
end

function C.findBank(carId)
  local sfx = carsDir .. '/' .. carId .. '/sfx'
  local guids = sfx .. '/GUIDs.txt'
  if not io.fileExists(guids) then return nil, nil end
  local preferred = sfx .. '/' .. carId .. '.bank'
  if io.fileExists(preferred) then return preferred, guids end
  local found = io.scanDir(sfx, '*.bank', function(name)
    if not name:lower():find('backup', 1, true) then return name end
  end)
  if found then return sfx .. '/' .. found, guids end
  return nil, guids
end

local function carInSession(carId)
  local sim = ac.getSim()
  for i = 0, sim.carsCount - 1 do
    if ac.getCarID(i) == carId then return true end
  end
  return false
end

function C.ensureBank(carId)
  local known = C.loadedBanks[carId]
  if known then return known.ok, known.msg end
  local res
  if carInSession(carId) then
    res = { ok = true, msg = 'already loaded: the car is in this session' }
  else
    local bank, guids = C.findBank(carId)
    if not bank then
      res = { ok = false, msg = 'no .bank file with a GUIDs.txt in its sfx folder' }
    else
      local ok, r = pcall(ac.loadSoundbank, bank, guids)
      if not ok then
        res = { ok = false, msg = tostring(r) }
      elseif r == false then
        res = { ok = false, msg = 'the soundbank files could not be opened' }
      else
        res = { ok = true, msg = 'loaded ' .. (bank:match('[^/\\]+$') or bank) }
      end
    end
  end
  C.loadedBanks[carId] = res
  return res.ok, res.msg
end

function C.eventExists(key)
  local ok, ev = pcall(ac.AudioEvent, key, false)
  if not ok or not ev then return false end
  local valid = false
  pcall(function() valid = ev:isValid() end)
  pcall(function() ev:dispose() end)
  return valid
end

function C.ownEventKey(slot)
  return C.ownEvents[slot.fmod] or ('/cars/' .. tostring(C.carId) .. '/' .. slot.fmod)
end

-- Returns true when it swapped (and so re-applied the rest of the slot itself).
function C.applySwap(key)
  local s = D.SLOT_BY_KEY[key]
  if not s.fmod or not C.present(key) then return false end
  local c = C.cfg(key)
  local st = C.swapState[key]
  if c.swap then
    if st and st.ok and st.key == c.swap then return false end
    local ok, msg = C.ensureBank(c.swapCar or '')
    if not ok then
      C.swapState[key] = { key = c.swap, ok = false, msg = 'Soundbank: ' .. tostring(msg), restoreOnClear = st and st.ok }
      return false
    end
    if not C.settings.skipSwapCheck and not C.eventExists(c.swap) then
      C.swapState[key] = { key = c.swap, ok = false, msg = 'The event was not found after loading the soundbank.', restoreOnClear = st and st.ok }
      return false
    end
    for _, id in ipairs(s.ids) do try(T.replaceAudioEvent, id, c.swap) end
    C.swapState[key] = { key = c.swap, ok = true, msg = msg }
    C.applySlot(key, true)
    return true
  elseif st and (st.ok or st.restoreOnClear) then
    local own = C.ownEventKey(s)
    for _, id in ipairs(s.ids) do try(T.replaceAudioEvent, id, own) end
    C.swapState[key] = nil
    C.applySlot(key, true)
    return true
  end
  C.swapState[key] = nil
  return false
end

function C.setSwap(key, carId, eventKey)
  local c = C.edit(key)
  c.swap = eventKey
  c.swapCar = carId
  C.applySlot(key)
  C.touch()
  return C.swapState[key]
end

function C.clearSwap(key)
  local c = C.edit(key)
  c.swap = nil
  c.swapCar = nil
  C.applySlot(key)
  C.touch()
end

function C.scanCars()
  local list = {}
  io.scanDir(carsDir, '*', function(name, attrs)
    if attrs.isDirectory and io.fileExists(carsDir .. '/' .. name .. '/sfx/GUIDs.txt') then
      list[#list + 1] = { id = name, name = name }
    end
  end)
  for _, car in ipairs(list) do
    local ok, n = pcall(ac.getCarNameByID, car.id)
    if ok and type(n) == 'string' and n ~= '' and n:sub(1, 1) ~= '"' then car.name = n end
    car.search = (car.name .. ' ' .. car.id):lower()
  end
  table.sort(list, function(a, b) return a.name:lower() < b.name:lower() end)
  C.cars = list
end

function C.selectDonor(carId)
  local bank, guids = C.findBank(carId)
  local donor = { id = carId, bank = bank, guids = guids, events = C.parseGuids(guids), byShort = {} }
  donor.name = carId
  local ok, n = pcall(ac.getCarNameByID, carId)
  if ok and type(n) == 'string' and n ~= '' and n:sub(1, 1) ~= '"' then donor.name = n end
  for _, e in ipairs(donor.events) do donor.byShort[e.short] = e.key end
  C.donor = donor
end

-- ------------------------------------------------------------
-- Whole slots and the whole car
-- ------------------------------------------------------------

function C.applySlot(key, skipSwap)
  if not C.present(key) then return end
  if not skipSwap and C.applySwap(key) then return end
  C.applyLevel(key)
  C.applyDistance(key)
  C.applyPosition(key)
  C.applyTransforms(key)
  C.applyAllDsp(key)
end

function C.applyAll(skipSwap)
  for _, s in ipairs(D.SLOTS) do C.applySlot(s.key, skipSwap) end
  C.applyExtMix()
end

function C.resetSlot(key)
  C.releaseOverrides(key)
  C.profile.slots[key] = nil
  C.applySlot(key)
  if C.positionTouched[key] then
    C.info('The sound position goes back to stock when the session restarts.')
  end
end

function C.resetAll()
  if C.preview.on then C.setPreview(false) end
  for _, s in ipairs(D.SLOTS) do C.resetSlot(s.key) end
  C.profile.extMix = nil
  C.applyExtMix()
  C.touch()
end

-- ------------------------------------------------------------
-- Presets
-- ------------------------------------------------------------

-- `src` holds volume, pitch and dsp; with `full` set it also carries the RPM and
-- throttle shaping and custom curves. Swaps, position and distance are kept.
function C.applyEngineSound(key, src)
  local c = C.edit(key)
  c.volume = src.volume
  c.pitch = src.pitch
  c.dsp = {}
  for name, e in pairs(src.dsp or {}) do
    c.dsp[name] = { on = e.on ~= false, mix = e.mix or 1, p = table.clone(e.p or {}, true) }
  end
  if src.full then
    c.shape = src.shape and table.clone(src.shape, true) or nil
    c.luts = src.luts and table.clone(src.luts, true) or nil
  end
  C.applyLevel(key)
  C.applyAllDsp(key)
  C.applyTransforms(key)
end

function C.applyBuiltinPreset(preset)
  for _, key in ipairs(D.ENGINE_KEYS) do C.applyEngineSound(key, preset.engine) end
  C.touch()
  C.info('Preset applied: ' .. preset.name)
end

local function presetsPath()
  return getConfigDir() .. '/presets.lua'
end

function C.loadUserPresets()
  local data = io.load(presetsPath())
  local p = data and stringify.tryParse(data, nil, nil)
  C.userPresets = type(p) == 'table' and p or {}
end

function C.saveUserPresets()
  io.save(presetsPath(), stringify(C.userPresets or {}))
end

function C.captureUserPreset(name)
  if not C.userPresets then C.loadUserPresets() end
  local function copy(key)
    local c = C.cfg(key)
    return {
      volume = c.volume, pitch = c.pitch, full = true,
      shape = c.shape and table.clone(c.shape, true) or nil,
      luts = c.luts and table.clone(c.luts, true) or nil,
      dsp = c.dsp and table.clone(c.dsp, true) or {},
    }
  end
  local entry = { name = name, ext = copy('engine_ext'), int = copy('engine_int') }
  for i, p in ipairs(C.userPresets) do
    if p.name == name then
      C.userPresets[i] = entry
      C.saveUserPresets()
      return
    end
  end
  C.userPresets[#C.userPresets + 1] = entry
  C.saveUserPresets()
end

function C.applyUserPreset(p)
  if p.ext then C.applyEngineSound('engine_ext', p.ext) end
  if p.int then C.applyEngineSound('engine_int', p.int) end
  C.touch()
  C.info('Preset applied: ' .. tostring(p.name))
end

function C.deleteUserPreset(index)
  table.remove(C.userPresets, index)
  C.saveUserPresets()
end

-- ------------------------------------------------------------
-- Profiles on disk
-- ------------------------------------------------------------

function C.newProfile()
  return { version = 1, slots = {} }
end

function C.profilePath(carId)
  return subDir('profiles') .. '/' .. (carId or C.carId or 'unknown') .. '.lua'
end

function C.loadProfileFile(carId)
  local data = io.load(C.profilePath(carId))
  if not data then return nil end
  local p = stringify.tryParse(data, nil, nil)
  if type(p) ~= 'table' or type(p.slots) ~= 'table' then return nil end
  return p
end

function C.saveProfile()
  if not C.carId then return false end
  local ok = io.save(C.profilePath(C.carId), stringify(C.profile))
  C.dirty = false
  C.blockAutosave = false
  C.savedAvailable = true
  return ok
end

function C.reloadProfile()
  local saved = C.loadProfileFile(C.carId)
  if not saved then
    C.info('No saved profile for this car yet.')
    return false
  end
  if C.preview.on then C.setPreview(false) end
  for _, s in ipairs(D.SLOTS) do C.releaseOverrides(s.key) end
  -- Clear what is applied now, then apply the saved one on top.
  C.profile = C.newProfile()
  C.applyAll()
  C.profile = saved
  C.applyAll()
  C.dirty = false
  C.blockAutosave = false
  C.info('Saved profile loaded.')
  return true
end

function C.deleteProfile()
  local path = C.profilePath(C.carId)
  if io.fileExists(path) then io.deleteFile(path) end
  C.savedAvailable = false
  C.blockAutosave = false
end

-- ------------------------------------------------------------
-- INI export
-- ------------------------------------------------------------

function C.buildIni()
  local L = {}
  local function add(s) L[#L + 1] = s end
  local function section(title, lines)
    if #lines == 0 then return end
    add('[' .. title .. ']')
    for _, l in ipairs(lines) do add(l) end
    add('')
  end

  add('; Engine Sound Lab export: ' .. tostring(C.carName) .. ' (' .. tostring(C.carId) .. ')')
  add('; Merge into content/cars/' .. tostring(C.carId) .. '/extension/ext_config.ini. Where a section')
  add('; already exists there, change the keys inside it instead of adding a second copy.')
  add('')

  local vol, pitch, dist, tr, live = {}, {}, {}, {}, {}
  for _, s in ipairs(D.SLOTS) do
    if C.present(s.key) then
      local o, c = C.orig[s.key], C.cfg(s.key)
      vol[#vol + 1] = s.ini .. ' = ' .. fmtNum(o.volume * (c.volume or 1))
      pitch[#pitch + 1] = s.ini .. ' = ' .. fmtNum(o.pitch * (c.pitch or 1))
      if c.distMin then dist[#dist + 1] = s.ini .. '_MIN = ' .. fmtNum(c.distMin) end
      if c.distMax then dist[#dist + 1] = s.ini .. '_MAX = ' .. fmtNum(c.distMax) end

      local names = {}
      local seen = {}
      if c.luts then for p in pairs(c.luts) do if not seen[p] then seen[p] = true; names[#names + 1] = p end end end
      if s.engine and c.shape then
        for _, p in ipairs({ 'rpms', 'throttle' }) do if not seen[p] then seen[p] = true; names[#names + 1] = p end end
      end
      table.sort(names)
      for _, p in ipairs(names) do
        local pts = C.activePoints(s.key, p)
        if pts then
          local parts = {}
          for _, q in ipairs(sortedPoints(pts)) do parts[#parts + 1] = fmtNum(q[1]) .. '=' .. fmtNum(q[2]) end
          tr[#tr + 1] = s.ini .. '_' .. p:upper() .. ' = (| ' .. table.concat(parts, ' | ') .. ' |)'
        end
      end

      local fx = {}
      if c.dsp then
        for name, e in pairs(c.dsp) do
          if e.on then fx[#fx + 1] = D.DSP_BY_NAME[name] and D.DSP_BY_NAME[name].label or name end
        end
      end
      if #fx > 0 then
        table.sort(fx)
        live[#live + 1] = '; ' .. s.name .. ' effects: ' .. table.concat(fx, ', ')
      end
      if c.pos then
        live[#live + 1] = string.format('; %s position: %s, %s, %s', s.name, fmtNum(c.pos[1]), fmtNum(c.pos[2]), fmtNum(c.pos[3]))
      end
      if c.swap then live[#live + 1] = '; ' .. s.name .. ' sound taken from ' .. c.swap end
    end
  end

  section('AUDIO_VOLUME', vol)
  section('AUDIO_PITCH', pitch)
  section('AUDIO_3D_DISTANCE', dist)
  section('AUDIO_PARAMETER_TRANSFORM', tr)

  if C.profile.extMix ~= nil then
    live[#live + 1] = '; Exterior sound mixed into interior views: ' .. fmtNum(C.profile.extMix)
  end
  if #live > 0 then
    add('; These only work while Engine Sound Lab is running; car configs have no key for them:')
    for _, l in ipairs(live) do add(l) end
    local a, b = C.cfg('engine_ext').swapCar, C.cfg('engine_int').swapCar
    if a and a == b then
      add(';')
      add('; To use that car\'s whole soundbank without the app (every sound, not just the engine):')
      add('; [AUDIO_REDIRECT]')
      add('; CARS = ' .. a)
    end
  end
  return table.concat(L, '\n')
end

function C.exportPath()
  return subDir('exports') .. '/' .. tostring(C.carId) .. '_audio.ini'
end

function C.saveIni()
  local path = C.exportPath()
  local ok = io.save(path, C.buildIni())
  return ok, path
end

function C.configFolder()
  return getConfigDir()
end

-- ------------------------------------------------------------
-- Car lifecycle
-- ------------------------------------------------------------

local function resetRuntime()
  C.ready = false
  C.waitTime = 0
  C.orig = {}
  C.overrides = {}
  C.appliedLuts = {}
  C.lutRefs = {}
  C.softCurves = {}
C.appliedDsp = {}
  C.positionTouched = {}
  C.swapState = {}
  C.ownEvents = {}
  C.carIni = nil
  C.pendingTransforms = {}
  C.extMixTouched = false
  C.preview.on = false
  C.reapplyAt = nil
  C.savedAvailable = false
  C.blockAutosave = false
end

local function beginCar(carId)
  if C.dirty and C.carId and not C.blockAutosave and C.settings.autoSave then C.saveProfile() end
  resetRuntime()
  C.carId = carId
  C.carName = ac.getCarName(0) or carId
  C.status = 'Waiting for the car audio...'
  C.profile = C.newProfile()
  C.dirty = false
end

local function audioPresent()
  if not ac.isAudioReady() then return false end
  return not isnan(T.getVolume(ac.CarAudioEventID.EngineExt))
end

local function finishInit()
  for _, s in ipairs(D.SLOTS) do
    local id = s.ids[1]
    local v = T.getVolume(id)
    local p = T.getPitch(id)
    C.orig[s.key] = {
      present = not isnan(v),
      volume = isnan(v) and 1 or v,
      pitch = isnan(p) and 1 or p,
      distMin = T.getDistanceMin(id),
      distMax = T.getDistanceMax(id),
    }
  end

  local ok, ini = pcall(ac.INIConfig.carConfig, 0)
  C.carIni = ok and ini or nil

  local _, guids = C.findBank(C.carId)
  for _, e in ipairs(C.parseGuids(guids)) do C.ownEvents[e.short] = e.key end

  local saved = C.loadProfileFile(C.carId)
  C.savedAvailable = saved ~= nil
  if saved and C.settings.autoApply then
    C.profile = saved
    C.applyAll()
    C.reapplyAt = C.time + 2
    C.status = 'Saved profile applied'
  elseif saved then
    C.blockAutosave = true
    C.status = 'Saved profile found (auto-apply is off)'
  else
    C.status = 'Ready'
  end
  C.ready = true
end

function C.update(dt)
  C.time = C.time + dt

  local carId = ac.getCarID(0)
  if not carId or carId == '' then return end
  if carId ~= C.carId then beginCar(carId) end

  if not C.ready then
    C.waitTime = C.waitTime + dt
    if audioPresent() then
      finishInit()
    elseif C.waitTime > 10 then
      C.status = ac.isAudioReady() and 'This car has no engine sound event (yet).' or 'Waiting for the audio engine...'
    end
    return
  end

  -- Once, shortly after the session starts, in case anything else set values late.
  if C.reapplyAt and C.time >= C.reapplyAt then
    C.reapplyAt = nil
    C.applyAll(true)
  end

  if C.preview.on then
    local car = ac.getCar(0)
    if car and car.speedKmh > 8 then
      C.setPreview(false)
      C.info('Rev preview released: the car is moving.')
    end
  end

  if next(C.overrides) then
    local ok, err = pcall(updateOverrides)
    if not ok then C.err = tostring(err) end
  end

  if next(C.softCurves) then
    local ok, err = pcall(C.updateSoftCurves)
    if not ok then C.err = tostring(err) end
  end

  if next(C.pendingTransforms) and C.time - C.lastTransformApply > 0.08 then
    for k in pairs(C.pendingTransforms) do C.applyTransforms(k) end
    C.pendingTransforms = {}
    C.lastTransformApply = C.time
  end

  if C.profile.extMix ~= nil and C.time - C.lastExtMix > 1 then
    C.lastExtMix = C.time
    C.applyExtMix()
  end

  if C.dirty and C.settings.autoSave and not C.blockAutosave and C.time - C.dirtyAt > 1.5 then
    C.saveProfile()
  end
end

return C
