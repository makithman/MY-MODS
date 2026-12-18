
--------
-- KirbyCam chase cam v1.0b-public
-- XHOMAS Drift Tilt & Throttle FOV Edition
-- Original base by KirbyCam & x4fab
--------

--------------------------------------------------
-- USER SETTINGS
--------------------------------------------------

local OPT_baseFOV = 75

-- Original speed-based FOV
local OPT_dynamicFOV = false
local OPT_fovGain = 11

--------------------------------------------------
-- NEW: THROTTLE FOV
--------------------------------------------------

local OPT_throttleFOV = true

-- Additional FOV at 100% throttle
local OPT_throttleFOVGain = 11

-- Smooth throttle response
local OPT_throttleFOVAttack = 5
local OPT_throttleFOVRelease = 5

--------------------------------------------------
-- DRIFT FRAMING & SWING
--------------------------------------------------

local OPT_driftOffset = 1.2
local OPT_driftOffsetSpeed = 14
local OPT_driftZoom = 0.6
local OPT_chaseStiffness = 16

--------------------------------------------------
-- NEW: DRIFT TILT
--------------------------------------------------

-- Maximum camera tilt in degrees
local OPT_driftTilt = 0.0

-- Higher = faster tilt response
local OPT_driftTiltSpeed = 5

-- Slip (sin of drift angle) at which tilt/FOV reach full strength.
-- Lower = reaches max at a smaller angle.
local OPT_driftFullSlip = 0.55

--------------------------------------------------
-- NEW: DRIFT ANGLE FOV
--------------------------------------------------

local OPT_driftFOV = true

-- Extra FOV at full drift angle
local OPT_driftFOVGain = 25

-- Higher = faster FOV response
local OPT_driftFOVSpeed = 8

-- Speed at which full drift tilt becomes available (m/s)
local OPT_driftTiltStartSpeed = 10

--------------------------------------------------
-- DYNAMIC EFFECTS
--------------------------------------------------

local OPT_gForceEffects = 1.0
local OPT_rollMultiplier = 1.0
local OPT_speedShake = 0.15

--------------------------------------------------
-- INTERNAL CAMERA STATE
--------------------------------------------------

local carVelocity = smoothing(vec3(), OPT_chaseStiffness)
local carVelocityRaw = vec3(0, 0, 0)

local carAccel = vec3(0, 0, 0)
local carAccelFx = vec3(0, 0, 0)
local carAccelFy = vec3(0, 0, 0)

local camPitch = 0
local camDirLowSpeed = vec3()

local carSpeedSmooth = smoothing(0, 32)

local lookDirection = 0
local lookPitch = 0

local calculateVelocityHere = true
local lastCarPos = vec3()

local wheelbase = 0
local cgHeight = 0

local rollAdd = 0
local flag = false

local wheelCenter = vec3(0, 0, 0)
local wheelCenterFlat = vec3()
local wheelCenterOffset = 0

local driftOffsetSmooth = 0
local driftZoomSmooth = 0

local shakePhase = 0

-- NEW EFFECT STATES
local driftTiltSmooth = 0
local driftFOVSmooth = 0
local throttleSmooth = 0

--------------------------------------------------
-- MAIN CAMERA UPDATE
--------------------------------------------------

function update(dt, cameraIndex)

  -- Read CSP camera settings
  local cameraParameters = ac.getCameraParameters(cameraIndex)

  local baseDistance = cameraParameters.distance
  local baseHeight = cameraParameters.height

  local userPitchDeg = cameraParameters.pitch

  ------------------------------------------------
  -- THROTTLE INPUT FOR FOV
  ------------------------------------------------

  local carState = ac.getCar(0)

  local throttleInput = carState and carState.gas or 0

  throttleInput = math.saturate(throttleInput)

  -- Smooth throttle rise and release separately
  local throttleResponse =
    throttleInput > throttleSmooth
    and OPT_throttleFOVAttack
    or OPT_throttleFOVRelease

  throttleSmooth = math.lerp(
    throttleSmooth,
    throttleInput,
    math.saturate(dt * throttleResponse)
  )

  ------------------------------------------------
  -- G-FORCE
  ------------------------------------------------

  local gForce = ac.getCarGForces()

  if ac.isInReplayMode() then
    gForce = vec3(gForce.x, -gForce.y, gForce.z)
  end

  carAccel:set(
    math.lerp(
      carAccel,
      gForce,
      math.saturate(dt * 2)
    )
  )

  carAccelFx:set(
    math.lerp(
      carAccelFx,
      gForce,
      math.saturate(dt * 30)
    )
  )

  carAccelFy:set(
    math.lerp(
      carAccelFy,
      gForce,
      math.saturate(dt * 2)
    )
  )

  ------------------------------------------------
  -- CAR GEOMETRY
  ------------------------------------------------

  local carUp = ac.getCarUp()
  local carPos = ac.getCarPosition()

  -- Calculate wheelbase and geometric centre once
  if (not flag) or (wheelbase == 0) then

    local tyreFLPos = carPos - ac.getTyrePosition(1)
    local tyreRLPos = carPos - ac.getTyrePosition(3)

    wheelbase = (
      tyreFLPos - tyreRLPos
    ):length() / 2

    wheelCenter:set(0, 0, 0)

    for i = 1, 4 do
      wheelCenter = wheelCenter + ac.getTyrePosition(i)
    end

    wheelCenter = wheelCenter / 4

    wheelCenter = carPos - wheelCenter

    wheelCenterFlat = vec3(
      wheelCenter.x,
      0,
      wheelCenter.z
    )

    local centerDir = ac.getCarDirection():dot(
      wheelCenter:normalize()
    )

    wheelCenterOffset =
      wheelCenterFlat:length() * math.sign(-centerDir)

    cgHeight = ac.getCGHeight()

    flag = true
  end

  ------------------------------------------------
  -- CAR DIRECTION
  ------------------------------------------------

  local carDir = vec3()
  carDir:set(ac.getCarDirection())

  -- Anchor pivot to ground-level centre of wheelbase
  carPos = carPos
    - cgHeight * carUp
    + wheelCenterOffset * carDir

  local carDirFlat = vec3(
    carDir.x,
    0,
    carDir.z
  ):normalize()

  local carRight = math.cross(
    carDir,
    carUp
  ):normalize()

  local carRightFlat = vec3(
    carRight.x,
    0,
    carRight.z
  ):normalize()

  local carAngle = math.atan2(
    carDir.z,
    carDir.x
  )

  local carPitch = math.asin(
    math.clamp(-carDir.y, -1, 1)
  )

  ------------------------------------------------
  -- VELOCITY TRACKING
  ------------------------------------------------

  if calculateVelocityHere then

    if lastCarPos ~= carPos then

      local delta = lastCarPos - carPos
      local deltaLength = #delta

      if deltaLength > 5 then
        delta = delta / deltaLength * 5
      end

      carVelocityRaw = (
        -delta / math.max(dt, 0.0001)
      )

      carVelocity:update(carVelocityRaw)

      lastCarPos = carPos

      local carSpeed = carVelocityRaw:length()

      carSpeedSmooth:update(carSpeed)
    end

  else

    carVelocity:updateIfNew(
      ac.getCarVelocity()
    )

  end

  ------------------------------------------------
  -- CAMERA SPEED
  ------------------------------------------------

  local speedBlend = math.saturate(
    carSpeedSmooth.val - 1
  )

  local cameraDir = vec3(
    carVelocity.val.x,
    carVelocity.val.y,
    carVelocity.val.z
  ):normalize()

  ------------------------------------------------
  -- SLOPE PITCH TRACKING
  ------------------------------------------------

  camPitch = math.lerp(
    camPitch,

    math.lerp(
      carPitch,
      math.asin(
        math.clamp(cameraDir.y, -1, 1)
      ),
      speedBlend
    ),

    math.saturate(dt * 2)
  )

  camDirLowSpeed:set(
    math.lerp(
      camDirLowSpeed,

      math.lerp(
        carDir * math.max(1, carVelocityRaw:length()),

        vec3(
          carVelocity.val.x,
          0,
          carVelocity.val.z
        ),

        speedBlend
      ),

      math.saturate(dt * OPT_chaseStiffness)
    )
  )

  cameraDir:set(
    camDirLowSpeed:normalize()
  )

  ------------------------------------------------
  -- CAMERA UP
  ------------------------------------------------

  local cameraUp = (
    carUp - math.project(carUp, carRightFlat)
  ):normalize()

  cameraDir:rotate(
    quat.fromAngleAxis(
      math.lerp(0, camPitch, speedBlend),

      math.cross(
        cameraDir,
        cameraUp
      ):normalize()
    )
  )

  local cameraRight = math.cross(
    cameraDir,
    cameraUp
  ):normalize()

  ------------------------------------------------
  -- LOOK LEFT / RIGHT / BACK
  ------------------------------------------------

  local joystickLook = ac.getJoystickLook()

  local targetLookDir =

    (ac.looksLeft() and ac.looksRight()
      or ac.looksBehind()) and -2

    or ac.looksLeft() and 1

    or ac.looksRight() and -1

    or (
      joystickLook ~= nil
      and joystickLook.y < -0.5
    ) and -2

    or (
      joystickLook ~= nil
      and -joystickLook.x
    )

    or 0

  lookDirection = math.lerp(
    lookDirection,
    targetLookDir,
    math.saturate(dt * 10)
  )

  lookPitch = math.lerp(
    lookPitch,

    (
      joystickLook ~= nil
      and joystickLook.y > -0.5
      and -joystickLook.y
      or 0
    ) * math.pi / 4,

    math.saturate(dt * 10)
  )

  cameraDir:rotate(
    quat.fromAngleAxis(
      lookDirection * math.pi / 2,
      vec3(0, 1, 0)
    )
  )

  cameraDir:rotate(
    quat.fromAngleAxis(
      lookPitch,
      cameraRight
    )
  )

  cameraRight = math.cross(
    cameraDir,
    cameraUp
  ):normalize()

  ------------------------------------------------
  -- DRIFT METRICS
  ------------------------------------------------

  local velocityAngle = math.atan2(
    cameraDir.z,
    cameraDir.x
  )

  local velocityPitch = math.asin(
    math.clamp(-cameraDir.y, -1, 1)
  )

  local diffAngle = velocityAngle - carAngle

  local absSlip = math.abs(
    math.sin(diffAngle)
  )

  local lookActiveFade = 1 - math.saturate(
    math.abs(lookDirection)
  )

  ------------------------------------------------
  -- NEW: DRIFT TILT
  ------------------------------------------------

  -- Drift tilt follows the signed sliding angle
  -- and fades at low speed and during player look.

  local driftSpeedFactor = math.saturate(
    carSpeedSmooth.val /
    math.max(0.1, OPT_driftTiltStartSpeed)
  )

  local driftTiltStrength = math.saturate(
    absSlip / OPT_driftFullSlip
  )

  local targetDriftTilt =

    math.sin(diffAngle)

    * OPT_driftTilt

    * driftTiltStrength

    * driftSpeedFactor

    * lookActiveFade

  -- Smooth the camera banking independently
  driftTiltSmooth = math.lerp(
    driftTiltSmooth,
    targetDriftTilt,
    math.saturate(dt * OPT_driftTiltSpeed)
  )

  ------------------------------------------------
  -- FOV: SPEED + THROTTLE
  ------------------------------------------------

  -- Original optional speed FOV
  local speedFOVAdd =
    OPT_dynamicFOV
    and (
      OPT_fovGain
      * math.sin(
        math.atan(carSpeedSmooth.val / 50)
      )
    )
    or 0

  -- NEW: throttle-based FOV
  local throttleFOVAdd =
    OPT_throttleFOV
    and (
      throttleSmooth * OPT_throttleFOVGain
    )
    or 0

  -- NEW: drift-angle FOV (bigger angle = wider FOV)
  local targetDriftFOV =
    OPT_driftFOV
    and (
      driftTiltStrength
      * OPT_driftFOVGain
      * driftSpeedFactor
      * lookActiveFade
    )
    or 0

  driftFOVSmooth = math.lerp(
    driftFOVSmooth,
    targetDriftFOV,
    math.saturate(dt * OPT_driftFOVSpeed)
  )

  -- Combine all effects
  local fovAdd =
    speedFOVAdd + throttleFOVAdd + driftFOVSmooth

  ------------------------------------------------
  -- DRIFT ZOOM
  ------------------------------------------------

  local targetDriftZoom =
    absSlip
    * OPT_driftZoom
    * math.saturate(carSpeedSmooth.val / 8)
    * lookActiveFade

  driftZoomSmooth = math.lerp(
    driftZoomSmooth,
    targetDriftZoom,
    math.saturate(dt * 4)
  )

  ------------------------------------------------
  -- CAMERA DISTANCE
  ------------------------------------------------

  local gForcePullback = (

    (
      math.sin(
        math.atan(1.5 * carAccel.z - 0.258)
      ) + 0.25
    ) * 0.35

  ) * OPT_gForceEffects

  local fxDistance = math.max(
    0.5,

    baseDistance
    + wheelbase
    + gForcePullback
    + driftZoomSmooth
    - (fovAdd * 0.02)
  )

  ------------------------------------------------
  -- CAMERA HEIGHT
  ------------------------------------------------

  local vertFx = (

    math.sin(
      math.atan(-carAccelFy.y)
    ) * 0.45

    +

    math.sin(
      math.atan(-carAccelFx.y)
    ) * 0.1
    * (carSpeedSmooth.val / 100)

  ) * OPT_gForceEffects

  ------------------------------------------------
  -- TRACK BANKING HEIGHT
  ------------------------------------------------

  local rollAngle = -math.atan2(

    math.cross(
      carRight,
      carRightFlat
    ):dot(carDir),

    carRight:dot(carRightFlat)
  )

  local rollClamped = math.clamp(
    math.abs(rollAngle),
    0,
    0.785
  )

  local rollRange = rollClamped / 0.785

  rollAdd = math.lerp(
    rollAdd,

    (baseHeight * 0.5)
    * math.tan(
      math.smootherstep(rollRange) * 0.785
    ),

    math.saturate(dt * 4)
  )

  ------------------------------------------------
  -- DRIFT LATERAL FRAMING
  ------------------------------------------------

  local targetDriftOffset =

    -math.sin(diffAngle)
    * OPT_driftOffset
    * math.saturate(carSpeedSmooth.val / 5)
    * lookActiveFade

  driftOffsetSmooth = math.lerp(
    driftOffsetSmooth,
    targetDriftOffset,
    math.saturate(dt * OPT_driftOffsetSpeed)
  )

  ------------------------------------------------
  -- ORIGINAL HIGH-SPEED SHAKE
  ------------------------------------------------

  shakePhase = shakePhase + dt * (
    25 + carSpeedSmooth.val * 0.4
  )

  local speedFactor = math.saturate(
    (carSpeedSmooth.val - 15) / 60
  )

  local shakeOffset = vec3(

    math.sin(shakePhase * 1.3),

    math.cos(shakePhase * 1.7),

    0

  ) * (
    0.015 * OPT_speedShake * speedFactor
  )

  ------------------------------------------------
  -- FINAL CAMERA POSITION
  ------------------------------------------------

  ac.Camera.position =

    carPos

    + math.sin(diffAngle)
      * math.cos(velocityPitch)
      * carRightFlat
      * -fxDistance

    + math.cos(diffAngle)
      * math.cos(velocityPitch)
      * carDirFlat
      * -fxDistance

    + math.sin(velocityPitch)
      * vec3(0, 1, 0)
      * fxDistance

    + cameraUp * (
      baseHeight + cgHeight
    )

    + carUp * (
      rollAdd + vertFx
    )

    + carRight
      * math.sin(math.atan(carAccel.x))
      * -(wheelbase / 8)
      * OPT_gForceEffects

    + cameraRight * driftOffsetSmooth

    + cameraRight * shakeOffset.x

    + cameraUp * shakeOffset.y

  ------------------------------------------------
  -- FINAL CAMERA DIRECTION
  ------------------------------------------------

  local gPitchCompensation = -math.atan(
    vertFx / math.max(1.0, fxDistance)
  )

  cameraDir:rotate(
    quat.fromAngleAxis(
      gPitchCompensation,
      cameraRight
    )
  )

  -- CSP pitch slider
  cameraDir:rotate(
    quat.fromAngleAxis(
      math.radians(-userPitchDeg),
      cameraRight
    )
  )

  ac.Camera.direction = cameraDir

  ------------------------------------------------
  -- HORIZON ROLL + NEW DRIFT TILT
  ------------------------------------------------

  local whatsUp = vec3(0, 1, 0)

  -- Original lateral G-force banking
  local gForceBankAngle = math.radians(
    math.sin(math.atan(2 * carAccel.x))
    * -2.2
    * OPT_rollMultiplier
  )

  -- Combine original banking with drift tilt
  local bankAngle =
    gForceBankAngle
    + math.radians(driftTiltSmooth)

  whatsUp:rotate(
    quat.fromAngleAxis(
      bankAngle,
      carDirFlat
    )
  )

  ac.Camera.up = whatsUp

  ------------------------------------------------
  -- FINAL FOV
  ------------------------------------------------

  ac.Camera.fov = OPT_baseFOV + fovAdd

end
