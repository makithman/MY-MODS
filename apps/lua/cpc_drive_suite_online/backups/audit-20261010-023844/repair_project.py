from pathlib import Path
from datetime import datetime
import shutil

APP = Path(__file__).resolve().parent
BACK = APP.parents[2] / 'extension/lua/cockpit-camera/cpc_drive_suite_online'
STAMP = 'audit-' + datetime.now().strftime('%Y%m%d-%H%M%S')

def edit(root, name, transform):
    path = root / name
    old = path.read_text(encoding='utf-8-sig')
    new = transform(old)
    if new != old:
        backup = root / 'backups' / STAMP / name
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup)
        path.write_text(new, encoding='utf-8')

backend = (BACK / 'cockpit.lua').read_text(encoding='utf-8-sig')
extra = backend.split('  -- Mirror Glide:')[1].split('}, true,')[0]
edit(APP, 'neck/connection_sync.lua', lambda s: s.replace('neckRollEnabled = ac.StructItem.boolean()','neckRollEnabled = ac.StructItem.boolean(),\n\n  -- Mirror Glide:' + extra))
defaults = {'neckMirrorGlideEnabled': False, 'neckMirrorGlideDistance': 0.025,
    'neckMirrorGlideYawAngle': 3, 'neckMirrorGlideRollAngle': 2,
    'neckMirrorGlideThreshold': 0.3, 'neckMirrorGlideHold': 0.6,
    'neckMirrorGlideSpeed': 6, 'neckMirrorGlideBias': 0, 'neckMirrorGlideInvert': False,
    'neckSweepCrestLiftEnabled': False, 'neckSweepCrestLiftDistance': 0.015,
    'neckSweepCrestLiftSpeed': 8}
fragment = 'return [====[\n' + ''.join(f'  {k} = {str(v).lower()},\n' for k,v in defaults.items()) + ']====]\n'
(APP / 'settings/sweep_defaults.lua').write_text(fragment, encoding='utf-8')
edit(APP, 'cpc_drive_suite_online_settings.lua', lambda s: s.replace("  'settings.storage_migrations',", "  'settings.sweep_defaults',\n  'settings.storage_migrations',"))
sync = ''.join(f'    neckLink.{k} = settings.{k}\n' for k in defaults)
sync += ''.join(f'    __CPC.neckTelemetry.{a} = Math.finiteNumber(neckLink.{b}, 0)\n' for a,b in [('mirrorLevel','neckMirrorGlideLevel'),('mirrorDirection','neckMirrorGlideDirection'),('crestLift','neckSweepCrestLift'),('sweepCount','neckSweepCount')])
edit(APP, 'neck/telemetry_controls.lua', lambda s: s.replace('    local ack = neckLink.backendSequence', sync + '\n    local ack = neckLink.backendSequence').replace("directionalValue('neckDriftPitchAngle', 'neckDriftPitchReverse', angleScale)", 'Math.finiteNumber(settings.neckDriftPitchAngle, 0) * angleScale'))

def fix_backend(s):
    s = s.replace("sourceDirectory .. 'drift_yaw_reference.lua'", "(sourceDirectory or '') .. 'drift_yaw_reference.lua'")
    s = s.replace('  effectStrength = 0,', '  speedPitch = 0, speedYaw = 0, speedRoll = 0,\n  lastAppSequence = nil, appAge = 0,\n  effectStrength = 0,', 1)
    s = s.replace('  state.ovalPhase = 0\n', '  state.ovalPhase = 0\n  state.speedPitch, state.speedYaw, state.speedRoll = 0, 0, 0\n', 1)
    s = s.replace('  if not car then\n    clearOutputs(dt)', '  if not car then\n    referenceYawState = driftYawReference.new()\n    resetMirror()\n    state.ready = false\n    clearOutputs(dt)')
    s = s.replace('  local enabled = link.suiteEnabled', '''  if link.appSequence ~= state.lastAppSequence then
    state.lastAppSequence, state.appAge = link.appSequence, 0
  else
    state.appAge = state.appAge + dt
  end
  local enabled = state.appAge < 1 and link.suiteEnabled''')
    s = s.replace('    local magnitude = math.abs(sideG)', '    local magnitude = math.abs(sideG)')
    s = s.replace('  local magnitude = math.abs(sideG)', '  local magnitude = math.abs(sideG)\n  if state.mirrorHold <= 0 then state.mirrorDir, state.mirrorPeak = 0, 0 end')
    s = s.replace('updateMirrorSweep(lateral, dt, overall, sweepOn)', 'updateMirrorSweep(-ax, dt, overall, sweepOn)')
    s = s.replace('    local bankRollTarget = 0', '''    local pitchTarget = longitudinal * finite(link.neckPitchAngle, 0) * strength
    local roadPitchTarget = 0
    local bankRollTarget = 0''')
    s = s.replace('        local road = p1:sub(p0):normalize()', '        local road = p1:clone():sub(p0):normalize()\n        roadPitchTarget = math.deg(math.asin(clamp(road.y, -1, 1)))\n          * finite(link.neckRoadPitchAngle, 0) / 10 * strength')
    s = s.replace('    yawTarget = yawTarget + math.sign(yawRate)', '    local speedYawTarget = math.sign(yawRate)')
    s = s.replace('      + bankRollTarget\n      + lateral * finite(link.neckSpeedRollAngle, 0) * angleSpeedBlend', '')
    s = s.replace('    local hiddenYawTarget =', '''    local jerkZ = 0
    if state.ready and dt > 0.0001 then
      jerkZ = clamp((az - state.lastAccelZ) / dt / jerkScale, -1, 1)
    end
    local hiddenPitchTarget = -jerkZ * finite(link.neckHiddenPitchAngle, 0) * strength
    local hiddenYawTarget =''')
    s = s.replace('    state.x = smooth', '''    state.pitch = smooth(state.pitch, pitchTarget, finite(link.neckPitchSpeed, 9) * overall, dt)
    state.roadPitch = smooth(state.roadPitch, roadPitchTarget, finite(link.neckRoadPitchSpeed, 7) * overall, dt)
    state.hiddenPitch = smooth(state.hiddenPitch, hiddenPitchTarget, finite(link.neckHiddenPitchSpeed, 14) * overall, dt)
    state.speedPitch = smooth(state.speedPitch, finite(link.neckSpeedPitchAngle, 0) * angleSpeedBlend,
      finite(link.neckSpeedPitchSpeed, 6) * overall, dt)
    state.speedYaw = smooth(state.speedYaw, speedYawTarget, finite(link.neckSpeedYawSpeed, 8) * overall, dt)
    state.speedRoll = smooth(state.speedRoll, link.neckTraditionalRollEnabled
      and lateral * finite(link.neckSpeedRollAngle, 0) * angleSpeedBlend or 0,
      finite(link.neckSpeedRollSpeed, 8) * overall, dt)
    state.x = smooth''', 1)
    s = s.replace('    state.bankRoll = smooth(state.bankRoll, driftRollTarget,', '    state.bankRoll = smooth(state.bankRoll, bankRollTarget, finite(link.neckBankRollSpeed, 8) * overall, dt)\n    state.driftRoll = smooth(state.driftRoll or 0, driftRollTarget,')
    s = s.replace('  state.hiddenRoll = smooth(state.hiddenRoll, 0, s, dt)', '  state.hiddenRoll = smooth(state.hiddenRoll, 0, s, dt)\n  state.driftRoll = 0')
    s = s.replace('state.yaw + state.driftYaw + state.hiddenYaw', 'state.yaw + state.driftYaw + state.hiddenYaw + state.speedYaw')
    s = s.replace('local outPitch = state.driftPitch', 'local outPitch = state.pitch + state.driftPitch + state.roadPitch + state.hiddenPitch + state.speedPitch')
    s = s.replace('state.roll + state.bankRoll + state.hiddenRoll', 'state.roll + state.bankRoll + (state.driftRoll or 0) + state.hiddenRoll + state.speedRoll')
    s = s.replace('local mixYaw, mixRoll = outYaw, outRoll', 'local mixYaw, mixRoll, mixPitch = outYaw, outRoll, outPitch')
    s = s.replace('outRoll = mixRoll + mixYaw * finite(link.neckMixYawToRoll, 0)', 'outRoll = mixRoll + mixYaw * finite(link.neckMixYawToRoll, 0)\n      + mixPitch * finite(link.neckMixPitchToRoll, 0)\n    outPitch = mixPitch + mixRoll * finite(link.neckMixRollToPitch, 0)')
    s = s.replace('    state.outputRoll, state.rollShakePhase = 0, 0', '    state.outputRoll, state.rollShakePhase = 0, 0\n    state.driftRoll, state.speedRoll = 0, 0')
    s = s.replace('  neck.up:addScaled(car.side, math.radians(state.outputRoll))', '''  local pitchRadians = math.radians(clamp(state.outputPitch, -90, 90))
  local pitchedLook, originalUp = neck.look:clone(), neck.up:clone()
  neck.look:addScaled(pitchedLook, math.cos(pitchRadians) - 1)
  neck.look:addScaled(originalUp, math.sin(pitchRadians))
  neck.up:addScaled(originalUp, math.cos(pitchRadians) - 1)
  neck.up:addScaled(pitchedLook, -math.sin(pitchRadians))
  neck.up:addScaled(car.side, math.radians(clamp(state.outputRoll, -90, 90)))''')
    return s
edit(BACK, 'cockpit.lua', fix_backend)
print('Backups:', STAMP)
