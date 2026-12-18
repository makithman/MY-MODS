-- Sliding-yaw response adapted from the user's supplied NeckFX reference.
local M = {}
local function clamp(v,a,b) return math.max(a,math.min(b,v)) end
local function lag(a,b,k,dt)
  if math.applyLag then return math.applyLag(a,b,k,dt) end
  return a+(b-a)*(1-k^(dt*60))
end
function M.new() return {turnHead=0,driftState=1,angleMult=0} end
function M.update(s,dt,sliding,enabled,amount,response,angleScale)
  dt=clamp(dt or 0,0,0.1)
  amount=clamp(amount or 0.8,0,3)
  local slidingMult=math.abs(sliding)*amount
  s.driftState=clamp(s.driftState+(slidingMult>0.08 and -dt/0.6 or dt/1.5)
    +(enabled and 0 or 1),0,1)
  s.angleMult=lag(s.angleMult,slidingMult*0.5,0.96,dt)
  local sign=sliding<0 and -1 or sliding>0 and 1 or 0
  local target=enabled and math.max(slidingMult-0.08*s.driftState,0)*sign or 0
  local speed=clamp(0.92+s.angleMult/50,0.001,0.9999)
  -- Faster initial response with an earlier slide threshold; retain the speed slider.
  s.turnHead=lag(s.turnHead,target,speed,dt*clamp((response or 9)/9,0.05,10))
  return clamp(math.deg(math.atan(s.turnHead))*angleScale,-90,90)
end
return M
