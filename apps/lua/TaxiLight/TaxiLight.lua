
--========================================================--
-- TAXI ROOF LIGHT SYSTEM PRO v3.4
-- Assetto Corsa | Custom Shaders Patch
-- 3 LIGHTS: CENTRE + LEFT DOOR + RIGHT DOOR
--========================================================--

local lights = {nil, nil, nil}
local lastError = "None"

--========================================================--
-- SETTINGS
--========================================================--

local storage = ac.storage({

    active = true,
    showBox = true,
    smooth = true,

    -- Centre roof light position
    posX = 0.0,
    posY = 1.42,
    posZ = -0.15,

    -- Outside door light positions
    sideOffset = 1.05,
    sideHeight = 0.82,
    sidePosZ = 0.0,

    -- Direction: inward with slight downward tilt
    sideAimDown = 0.12,

    -- Side spotlight
    sideSpotAngle = 110.0,
    sideSpotSharpness = 0.25,

    -- Lighting
    radius = 6.0,
    brightness = 45.0,
    rangeGradient = 0.25,
    fadeAt = 250.0,

    -- Colour
    colorR = 0.15,
    colorG = 1.00,
    colorB = 0.25,

    -- Animation
    mode = 0,
    flashSpeed = 2.0,
    pulseFloor = 0.15,

    -- Roof sign
    boxWidth = 0.64,
    boxHeight = 0.10,
    boxDepth = 0.28
})

--========================================================--
-- ANIMATION
--========================================================--

local animation = {
    timer = 0.0,
    currentPower = 0.0,
    targetPower = 0.0
}

--========================================================--
-- COLOUR PRESETS
--========================================================--

local presets = {
    {name="Green",  r=0.15, g=1.00, b=0.25},
    {name="Amber",  r=1.00, g=0.55, b=0.05},
    {name="Red",    r=1.00, g=0.08, b=0.08},
    {name="Blue",   r=0.05, g=0.35, b=1.00},
    {name="White",  r=1.00, g=1.00, b=1.00},
    {name="Purple", r=0.65, g=0.12, b=1.00},
    {name="Cyan",   r=0.00, g=1.00, b=1.00},
    {name="Pink",   r=1.00, g=0.10, b=0.55},
    {name="Yellow", r=1.00, g=0.90, b=0.05},
    {name="Orange", r=1.00, g=0.25, b=0.00}
}

--========================================================--
-- HELPERS
--========================================================--

local function clamp(value, minimum, maximum)
    return math.max(minimum, math.min(maximum, value))
end

local function applyPreset(p)
    storage.colorR = p.r
    storage.colorG = p.g
    storage.colorB = p.b
end

local function normalizeVector(v)

    local length = math.sqrt(
        v.x * v.x +
        v.y * v.y +
        v.z * v.z
    )

    if length < 0.00001 then
        return vec3(0, -1, 0)
    end

    return vec3(
        v.x / length,
        v.y / length,
        v.z / length
    )
end

local function safeSet(object, property, value)

    return pcall(function()
        object[property] = value
    end)

end

--========================================================--
-- LIGHT POSITIONS
--========================================================--
-- 1 = CENTRE ROOF
-- 2 = LEFT OUTSIDE DOOR
-- 3 = RIGHT OUTSIDE DOOR
--========================================================--

local function getLightPosition(car, index)

    local x
    local y
    local z

    if index == 1 then

        -- Centre roof light

        x = storage.posX
        y = storage.posY
        z = storage.posZ

    elseif index == 2 then

        -- Outside left door

        x = storage.posX - storage.sideOffset
        y = storage.sideHeight
        z = storage.posZ + storage.sidePosZ

    else

        -- Outside right door

        x = storage.posX + storage.sideOffset
        y = storage.sideHeight
        z = storage.posZ + storage.sidePosZ

    end

    local localPosition = vec3(x, y, z)

    return car.transform:transformPoint(localPosition)

end

--========================================================--
-- LIGHT DIRECTIONS
--========================================================--
-- Left light points RIGHT, INTO LEFT DOOR.
-- Right light points LEFT, INTO RIGHT DOOR.
--========================================================--

local function getLightDirection(car, index)

    local side = normalizeVector(car.side)
    local up = normalizeVector(car.up)

    -- Centre roof light points downward

    if index == 1 then

        return vec3(
            -up.x,
            -up.y,
            -up.z
        )

    end

    local downward = clamp(
        storage.sideAimDown,
        0.0,
        0.75
    )

    local inward = math.sqrt(
        1.0 - downward * downward
    )

    local direction

    if index == 2 then

        -- LEFT:
        -- The car's left side is negative side direction.
        -- To illuminate that door, aim positive side.

        direction =
            side * inward -
            up * downward

    else

        -- RIGHT:
        -- Aim negative side towards passenger door.

        direction =
            side * -inward -
            up * downward

    end

    return normalizeVector(direction)

end

--========================================================--
-- CREATE LIGHTS
--========================================================--

local function createLight(index)

    if lights[index] ~= nil then
        return true
    end

    local ok, result = pcall(function()

        return ac.LightSource(ac.LightType.Regular)

    end)

    if not ok or not result then

        lastError =
            "Light " .. index .. " creation: " ..
            tostring(result)

        return false

    end

    lights[index] = result

    safeSet(result, "shadows", false)
    safeSet(result, "fadeSmooth", 50)

    return true

end

local function ensureLights()

    for i = 1, 3 do

        if not createLight(i) then
            return false
        end

    end

    lastError = "None"

    return true

end

--========================================================--
-- DESTROY LIGHTS
--========================================================--

local function destroyLights()

    for i = 1, 3 do

        if lights[i] ~= nil then

            pcall(function()
                lights[i]:dispose()
            end)

            lights[i] = nil

        end

    end

end

--========================================================--
-- LIGHT COLOUR
--========================================================--

local function setLightColour(index, r, g, b, power)

    local target = lights[index]

    if target == nil then
        return false
    end

    local ok, err = pcall(function()

        -- RGB is retained from the working version.

        target.color = rgb(
            r * power,
            g * power,
            b * power
        )

    end)

    if not ok then

        lastError =
            "Colour error " .. index .. ": " ..
            tostring(err)

        return false

    end

    return true

end

--========================================================--
-- ANIMATION ENGINE
--========================================================--

local function calculateWave(dt)

    if storage.mode == 0 then
        return 1.0
    end

    animation.timer = animation.timer + dt

    local speed = clamp(storage.flashSpeed, 0.2, 12.0)

    -- FLASH

    if storage.mode == 1 then

        local phase = (animation.timer * speed) % 1.0

        return phase < 0.5 and 1.0 or 0.0

    end

    -- PULSE

    if storage.mode == 2 then

        local wave =
            (math.sin(animation.timer * speed * math.pi * 2.0) + 1.0) * 0.5

        local floorValue = clamp(
            storage.pulseFloor,
            0.0,
            0.8
        )

        return floorValue + (1.0 - floorValue) * wave

    end

    return 1.0

end

--========================================================--
-- UPDATE ALL LIGHTS
--========================================================--

function script.update(dt)

    dt = clamp(tonumber(dt) or 0.0, 0.0, 0.1)

    local car = ac.getCar(0)

    if not car then

        destroyLights()

        animation.currentPower = 0.0
        animation.targetPower = 0.0

        return

    end

    -- ENABLE

    if storage.active then

        if not ensureLights() then
            return
        end

        animation.targetPower = calculateWave(dt)

    else

        animation.targetPower = 0.0

        if lights[1] == nil then
            animation.currentPower = 0.0
            return
        end

    end

    -- SMOOTH ANIMATION

    if storage.smooth then

        local blend = 1.0 - math.exp(-12.0 * dt)

        animation.currentPower =
            animation.currentPower +
            (animation.targetPower - animation.currentPower) * blend

    else

        animation.currentPower = animation.targetPower

    end

    -- DISABLE AFTER FADE

    if not storage.active and animation.currentPower < 0.002 then

        animation.currentPower = 0.0

        destroyLights()

        return

    end

    -- SHARED SETTINGS

    local brightness = clamp(
        storage.brightness,
        1.0,
        120.0
    )

    local power =
        brightness *
        (1.0 + brightness * 0.035) *
        animation.currentPower

    local r = clamp(storage.colorR, 0.0, 1.0)
    local g = clamp(storage.colorG, 0.0, 1.0)
    local b = clamp(storage.colorB, 0.0, 1.0)

    local radius = clamp(storage.radius, 1.0, 25.0)

    -- UPDATE CENTRE, LEFT AND RIGHT

    for i = 1, 3 do

        local target = lights[i]

        if target ~= nil then

            local ok, err = pcall(function()

                -- POSITION OUTSIDE THE DOORS

                target.position = getLightPosition(car, i)

                -- AIM INTO THE DOORS

                target.direction = getLightDirection(car, i)

                -- CENTRE LIGHT

                if i == 1 then

                    target.spot = 0

                else

                    -- LEFT / RIGHT SPOTLIGHTS

                    target.spot = clamp(
                        storage.sideSpotAngle,
                        20.0,
                        170.0
                    )

                    target.spotSharpness = clamp(
                        storage.sideSpotSharpness,
                        0.0,
                        1.0
                    )

                end

                -- RANGE

                target.range = radius

                target.rangeGradientOffset = clamp(
                    storage.rangeGradient,
                    0.0,
                    0.9
                )

                target.fadeAt = clamp(
                    storage.fadeAt,
                    50.0,
                    500.0
                )

            end)

            if not ok then

                lastError =
                    "Light " .. i .. ": " ..
                    tostring(err)

            else

                setLightColour(i, r, g, b, power)

            end

        end

    end

end

--========================================================--
-- ROOF SIGN DEBUG BOX
--========================================================--

function drawRoofSign(dt)

    if not storage.showBox then
        return
    end

    local car = ac.getCar(0)

    if not car then
        return
    end

    local localOffset = vec3(
        storage.posX,
        storage.posY,
        storage.posZ
    )

    local worldPos = car.transform:transformPoint(localOffset)

    local intensity = storage.active
        and (0.45 + animation.currentPower * 0.45)
        or 0.20

    local signColour = rgbm(
        storage.colorR * intensity,
        storage.colorG * intensity,
        storage.colorB * intensity,
        1.0
    )

    local halfSize = vec3(
        storage.boxWidth * 0.5,
        storage.boxHeight * 0.5,
        storage.boxDepth * 0.5
    )

    pcall(function()

        render.setBlendMode(render.BlendMode.AlphaBlend)
        render.setCullMode(render.CullMode.None)

        render.debugBox(
            worldPos - halfSize,
            worldPos + halfSize,
            signColour
        )

    end)

end

--========================================================--
-- CLEANUP
--========================================================--

function script.onUnload()

    destroyLights()

end

--========================================================--
-- UI HELPERS
--========================================================--

local function sectionHeader(title)

    ui.offsetCursorY(10)
    ui.text(title)
    ui.separator()

end

local function resetPosition()

    storage.posX = 0.0
    storage.posY = 1.42
    storage.posZ = -0.15

    storage.sideOffset = 1.05
    storage.sideHeight = 0.82
    storage.sidePosZ = 0.0
    storage.sideAimDown = 0.12

end

local function resetLighting()

    storage.radius = 6.0
    storage.brightness = 45.0

    storage.rangeGradient = 0.25
    storage.fadeAt = 250.0

    storage.sideSpotAngle = 110.0
    storage.sideSpotSharpness = 0.25

    applyPreset(presets[1])

end

local function resetAll()

    resetPosition()
    resetLighting()

    storage.active = true
    storage.showBox = true
    storage.smooth = true

    storage.mode = 0
    storage.flashSpeed = 2.0
    storage.pulseFloor = 0.15

    storage.boxWidth = 0.64
    storage.boxHeight = 0.10
    storage.boxDepth = 0.28

    animation.timer = 0.0
    animation.currentPower = 0.0
    animation.targetPower = 0.0

end

--========================================================--
-- MAIN WINDOW
--========================================================--

function windowMain(dt)

    ui.text("TAXI ROOF LIGHT SYSTEM PRO")
    ui.text("VERSION 3.4 - OUTSIDE DOOR LIGHTS")

    ui.separator()

    -- STATUS

    sectionHeader("LIVE STATUS")

    local count = 0

    for i = 1, 3 do

        if lights[i] ~= nil then
            count = count + 1
        end

    end

    ui.text("Lights Created: " .. count .. " / 3")

    ui.text("Centre Roof: " ..
        (lights[1] ~= nil and "ON" or "OFF"))

    ui.text("Left Outside Door: " ..
        (lights[2] ~= nil and "ON" or "OFF"))

    ui.text("Right Outside Door: " ..
        (lights[3] ~= nil and "ON" or "OFF"))

    ui.text("Animation: " ..
        (storage.mode == 0 and "SOLID"
        or storage.mode == 1 and "FLASH"
        or "PULSE"))

    if lastError ~= "None" then
        ui.text("ERROR: " .. lastError)
    end

    -- SYSTEM

    sectionHeader("SYSTEM")

    if ui.checkbox("Enable All Lights", storage.active) then
        storage.active = not storage.active
    end

    if ui.checkbox("Show Roof Debug Box", storage.showBox) then
        storage.showBox = not storage.showBox
    end

    if ui.checkbox("Smooth Transitions", storage.smooth) then
        storage.smooth = not storage.smooth
    end

    -- COLOUR

    sectionHeader("COLOUR CUSTOMISATION")

    local pickerColour = rgb(
        storage.colorR,
        storage.colorG,
        storage.colorB
    )

    if ui.colorPicker(
        "##taxiColour",
        pickerColour,
        ui.ColorPickerFlags.NoAlpha
    ) then

        storage.colorR = pickerColour.r
        storage.colorG = pickerColour.g
        storage.colorB = pickerColour.b

    end

    ui.text("COLOUR PRESETS")

    for i, p in ipairs(presets) do

        if i ~= 1 and i ~= 6 then
            ui.sameLine()
        end

        if ui.button(p.name) then
            applyPreset(p)
        end

    end

    -- LIGHTING

    sectionHeader("LIGHTING SETTINGS")

    storage.radius = ui.slider(
        "##radius",
        storage.radius,
        1.0,
        25.0,
        "Radius: %.1f m"
    )

    storage.brightness = ui.slider(
        "##brightness",
        storage.brightness,
        1.0,
        120.0,
        "Brightness: %.1f"
    )

    storage.rangeGradient = ui.slider(
        "##gradient",
        storage.rangeGradient,
        0.0,
        0.9,
        "Falloff: %.2f"
    )

    storage.fadeAt = ui.slider(
        "##fade",
        storage.fadeAt,
        50.0,
        500.0,
        "Draw Distance: %.0f m"
    )

    -- ANIMATION

    sectionHeader("ANIMATION")

    if ui.button("SOLID") then
        storage.mode = 0
        animation.timer = 0.0
    end

    ui.sameLine()

    if ui.button("FLASH") then
        storage.mode = 1
        animation.timer = 0.0
    end

    ui.sameLine()

    if ui.button("PULSE") then
        storage.mode = 2
        animation.timer = 0.0
    end

    storage.flashSpeed = ui.slider(
        "##speed",
        storage.flashSpeed,
        0.2,
        12.0,
        "Speed: %.1f Hz"
    )

    if storage.mode == 2 then

        storage.pulseFloor = ui.slider(
            "##floor",
            storage.pulseFloor,
            0.0,
            0.8,
            "Minimum Brightness: %.2f"
        )

    end

    -- ROOF POSITION

    sectionHeader("CENTRE ROOF LIGHT")

    storage.posX = ui.slider(
        "##posX",
        storage.posX,
        -1.5,
        1.5,
        "Roof X: %.2f m"
    )

    storage.posY = ui.slider(
        "##posY",
        storage.posY,
        0.5,
        3.0,
        "Roof Height: %.2f m"
    )

    storage.posZ = ui.slider(
        "##posZ",
        storage.posZ,
        -2.0,
        2.0,
        "Roof Forward / Back: %.2f m"
    )

    -- SIDE LIGHT POSITION

    sectionHeader("OUTSIDE DOOR LIGHT POSITIONS")

    storage.sideOffset = ui.slider(
        "##sideOffset",
        storage.sideOffset,
        0.65,
        2.0,
        "Distance Outside Car: %.2f m"
    )

    storage.sideHeight = ui.slider(
        "##sideHeight",
        storage.sideHeight,
        0.3,
        1.5,
        "Door Light Height: %.2f m"
    )

    storage.sidePosZ = ui.slider(
        "##sidePosZ",
        storage.sidePosZ,
        -2.0,
        2.0,
        "Door Position Forward / Back: %.2f m"
    )

    -- AIMING

    sectionHeader("INWARD DOOR AIMING")

    storage.sideAimDown = ui.slider(
        "##aimDown",
        storage.sideAimDown,
        0.0,
        0.75,
        "Downward Aim: %.2f"
    )

    storage.sideSpotAngle = ui.slider(
        "##spotAngle",
        storage.sideSpotAngle,
        20.0,
        170.0,
        "Spotlight Angle: %.0f degrees"
    )

    storage.sideSpotSharpness = ui.slider(
        "##spotSharpness",
        storage.sideSpotSharpness,
        0.0,
        1.0,
        "Beam Sharpness: %.2f"
    )

    -- SIGN

    sectionHeader("ROOF SIGN DIMENSIONS")

    storage.boxWidth = ui.slider(
        "##boxW",
        storage.boxWidth,
        0.1,
        2.0,
        "Width: %.2f m"
    )

    storage.boxHeight = ui.slider(
        "##boxH",
        storage.boxHeight,
        0.02,
        0.6,
        "Height: %.2f m"
    )

    storage.boxDepth = ui.slider(
        "##boxD",
        storage.boxDepth,
        0.05,
        1.2,
        "Depth: %.2f m"
    )

    -- TOOLS

    sectionHeader("TOOLS")

    if ui.button("RESET POSITION") then
        resetPosition()
    end

    ui.sameLine()

    if ui.button("RESET LIGHTING") then
        resetLighting()
    end

    if ui.button("RESET ALL SETTINGS") then
        resetAll()
    end

end
