-- Road speed scales transition rates, not camera travel or FOV endpoints.
return function(settings, speedKmh)
  local function number(v,d)
    if type(v)~='number' or v~=v or math.abs(v)==math.huge then return d end
    return v
  end
  local function clamp(v,a,b) return math.max(a,math.min(b,v)) end
  local full=clamp(number(settings.throttleRoadResponseFullKmh,160),20,400)
  local slow=clamp(number(settings.throttleRoadResponseMin,0.25),0.05,1)
  local fast=clamp(number(settings.throttleRoadResponseMax,2),1,4)
  local blend=clamp(math.abs(number(speedKmh,0))/full,0,1)
  return slow+(fast-slow)*blend
end
