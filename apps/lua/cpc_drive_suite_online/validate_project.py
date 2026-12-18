"""Offline LuaJIT syntax and behavior checks; requires Python lupa."""
from pathlib import Path
import re
from lupa.luajit21 import LuaRuntime

APP = Path(__file__).resolve().parent
BACK = APP.parents[2] / 'extension/lua/cockpit-camera/cpc_drive_suite_online'
lua = LuaRuntime(unpack_returned_tuples=True)
compile_lua = lua.eval('function(s,n) local f,e=loadstring(s,n); assert(f,e); return f end')
files = [p for root in (APP, BACK) for p in root.rglob('*.lua') if 'backups' not in p.parts]
for p in files:
    compile_lua(p.read_text(encoding='utf-8-sig'), '@'+p.as_posix())
print('LuaJIT syntax:', len(files), 'files passed')
lua.execute(r'''
script = {}
local V = {}; V.__index = V
function vec3(x,y,z) return setmetatable({x=x or 0,y=y or 0,z=z or 0}, V) end
function V:clone() return vec3(self.x,self.y,self.z) end
function V:addScaled(v,s) self.x=self.x+v.x*s; self.y=self.y+v.y*s; self.z=self.z+v.z*s; return self end
function V:sub(v) return self:addScaled(v,-1) end
function V:normalize() local d=math.sqrt(self.x^2+self.y^2+self.z^2); if d>0 then self.x=self.x/d;self.y=self.y/d;self.z=self.z/d end; return self end
vec2=vec3; rgbm=function(...) return {...} end
math.dot=function(a,b) return a.x*b.x+a.y*b.y+a.z*b.z end
math.sign=function(v) return v>0 and 1 or v<0 and -1 or 0 end
math.radians=math.rad
clock=0; os.preciseClock=function() return clock end
sim={cameraMode=1,trackLengthM=1000}
ac={StructItem={},SharedNamespace={Global=1},FolderID={Root=1},CameraMode={Cockpit=1}}
for _,k in ipairs({'key','uint32','boolean','float'}) do ac.StructItem[k]=function() return k end end
connections={}
ac.connect=function(layout)
  local connection={}
  for k,v in pairs(layout) do if type(k)=='string' then connection[k]=v=='boolean' and false or 0 end end
  connections[#connections+1]=layout
  link=link or connection; return link
end
ac.getSim=function() return sim end
ac.getCar=function() return car end
ac.storageSetPath=function() end
ac.storage=function(defaults) local t={}; for k,v in pairs(defaults) do t[k]=v end; return t end
ac.onRelease=function(f) release=f end
ac.broadcastSharedEvent=function() return 0 end
ac.getDriverEyesPosition=function() return vec3() end
ac.getFirstPersonCameraFOV=function() return 60 end
ac.setFirstPersonCameraFOV=function(v) assert(v==v and v<180 and v>0); lastFov=v end
ac.getSeatPosition=function() return vec3() end
ac.setSeatPosition=function() end
ac.getOnboardCameraParams=function() return {position=vec3(),pitch=0,yaw=0} end
ac.SeatParams=function(p,pitch,yaw) return {position=p,pitch=pitch,yaw=yaw} end
ac.setOnboardCameraParams=function(_,params) assert(params.position.x==params.position.x); lastSeat=params end
ac.trackProgressToWorldCoordinate=function(p) return vec3(0,p*10,p*1000) end
ui={}
function resetPose() neck={position=vec3(),look=vec3(0,0,1),up=vec3(0,1,0)} end
car={speedMs=30,speedKmh=108,gas=0.5,brake=0,clutch=1,rpm=4000,rpmMinimum=850,rpmLimiter=7000,
 gear=2,gearCount=6,steer=0,acceleration=vec3(),localVelocity=vec3(),localAngularVelocity=vec3(),
 side=vec3(1,0,0),up=vec3(0,1,0),look=vec3(0,0,1),groundNormal=vec3(0,1,0),splinePosition=0.2,
 position=vec3(),wheels={}}
''')
lua.globals().ac.getFolder = lambda _: str(APP.parents[2]).replace('\\','/')
lua.execute('package.path = '+repr(APP.as_posix()+'/?.lua;')+' .. package.path')
compile_lua((APP/'cpc_drive_suite_online_core.lua').read_text(encoding='utf-8-sig'), '@'+(APP/'cpc_drive_suite_online_core.lua').as_posix())()
lua.execute('appUpdate=script.update; C=script.cpcRuntime; C.settings.driftForwardLightEnabled=false; C.settings.throttleEnabled=false; C.syncNeckLink()')
compile_lua((BACK/'cockpit.lua').read_text(encoding='utf-8-sig'), '@'+(BACK/'cockpit.lua').as_posix())()
lua.execute('backendUpdate=script.update')
lua.execute('''
for k,v in pairs(connections[1]) do assert(connections[2][k]==v, 'Layout mismatch: '..tostring(k)) end
for k,v in pairs(connections[2]) do assert(connections[1][k]==v, 'Missing app field: '..tostring(k)) end
assert(C.settings.neckMirrorGlideThreshold==0.3)
function tick(n) for i=1,n do clock=clock+0.01; C.syncNeckLink(); resetPose(); backendUpdate(0.01,0,1) end end
C.settings.neckTrackFollowing=false; C.settings.neckOvalWidth=0; C.settings.neckOvalHeight=0
C.settings.suiteEnabled=true; C.settings.neckEnabled=true; C.settings.neckDynamicMovement=true
C.settings.neckSlideFollowing=true; C.settings.neckDriftPitchAngle=12
C.settings.neckPitchAngle=8; C.settings.neckPitchReverse=false
C.settings.neckSpeedPitchAngle=0; C.settings.neckMixRollToPitch=0
car.acceleration.z=-1; tick(100)
assert(link.neckOutputPitch>0 and neck.look.y>0, 'Pitch not applied')
C.settings.neckDriftPitchReverse=false; C.settings.neckPitchAngle=0; C.settings.neckHiddenPitchAngle=0
car.acceleration.z=0; car.localVelocity.x=20; tick(100); local positive=link.neckOutputPitch
C.settings.neckDriftPitchReverse=true; tick(100)
assert(positive>0 and link.neckOutputPitch<0, 'Drift reverse failed')
C.settings.neckMirrorGlideEnabled=true; C.settings.neckSweepCrestLiftEnabled=true
car.acceleration.x=-1; tick(100)
assert(link.neckMirrorGlideDirection==1 and link.neckSweepCrestLift>0)
car.acceleration.x=1; tick(100)
assert(link.neckMirrorGlideDirection==-1)
assert(C.neckTelemetry.sweepCount>=2 and C.neckTelemetry.mirrorLevel>0)
C.settings.neckRollEnabled=false; tick(1); assert(link.neckOutputRoll==0)
for i=1,110 do resetPose(); backendUpdate(0.01,0,1) end
assert(link.neckEffectStrength==0 and neck.position.x==0, 'Stale app still drives camera')
car=nil; tick(1); assert(link.neckOutputPitch==0)
C.disableNeckLink(); resetPose(); backendUpdate(0.01,0,1); assert(link.neckEffectStrength==0)
''')
print('Core load, shared layout, pitch, drift reversal, sweeps, telemetry, roll disable, stale app and missing car: passed')
lua.execute('''
car=ac.getCar() -- deliberately absent for the first update
appUpdate(0.01)
car={speedMs=30,speedKmh=108,gas=0.5,brake=0,clutch=1,rpm=4000,rpmMinimum=850,rpmLimiter=7000,
 gear=2,gearCount=6,steer=0,acceleration=vec3(),localVelocity=vec3(),localAngularVelocity=vec3(),
 side=vec3(1,0,0),up=vec3(0,1,0),look=vec3(0,0,1),position=vec3(),wheels={},resetCounter=0}
sim.focusedCar=0; sim.firstPersonCameraFOV=60
C.settings.suiteEnabled=true; C.settings.throttleEnabled=true
for i=1,200 do
  car.gas=(i%100)/100; car.speedKmh=i; car.speedMs=i/3.6
  car.acceleration=vec3(math.sin(i/10),0,math.cos(i/10))
  if i%40==0 then car.gear=car.gear+1 end
  appUpdate(0.01)
end
assert(lastSeat and lastFov and C.telemetry.rpm==4000)
C.settings.neckSlideFollowing=false
for i=1,200 do C.updateDriftLookCamera(0.01,30,1) end
assert(math.abs(C.renderedDriftDistance)<0.00001 and math.abs(C.renderedDriftFov)<0.00001,
  'Disabled drift still affects distance/FOV')
C.settings.motionUpdateFps=math.huge; C.validateSettings()
assert(C.settings.motionUpdateFps>=30 and C.settings.motionUpdateFps<=280)
C.settings.neckRollEnabled=true; C.settings.neckTraditionalRollEnabled=false
C.settings.neckRollShakeEnabled=false; C.settings.neckDriftRollAngle=0
C.settings.neckHiddenRollAngle=0; C.settings.neckMirrorGlideEnabled=false
C.settings.neckMixYawToRoll=0; C.settings.neckMixPitchToRoll=0
-- Isolate legacy handbrake travel from the newer additive/limit layers.
C.settings.neckLateralLiftEnabled=false; C.settings.neckSpringDamperEnabled=false
C.settings.neckSoftLimitEnabled=false; C.settings.neckYawTwitchEnabled=false
C.settings.neckRoadTextureEnabled=false; C.settings.neckEngineVibeEnabled=false
C.settings.neckMicroVibrationEnabled=false; C.settings.neckImpactLayerEnabled=false
C.settings.neckWeightTransferEnabled=false; C.settings.neckAngularInertiaEnabled=false
C.settings.neckGearShiftPunchEnabled=false; C.settings.neckPedalPunchEnabled=false
C.settings.neckPredictiveLeadEnabled=false
C.settings.neckHandbrakeTiltEnabled=true; C.settings.neckHandbrakeTiltReverse=false
C.settings.neckHandbrakeTiltAngle=12; C.settings.neckAngleScale=1
C.settings.neckHandbrakeTiltSpeed=10; C.settings.neckHandbrakeTiltReturnSpeed=8
C.settings.neckHandbrakeTiltFullSteer=180; C.settings.motionUpdateFps=120
C.settings.neckHandbrakeLookDownAngle=8; C.settings.neckHandbrakeLateralDistance=0.035
C.settings.neckMoveScale=1; C.settings.neckMoveXDistance=0; C.settings.neckMixZToX=0
C.settings.neckMoveXSpeed=60; C.settings.neckMirrorGlideDistance=0
C.settings.neckPitchAngle=0; C.settings.neckRoadPitchAngle=0
C.settings.neckPitchSpeed=60; C.settings.neckRoadPitchSpeed=60; C.settings.neckHiddenPitchSpeed=60
C.settings.neckHiddenPitchAngle=0; C.settings.neckSpeedPitchAngle=0; C.settings.neckMixRollToPitch=0
car.steer=-180; car.handbrake=1; tick(200)
assert(link.neckOutputRoll>11.9 and neck.up.x>0, 'Left steering must tilt right')
assert(math.abs(link.neckOutputX-0.035)<0.0001, 'Left steering must move camera right')
assert(math.abs(link.neckOutputPitch+8)<0.01 and neck.look.y<0, 'Handbrake must look downward')
car.steer=180; tick(200)
assert(link.neckOutputRoll< -11.9 and neck.up.x<0, 'Right steering must tilt left')
assert(math.abs(link.neckOutputX+0.035)<0.0001, 'Right steering must move camera left')
assert(math.abs(link.neckOutputPitch+8)<0.01, 'Both steering directions must look down')
car.handbrake=0.5; tick(200)
assert(math.abs(link.neckOutputRoll+6)<0.01, 'Analog handbrake scaling failed')
assert(math.abs(link.neckOutputPitch+4)<0.01 and math.abs(link.neckOutputX+0.0175)<0.0001)
car.handbrake=0; tick(200)
assert(math.abs(link.neckOutputRoll)<0.001, 'Handbrake release did not return to rest')
assert(math.abs(link.neckOutputPitch)<0.001 and math.abs(link.neckOutputX)<0.0001,
  'Handbrake pitch/lateral movement did not return to rest')
car.handbrake=1; car.steer=0; tick(200)
assert(math.abs(link.neckOutputRoll)<0.001, 'Straight steering tilted camera')
car.steer=180; C.settings.neckHandbrakeTiltReverse=true; tick(200)
assert(link.neckOutputRoll>11.9, 'Handbrake tilt reverse failed')
assert(link.neckOutputX>0.0349 and link.neckOutputPitch< -7.99, 'Reverse must preserve downward look')
C.settings.neckHandbrakeTiltEnabled=false; tick(200)
assert(math.abs(link.neckOutputRoll)<0.001, 'Disabled handbrake tilt remains active')
assert(math.abs(link.neckOutputPitch)<0.001 and math.abs(link.neckOutputX)<0.0001)
C.settings.neckHandbrakeTiltEnabled=true; tick(200)
C.settings.neckRollEnabled=false; tick(1)
assert(link.neckOutputRoll==0, 'Master roll switch did not stop handbrake tilt')
car.handbrake=nil; C.settings.neckRollEnabled=true; tick(200)
assert(math.abs(link.neckOutputRoll)<0.001, 'Missing handbrake telemetry did not return to rest')
car.resetCounter=1; appUpdate(0.01)
sim.cameraMode=2; appUpdate(0.01)
car=nil; appUpdate(0.01)
script.recover()
assert(not link.suiteEnabled and not C.fovWasApplied)
''')
print('App updates: throttle ramps, speed, gear changes, reset, view switch, missing car and recovery passed')
print('Handbrake tilt: left/right direction, analog input, release, straight steering, reverse, disable and missing input passed')
print('Handbrake downward look and lateral movement: both directions, analog scaling, reverse and release passed')
lua.execute('''
C.settings.throttleTouchBumpEnabled=true; C.settings.throttleTouchBumpDistance=0.012
C.settings.throttleTouchBumpDuration=0.28; C.settings.throttleTouchBumpThreshold=0.03
C.resetThrottleTouchBump(); C.updateThrottleTouchBump(0.01,0)
local peak=0
for i=1,40 do
  C.updateThrottleTouchBump(0.01,0.04)
  peak=math.max(peak,C.renderedThrottleTouchBump)
end
assert(math.abs(peak-0.012)<0.00001 and C.renderedThrottleTouchBump==0,
  'First throttle touch must produce a short 12 mm bump')
for i=1,100 do C.updateThrottleTouchBump(0.01,0.8) end
assert(C.renderedThrottleTouchBump==0, 'Held throttle retriggered bump')
for i=1,5 do C.updateThrottleTouchBump(0.01,0) end
C.updateThrottleTouchBump(0.01,0.5)
assert(C.renderedThrottleTouchBump==0, 'Brief input cut incorrectly rearmed bump')
for i=1,15 do C.updateThrottleTouchBump(0.01,0) end
C.updateThrottleTouchBump(0.01,0.04)
assert(C.renderedThrottleTouchBump>0, 'Throttle release did not rearm bump')
C.settings.throttleTouchBumpEnabled=false; C.updateThrottleTouchBump(0.01,0.5)
assert(C.renderedThrottleTouchBump==0)
C.settings.throttleTouchBumpEnabled=true; C.resetThrottleTouchBump()
C.updateThrottleTouchBump(0.01,0.5)
assert(C.renderedThrottleTouchBump==0, 'Startup with pressed pedal triggered bump')
C.resetThrottleMotion(); assert(C.renderedThrottleTouchBump==0 and C.touchBumpArmed==nil)
''')
print('Throttle touch bump: first touch, peak distance, held input, release rearm, brief cuts, disable and reset passed')
