--========================================================--
-- Web HUD Sender | Assetto Corsa + Custom Shaders Patch
-- Posts car telemetry to a LOCAL server (webhud/server.py) ~20x a second,
-- so a browser page at http://localhost:8765 can display it.
-- Only one request is in flight at a time (CSP allows two at once).
--========================================================--

local storage = ac.storage({
  enabled = true,
  url = 'http://127.0.0.1:8765/telemetry',
  hz = 20,
})

local inFlight = false
local lastSend = 0
local sentCount = 0
local status = 'starting'
local lastError = nil

local function clamp(x, a, b) return math.max(a, math.min(b, x)) end

-- signed drift angle in degrees
local function driftAngle(car)
  local v = car.velocity
  local speed = math.sqrt(v.x * v.x + v.z * v.z)
  if speed < 2 then return 0 end
  local look = car.look
  local dot = (look.x * v.x + look.z * v.z) / (speed * math.sqrt(look.x * look.x + look.z * look.z))
  dot = clamp(dot, -1, 1)
  local ang = math.deg(math.acos(dot))
  if look.x * v.z - look.z * v.x < 0 then ang = -ang end
  return ang
end

function script.update(dt)
  if not storage.enabled or inFlight then return end
  local now = os.clock()
  if now - lastSend < 1 / storage.hz then return end

  local ok, err = pcall(function()
    local car = ac.getCar(0)
    if not car then return end
    lastSend = now

    local label = ac.getCarGearLabel(0) or tostring(car.gear)
    local body = string.format(
      '{"speed":%.1f,"rpm":%.0f,"limiter":%.0f,"gear":"%s","angle":%.1f,"gas":%.2f,"brake":%.2f,"car":"%s"}',
      car.speedKmh, car.rpm, car.rpmLimiter > 0 and car.rpmLimiter or 8000,
      label, driftAngle(car), car.gas, car.brake, (ac.getCarName(0) or ''):gsub('"', ''))

    inFlight = true
    web.post(storage.url, { ['Content-Type'] = 'application/json' }, body, function(e, response)
      inFlight = false
      if e and e ~= '' then
        status = 'ERROR: ' .. tostring(e)
      else
        sentCount = sentCount + 1
        status = 'sending OK'
      end
    end)
  end)
  if not ok and tostring(err) ~= lastError then
    lastError = tostring(err)
    ac.log('WebHUD ERROR: ' .. lastError)
    inFlight = false
  end
end

function windowMain()
  if lastError then ui.textWrapped('LUA ERROR: ' .. lastError) end
  if ui.checkbox('Send telemetry', storage.enabled) then storage.enabled = not storage.enabled end
  storage.hz = ui.slider('Updates per second', storage.hz, 5, 30, '%.0f')
  ui.text('Status: ' .. status)
  ui.text('Packets sent: ' .. sentCount)
  ui.textWrapped('Run webhud/start_webhud.bat, then open http://localhost:8765 in a browser.')
end
