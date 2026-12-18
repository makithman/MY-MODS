-- Online edition: read car telemetry without acquiring vehicle controls.
return function(C)
  C.telemetry = {rpm=0,idleRPM=850,limiterRPM=7000,launchRPM=2300,kickRPM=3900,
    gas=0,brake=0,rawClutch=1,steer=0,slipAngle=0,speed=0,gear=0,gearCount=0,
    builtInAutoClutch=false,clutchOverrideActive=false,
    accelerationX=0,accelerationY=0,accelerationZ=0}
  C.clutchCommand,C.clutchTarget,C.rpmTrend=1,1,0
  C.clutchStatus,C.clutchStatusKind='Online: manual controls','idle'
  C.autoGearStatus='Manual gearing'
  C.launchControlArmed,C.launchControlReady=false,false
  C.gearIsolationActive,C.gearIsolationRemaining=false,0
  C.gearIsolationHeldThrottle=0
  function C.copyDefaultsWithPrefix(prefix)
    for key,value in pairs(C.DEFAULTS) do
      if key:sub(1,#prefix)==prefix then C.settings[key]=value end
    end
  end
  function C.enforceOnlineMode()
    for key,value in pairs(C.DEFAULTS) do
      if type(value)=='boolean' and (key:match('^clutch') or key:match('^autoGear')
          or key:match('^launch')) then C.settings[key]=false end
    end
    if C.settings.uiPage==2 or C.settings.uiPage==6 then C.settings.uiPage=1 end
    C.controlsOverride=nil
  end
  function C.rpmBounds(car)
    local idle=C.Math.finiteNumber(car.rpmMinimum,850)
    if idle<400 then idle=850 end
    local limiter=C.Math.finiteNumber(car.rpmLimiter,7000)
    if limiter<idle+1200 then limiter=math.max(7000,idle+1200) end
    return idle,limiter
  end
  function C.updateOnlineTelemetry(dt,car)
    C.enforceOnlineMode()
    local t=C.telemetry
    if not car then
      for key,value in pairs(t) do
        if type(value)=='number' then t[key]=0 end
      end
      t.rawClutch,t.idleRPM,t.limiterRPM=1,850,7000
      return
    end
    local finite=C.Math.finiteNumber
    t.rpm=finite(car.rpm,0)
    t.idleRPM=finite(car.rpmMinimum,850)
    t.limiterRPM=math.max(t.idleRPM+1200,finite(car.rpmLimiter,7000))
    t.gas,t.brake=finite(car.gas,0),finite(car.brake,0)
    t.rawClutch,t.steer=finite(car.clutch,1),finite(car.steer,0)
    t.speed,t.gear=math.abs(finite(car.speedKmh,0)),finite(car.gear,0)
    t.gearCount=finite(car.gearCount,0)
    t.builtInAutoClutch=car.autoClutch or false
    local a=car.acceleration
    t.accelerationX=finite(a and a.x,0)
    t.accelerationY=finite(a and a.y,0)
    t.accelerationZ=finite(a and a.z,0)
    t.slipAngle=math.deg(math.atan(finite(car.localVelocity and car.localVelocity.x,0)
      /math.max(3,math.abs(finite(car.speedMs,0)))))
  end
  -- Compatibility hooks for camera/HUD reset actions; they never write inputs.
  local function noop() end
  C.releaseClutch,C.resetClutchRuntime=noop,noop
  C.resetAutoGearRuntime=noop
  C.updateGearShiftIsolation,C.resetGearShiftIsolation=noop,noop
  C.autoGearStateColor=function() return C.Theme.COLOR_MUTED end
  C.enforceOnlineMode()
end
