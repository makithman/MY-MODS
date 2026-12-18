-- CPC Drive Suite Online 3.10.1 -- size-bounded modular core.
-- Runtime behavior is sourced from the known-good CPC installation.

local __CPC = {}

local source = debug.getinfo(1, 'S').source or ''
local thisDir = source:match('^@(.+[\\/])')
if thisDir then
  package.path = thisDir .. '?.lua;' .. thisDir .. '?/init.lua;' .. package.path
end

local MODULES = {
  'cpc_drive_suite_online_neck',
  'cpc_drive_suite_online_settings_file',
  'online_telemetry',
  'cpc_drive_suite_online_throttle',
  'throttle_touch_bump',
  'cpc_drive_suite_online_actions',
  'cpc_drive_suite_online_drift_light',
  'cpc_drive_suite_online_ffb',
  'cpc_drive_suite_online_lifecycle',
  'cpc_drive_suite_online_ui',
  'cpc_drive_suite_online_hud'
}

for _, moduleName in ipairs(MODULES) do
  local initializer = require(moduleName)
  if type(initializer) ~= 'function' then
    error('CPC module "' .. moduleName .. '" did not return an initializer function')
  end
  initializer(__CPC)
end

script.cpcRuntime = __CPC
