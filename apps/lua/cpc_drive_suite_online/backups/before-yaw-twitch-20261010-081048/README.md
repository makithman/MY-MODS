# CPC Drive Suite Online

Enable CPC Drive Suite Online in the in-game Lua apps list. Disable the original
CPC Drive Suite while using this edition so camera and FFB outputs have one owner.
For head movement, select CPC Drive Suite Online - NeckFX Backend in CSP NeckFX.

This edition retains camera/FOV tuning, NeckFX, telemetry HUD, presets and FFB.
Automatic gearing, launch control, adaptive clutch and handbrake clutch are removed.
It never acquires a car-control override. Gear displays and shift camera effects
read telemetry only. Your physical gear, clutch and handbrake inputs still work.
Settings and JSON files are separate from the original app. Legacy assist keys
remain for preset compatibility but are forced off and have no assist runtime.
FFB uses the existing installed companion processor. Use only one suite at a time.

Server/CSP restrictions can still limit individual visual or FFB features.
Lua validation and mocked telemetry checks do not replace an in-game server test.

Driver input motion is available under Head > Input. Enable steering, handbrake,
pedal load or clutch motion separately; all four groups start disabled. Signed
travel and angle controls reverse their direction. Attack/return speed, curve,
deadzone and road-speed strength are shared. These effects read telemetry only.
Reload the app and NeckFX backend together after updating the shared connection.
