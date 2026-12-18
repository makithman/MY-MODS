--[[
  Hide All Except Wheels 1.0.0

  Hides every mesh on the player's car except the running gear: wheels, tyres
  and rims, and as much of the drivetrain as the car actually models -- brake
  discs, hubs, suspension, axles and driveshafts, the exhaust, the engine bay.

  Visual only. Nothing is written to the car files, the physics is untouched,
  and everything goes back the moment isolation is switched off, the car is
  changed, or AC closes.

  How a mesh is judged
  --------------------
  Most Assetto Corsa cars give their meshes no useful name at all: the rim on
  a Fiat 500 is called "Geometry66" and the tyre next to it "polymsh_detached1".
  What does carry the meaning is the node the mesh hangs under -- WHEEL_LF,
  then RIM_LF, then the mesh. So a mesh is judged on its own name first and
  then on each of its parents in turn, and the nearest name that says anything
  decides. That is what makes this work on cars whose meshes are all called
  GeometryNN.

  Within one name a veto word beats a keep word, because the traps in real car
  files are all of that shape: LIGHT_BRAKE is a tail light rather than a brake,
  MOTORHOOD is the bonnet rather than a motor, Taillights_Brake and
  HANDBRAKE_ANIMATION are not brakes either, and ARROW_TURBO is a dashboard
  needle. Those names appear on the cars in this install, which is where the
  word lists below come from.

  Anything no name decides on is hidden, which is the point of the app.
]]

local CAR = 0   -- player car

--------------------------------------------------------------------------------
-- Settings
--------------------------------------------------------------------------------

local O = ac.storage{
  isolate   = false,
  gWheels   = true,
  gBrakes   = true,
  gSusp     = true,
  gDrive    = true,
  gEngine   = true,
  gExhaust  = true,
  keepDriver = false,
  showList  = false,
}

-- Explicit getters and setters rather than O[key], so the group table never
-- depends on how ac.storage handles a key held in a variable.
local GROUPS = {
  {
    id = 'wheels', label = 'Wheels, tyres and rims',
    hint = 'The wheel nodes themselves. Every car has these, and with this off '
        .. 'the car disappears completely.',
    get = function() return O.gWheels end,
    set = function(v) O.gWheels = v end,
    tokens = { 'wheel', 'tyre', 'tire', 'rim', 'gomma', 'cerchio', 'cerchione' },
  },
  {
    id = 'brakes', label = 'Brake discs, calipers and hubs',
    hint = 'DISC_LF and friends, plus uprights and hubs where the car has them.',
    get = function() return O.gBrakes end,
    set = function(v) O.gBrakes = v end,
    tokens = { 'disc', 'disk', 'brake', 'brembo', 'caliper', 'pinza', 'freno',
               'hub', 'knuckle', 'upright', 'mozzo' },
  },
  {
    id = 'susp', label = 'Suspension',
    hint = 'SUSP_LF and friends: arms, dampers, springs, anti-roll bars.',
    get = function() return O.gSusp end,
    set = function(v) O.gSusp = v end,
    -- No bare 'arm', and no 'arb' either: 'arb' sits inside "carbon", which
    -- would quietly keep every carbon body panel on a mod car.
    tokens = { 'susp', 'sosp', 'damper', 'shock', 'spring', 'molla', 'strut',
               'wishbone', 'control_arm', 'controlarm', 'a_arm', 'lower_arm',
               'lowerarm', 'upper_arm', 'upperarm', 'trailing_arm',
               'trailingarm', 'track_rod', 'tie_rod', 'steeringarm',
               'steering_arm', 'anti_roll', 'antiroll', 'swaybar', 'sway_bar',
               'subframe', 'cradle' },
  },
  {
    id = 'drive', label = 'Axles, driveshafts and gearbox',
    hint = 'The parts between engine and wheels. Only the more detailed cars '
        .. 'model any of this.',
    get = function() return O.gDrive end,
    set = function(v) O.gDrive = v end,
    tokens = { 'axle', 'driveshaft', 'drive_shaft', 'halfshaft', 'half_shaft',
               'propshaft', 'prop_shaft', 'differential', 'cv_joint', 'cvjoint',
               'transmission', 'gearbox', 'gbox', 'cambio', 'clutch', 'frizione',
               'flywheel', 'bellhousing', 'driveline', 'drivetrain' },
  },
  {
    id = 'engine', label = 'Engine and engine bay',
    hint = 'Block, pulleys, radiator, intercooler, manifolds, turbo.',
    get = function() return O.gEngine end,
    set = function(v) O.gEngine = v end,
    -- 'cylinder' on its own is wrong: plenty of models keep their modelling
    -- package's default names, and the Lotus 72D alone has 150 meshes called
    -- Cylinder_NNN that have nothing to do with an engine. The real part is
    -- spelled out instead.
    tokens = { 'engine', 'motore', 'cylinder_head', 'cylinderhead', 'crank',
               'piston', 'pulley', 'alternator', 'radiator', 'intercooler',
               'manifold', 'turbo', 'supercharger', 'airbox', 'air_box',
               'intake', 'header', 'sump', 'oil_cooler', 'oilcooler',
               'coolant' },
  },
  {
    id = 'exhaust', label = 'Exhaust',
    hint = 'Pipes, manifolds and silencers.',
    get = function() return O.gExhaust end,
    set = function(v) O.gExhaust = v end,
    tokens = { 'exhaust', 'scarico', 'muffler', 'silencer', 'downpipe',
               'tailpipe', 'catalyst', 'cat_back', 'terminale' },
  },
}

-- Checked before the keep words, and within a single name it wins. Every entry
-- here is a name that really does appear on cars in this install and really
-- would be caught by one of the keep words above.
local VETO = {
  -- lights: LIGHT_BRAKE, Taillights_Brake, FANALE_POSTERIORE
  'light', 'lamp', 'lens', 'fanale', 'faro', 'blinker', 'indicator', 'reflector',
  -- glass and mirrors
  'glass', 'window', 'windscreen', 'windshield', 'vetro', 'mirror', 'specchio',
  -- bodywork: MOTORHOOD is the one that matters
  'hood', 'bonnet', 'cofano', 'trunk', 'boot', 'door', 'porta', 'fender',
  'arch', 'bumper', 'paraurti', 'skirt', 'spoiler', 'wing', 'diffuser',
  'splitter', 'canard', 'roof', 'pillar', 'sill', 'panel', 'shell', 'chassis',
  -- interior: HANDBRAKE_ANIMATION, pedals, belts.
  -- 'steer' on its own is wrong here: it would also catch STEERINGARM_LF and
  -- the steering arms are running gear. AC's steering wheel is STEER_HR and
  -- STEER_LR, so those two forms are named instead.
  'interior', 'cockpit', 'seat', 'sedile', 'dash', 'cruscotto',
  -- 'lever' is out for the same reason: a suspension lever is a control arm,
  -- and g_Susp_ALever_LF is running gear. A gear lever has no keep word in it
  -- and is hidden by default anyway.
  'steer_hr', 'steer_lr', 'steering_wheel', 'steeringwheel', 'volante',
  'handbrake', 'pedal', 'knob', 'belt', 'harness', 'cage',
  'carpet', 'trim', 'door_card',
  -- the driver has its own switch
  'driver', 'pilot', 'helmet', 'glove', 'hans',
  -- instruments and CSP helper geometry: ARROW_TURBO, FLYCAM_L_0
  'flycam', 'camera', 'arrow', 'needle', 'gauge', 'dial', 'display', 'lcd',
  'digital', 'tachometer', 'speedo',
  -- Odds and ends. A word only belongs in this list if it has to beat a keep
  -- word; anything else is hidden by default anyway, and listing it here only
  -- creates false misses. So 'cap' is out (it sits inside "hubcap"), 'tow' is
  -- out (inside "shock_tower"), 'vent' and 'duct' are out so a brake duct is
  -- kept by its own brake word, and 'badge', 'logo', 'plate' and 'targa' are
  -- out so that Caliper_Badge_RF and a brake backing plate survive. 'trim',
  -- on the other hand, is needed: it contains "rim".
  'shadow', 'collider', 'damage', 'dirt',
  'antenna', 'wiper', 'tergi', 'horn', 'fuel', 'tank', 'grille', 'grill',
  'splash', 'mudflap', 'jack',
}

local DRIVER_WORDS = { 'driver', 'pilot', 'helmet', 'glove', 'hans', 'shift_anim' }

-- The structural rule.
--
-- Assetto Corsa will only spin a wheel that hangs under WHEEL_LF and friends,
-- so that layout is not a naming habit, it is a requirement of the format, and
-- it is worth more than any word in a mesh name. Every car checked in this
-- install follows it. So a mesh under one of these per-corner nodes is running
-- gear even if its own name trips a veto -- which is what rescues the Gram
-- Lights wheels, whose meshes are called Gramlights_57cr and would otherwise
-- be read as lamps.
local STD_NODE = {
  { word = 'wheel', group = 'wheels' },
  { word = 'tyre',  group = 'wheels' },
  { word = 'tire',  group = 'wheels' },
  { word = 'rim',   group = 'wheels' },
  { word = 'disc',  group = 'brakes' },
  { word = 'disk',  group = 'brakes' },
  { word = 'hub',   group = 'brakes' },
  { word = 'susp',  group = 'susp'   },
}

local CORNERS = { 'lf', 'rf', 'lr', 'rr' }

--------------------------------------------------------------------------------
-- State
--------------------------------------------------------------------------------

local S = {
  carRoot   = nil,
  allMeshes = nil,
  total     = 0,
  list      = {},     -- per mesh: name, lowerName, mat, why, group
  keep      = {},     -- per mesh: what the word lists decided
  groupCount = {},    -- group id -> how many meshes it is keeping
  force     = {},     -- per mesh: 'keep' / 'hide' / nil, set by hand in the list
  hiddenNow = 0,
  keptNow   = 0,
  applied   = false,  -- are meshes currently hidden by us
  ready     = false,
  err       = nil,
  carId     = '',
  ancestry  = true,   -- could parent names be read at all
  filter    = '',
  lastCheck = 0,
  autoScanned = false,
}

--------------------------------------------------------------------------------
-- Small UI helpers, in the house style
--------------------------------------------------------------------------------

local function dim(t)
  ui.pushStyleColor(ui.StyleColor.Text, rgbm(1, 1, 1, 0.45))
  ui.text(t)
  ui.popStyleColor()
end

local function dimWrapped(t)
  ui.pushStyleColor(ui.StyleColor.Text, rgbm(1, 1, 1, 0.45))
  ui.textWrapped(t)
  ui.popStyleColor()
end

local function colored(col, t)
  ui.pushStyleColor(ui.StyleColor.Text, col)
  ui.textWrapped(t)
  ui.popStyleColor()
end

--------------------------------------------------------------------------------
-- Judging a mesh
--------------------------------------------------------------------------------

local function hasToken(lower, tokens)
  for i = 1, #tokens do
    if lower:find(tokens[i], 1, true) then return tokens[i] end
  end
  return nil
end

-- One name, judged on its own. Returns 'keep' / 'hide' / nil, plus the word and
-- the group that decided it. A veto word beats a keep word inside one name.
local function judgeName(lower)
  local v = hasToken(lower, VETO)
  if v ~= nil then
    -- The driver switch overrides its own veto words, so ticking it brings the
    -- driver back without loosening anything else.
    if O.keepDriver and hasToken(lower, DRIVER_WORDS) ~= nil then
      return 'keep', v, 'driver'
    end
    return 'hide', v, nil
  end
  for gi = 1, #GROUPS do
    local g = GROUPS[gi]
    local t = hasToken(lower, g.tokens)
    if t ~= nil then
      -- A group that is switched off still decides -- it decides to hide. That
      -- is what makes unticking Suspension hide the whole SUSP_LF subtree
      -- rather than letting the car root have the last word.
      if g.get() then return 'keep', t, g.id end
      return 'hide', t, g.id
    end
  end
  return nil, nil, nil
end

-- Is this name one of Assetto Corsa's per-corner running-gear nodes? It has to
-- carry both a corner and a part word, so WHEEL_LF counts and FENDER_LF does
-- not. A vetoed name never counts, which keeps a mod's WHEEL_ARCH_LF as the
-- bodywork it is.
local function stdNodeGroup(lower)
  if hasToken(lower, VETO) ~= nil then return nil end
  local corner = false
  local tail = lower:sub(-2)
  for c = 1, #CORNERS do
    if tail == CORNERS[c] or lower:find('_' .. CORNERS[c], 1, true) ~= nil then
      corner = true
      break
    end
  end
  if not corner then return nil end
  for s = 1, #STD_NODE do
    if lower:find(STD_NODE[s].word, 1, true) ~= nil then return STD_NODE[s].group end
  end
  return nil
end

local function groupById(id)
  for gi = 1, #GROUPS do
    if GROUPS[gi].id == id then return GROUPS[gi] end
  end
  return nil
end

-- The mesh's own name, then each parent in turn. The nearest name that says
-- anything wins.
local function judgeMesh(i)
  local names = S.list[i].names

  -- The nearest per-corner running-gear node above this mesh, if any.
  local stdGroup, stdName = nil, nil
  for n = 2, #names do
    local g = stdNodeGroup(names[n])
    if g ~= nil then stdGroup, stdName = g, names[n]; break end
  end

  for n = 1, #names do
    local verdict, word, group = judgeName(names[n])
    if verdict ~= nil then
      -- A veto decided to hide this (group is nil for a veto), but it sits
      -- under a real wheel or suspension node. The structure wins, as long as
      -- that group is switched on.
      if verdict == 'hide' and group == nil and stdGroup ~= nil then
        local g = groupById(stdGroup)
        if g ~= nil and g.get() then
          return true, string.format('under "%s", over name "%s"', stdName, word),
                 stdGroup, stdName
        end
      end
      return verdict == 'keep',
             string.format('%s "%s"', n == 1 and 'name' or 'parent', word),
             group, names[n]
    end
  end
  return false, 'nothing in the name', nil, nil
end

local function classifyAll()
  S.keptNow = 0
  S.groupCount = {}
  for i = 1, S.total do
    local keep, why, group = judgeMesh(i)
    S.keep[i] = keep
    S.list[i].why = why
    S.list[i].group = group
    if keep then
      S.keptNow = S.keptNow + 1
      if group ~= nil then
        S.groupCount[group] = (S.groupCount[group] or 0) + 1
      end
    end
  end
end

--------------------------------------------------------------------------------
-- Scene
--------------------------------------------------------------------------------

-- Walks up from a mesh collecting parent names. Wrapped, because a car whose
-- meshes hang straight off the root hands back a parent with nothing readable
-- in it, and that must not take the app down with it.
local function namesFor(ref, ownName)
  local names = { (ownName or ''):lower() }
  local ok = pcall(function()
    local p = ref:getParent()
    local guard = 0
    while p ~= nil and p:size() > 0 and guard < 24 do
      local nm = p:name(1)
      if nm == nil or nm == '' then break end
      names[#names + 1] = nm:lower()
      p = p:getParent()
      guard = guard + 1
    end
  end)
  return names, ok
end

local function restoreAll()
  if S.allMeshes == nil then return end
  pcall(function()
    for i = 1, S.total do S.allMeshes:at(i):setVisible(true) end
  end)
  S.applied = false
  S.hiddenNow = 0
end

local function apply()
  if not S.ready or S.allMeshes == nil then return end
  if not O.isolate then
    restoreAll()
    return
  end
  local hid = 0
  local ok = pcall(function()
    for i = 1, S.total do
      local keep = S.keep[i]
      local f = S.force[i]
      if f == 'keep' then keep = true elseif f == 'hide' then keep = false end
      S.allMeshes:at(i):setVisible(keep)
      if not keep then hid = hid + 1 end
    end
  end)
  if not ok then
    S.err = 'Lost hold of the car model. Press Rescan.'
    return
  end
  S.hiddenNow = hid
  S.applied = true
end

local function scan()
  -- Put the old car back before letting go of it.
  restoreAll()

  S.list, S.keep, S.force = {}, {}, {}
  S.total, S.hiddenNow, S.keptNow = 0, 0, 0
  S.ready, S.err, S.ancestry = false, nil, true
  S.allMeshes, S.carRoot = nil, nil

  S.carRoot = ac.findNodes('carRoot:' .. CAR)
  if S.carRoot == nil or S.carRoot:empty() then
    S.err = 'Car root node not found. Are you in a session with a car loaded?'
    return
  end

  S.allMeshes = S.carRoot:findMeshes('?')
  if S.allMeshes == nil then
    S.err = 'This car handed over no meshes.'
    return
  end
  local n = S.allMeshes:size()
  local anyAncestry = false

  for i = 1, n do
    local rawName = S.allMeshes:name(i) or ('mesh ' .. i)
    local names, ok = namesFor(S.allMeshes:at(i), rawName)
    if ok and #names > 1 then anyAncestry = true end
    S.list[i] = {
      idx       = i,
      name      = rawName,
      lowerName = rawName:lower(),
      mat       = S.allMeshes:materialName(i) or '',
      names     = names,
    }
  end

  S.total = n
  S.ancestry = anyAncestry or n == 0
  S.carId = ac.getCarID(CAR) or ''
  S.ready = true
  classifyAll()
  apply()
end

local function reclassify()
  if not S.ready then return end
  classifyAll()
  apply()
end

--------------------------------------------------------------------------------
-- Keeping up with the session
--------------------------------------------------------------------------------

-- A new car means new meshes and new scene references: the ones held here point
-- at nothing, and the hidden flags went with the old model.
function simUpdate(dt)
  -- First scan waits for the car to exist rather than happening at load, so
  -- opening the app before the session is up does not leave it in an error.
  if not S.autoScanned and not S.ready then
    local probe = ac.findNodes('carRoot:' .. CAR)
    if probe ~= nil and not probe:empty() then
      S.autoScanned = true
      scan()
    end
    return
  end

  S.lastCheck = S.lastCheck + (dt or 0)
  if S.lastCheck < 0.5 then return end
  S.lastCheck = 0
  if not S.ready then return end
  local id = ac.getCarID(CAR) or ''
  if id ~= S.carId then scan() end
end

ac.onRelease(function()
  restoreAll()
end)

--------------------------------------------------------------------------------
-- Window
--------------------------------------------------------------------------------

local function groupRow(g)
  local on = g.get()
  if ui.checkbox(g.label, on) then
    g.set(not on)
    reclassify()
  end
  if ui.itemHovered() then ui.setTooltip(g.hint) end
  ui.sameLine(math.max(210, ui.availableSpaceX() - 34))
  dim(tostring((S.groupCount or {})[g.id] or 0))
end

local function meshList()
  local t, ch = ui.inputText('filter##hxwfilter', S.filter)
  if ch then S.filter = t end
  ui.sameLine()
  if ui.button('x##hxwclearfilter') then S.filter = '' end
  ui.sameLine()
  if ui.button('Clear overrides##hxwclearforce') then
    S.force = {}
    apply()
  end
  if ui.itemHovered() then ui.setTooltip('Drops every by-hand keep or hide and goes back to what the word lists say.') end

  dimWrapped('Click a mesh to force it the other way. Shown means visible.')
  local q = S.filter:lower()
  ui.childWindow('hxwmeshlist', vec2(-0.1, -0.1), function()
    for i = 1, S.total do
      local e = S.list[i]
      if q == '' or e.lowerName:find(q, 1, true) or e.mat:lower():find(q, 1, true) then
        local keep = S.keep[i]
        local f = S.force[i]
        if f == 'keep' then keep = true elseif f == 'hide' then keep = false end
        local mark = keep and '\u{25CF}' or '\u{25CB}'
        ui.pushStyleColor(ui.StyleColor.Text,
          keep and rgbm(0.45, 0.95, 0.55, 1) or rgbm(1, 1, 1, 0.38))
        local clicked = ui.selectable(string.format('%s %s%s', mark, e.name,
          f ~= nil and '  (by hand)' or ''), false)
        ui.popStyleColor()
        if clicked then
          -- Forcing it to the opposite of what it shows now.
          S.force[i] = keep and 'hide' or 'keep'
          -- Back to automatic if the override agrees with the word lists.
          if (S.force[i] == 'keep') == (S.keep[i] == true) then S.force[i] = nil end
          apply()
        end
        if ui.itemHovered() then
          ui.setTooltip(string.format('%s\nmaterial: %s\nkept by: %s\ngroup: %s',
            e.name, e.mat ~= '' and e.mat or '-', e.why or '-', e.group or '-'))
        end
      end
    end
  end)
end

function windowMain()
  ui.offsetCursorY(2)

  if S.err ~= nil then
    colored(rgbm(1, 0.42, 0.36, 1), S.err)
    if ui.button('Rescan##hxwrescanerr', vec2(-0.1, 26)) then scan() end
    return
  end

  if not S.ready then
    dim('Waiting for the car.')
    if ui.button('Scan the car##hxwscan', vec2(-0.1, 26)) then
      S.autoScanned = true
      scan()
    end
    return
  end

  -- The switch.
  local on = O.isolate
  ui.pushStyleColor(ui.StyleColor.Button,
    on and rgbm(0.16, 0.42, 0.24, 1) or rgbm(0.16, 0.19, 0.24, 1))
  ui.pushStyleColor(ui.StyleColor.ButtonHovered,
    on and rgbm(0.22, 0.54, 0.32, 1) or rgbm(0.23, 0.28, 0.35, 1))
  ui.pushStyleColor(ui.StyleColor.ButtonActive,
    on and rgbm(0.12, 0.32, 0.18, 1) or rgbm(0.11, 0.14, 0.18, 1))
  if ui.button((on and 'Isolation is ON -- click to show the whole car'
                    or 'Hide everything except the running gear') .. '##hxwtoggle',
               vec2(-0.1, 30)) then
    O.isolate = not O.isolate
    apply()
  end
  ui.popStyleColor(3)

  ui.offsetCursorY(3)
  if on then
    colored(rgbm(0.45, 0.95, 0.55, 1), string.format(
      'Showing %d of %d meshes, %d hidden.',
      S.total - S.hiddenNow, S.total, S.hiddenNow))
  else
    dim(string.format('%d meshes on this car. %d would stay visible.',
      S.total, S.keptNow))
  end

  ui.separator()
  ui.offsetCursorY(2)
  dim('What counts as running gear')

  for gi = 1, #GROUPS do
    groupRow(GROUPS[gi])
  end

  ui.offsetCursorY(2)
  if ui.checkbox('Keep the driver', O.keepDriver) then
    O.keepDriver = not O.keepDriver
    reclassify()
  end
  if ui.itemHovered() then ui.setTooltip('The driver model is hidden with everything else unless this is ticked.') end

  ui.offsetCursorY(4)
  if ui.button('Wheels only##hxwonlywheels', vec2(-0.1, 22)) then
    O.gWheels = true
    O.gBrakes, O.gSusp, O.gDrive, O.gEngine, O.gExhaust = false, false, false, false, false
    O.keepDriver = false
    reclassify()
  end
  if ui.itemHovered() then ui.setTooltip('Just the four wheels: tyres, rims and nothing else.') end

  if ui.button('Everything that turns or drives##hxwall', vec2(-0.1, 22)) then
    O.gWheels, O.gBrakes, O.gSusp = true, true, true
    O.gDrive, O.gEngine, O.gExhaust = true, true, true
    reclassify()
  end

  ui.offsetCursorY(4)
  ui.separator()
  ui.offsetCursorY(2)

  if not S.ancestry then
    colored(rgbm(0.94, 0.66, 0.23, 1),
      'Parent nodes could not be read on this car, so meshes are judged on '
      .. 'their own names only. Expect to use the list below.')
  end

  if ui.checkbox('Show the mesh list', O.showList) then
    O.showList = not O.showList
  end
  ui.sameLine()
  if ui.button('Rescan##hxwrescan', vec2(-0.1, 20)) then scan() end
  if ui.itemHovered() then ui.setTooltip('Reads the car again. Use it after changing car or if the car looks wrong.') end

  if O.showList then
    ui.offsetCursorY(2)
    meshList()
  else
    ui.offsetCursorY(2)
    dimWrapped('Visual only: the physics, the car files and your skin are '
      .. 'untouched, and everything comes back when isolation goes off.')
  end
end
