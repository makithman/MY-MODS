# CPC Drive Suite Online

Assetto Corsa Lua app and companion CSP NeckFX cockpit-camera backend.
Packaged 10 October 2026. This archive contains the current installed project,
including assets, current settings, validation script and historical backups.

## Requirements

- Assetto Corsa with Custom Shaders Patch supporting Lua apps and custom NeckFX scripts.
- Content Manager is recommended for enabling the app and choosing the NeckFX backend.
- The optional FFB controls require the separately installed CPC companion FFB processor.
  That processor is outside these two project folders and is not bundled here.
- The project has been checked with offline LuaJIT and mocked telemetry. An in-game
  test is still required; server/CSP restrictions can limit visual and FFB features.

## Installation

1. Close the driving session and back up an existing installation.
2. Extract the ZIP into the Assetto Corsa installation directory. Merge these folders:

   apps/lua/cpc_drive_suite_online/
   extension/lua/cockpit-camera/cpc_drive_suite_online/

3. Enable **CPC Drive Suite Online** in the Lua apps list.
4. Select **CPC Drive Suite Online - NeckFX Backend** in CSP NeckFX.
5. Start or restart the driving session and open the CPC app.
6. Check that the Head settings report **BACKEND ONLINE**.

Disable the original CPC Drive Suite when using this edition so camera and FFB
outputs have one owner. Always update and reload the app and backend together.
The current shared connection is `cpc.drive.suite.online.neckfx.v7`.

The archive includes the saved settings from this installation. Extraction over
an existing copy can replace its settings JSON files. Back up your own settings first.
Backups are historical snapshots, not additional scripts to enable.

## Features and controls

### Throttle camera and FOV

Camera translation, pitch/yaw, road-speed response, touch bump, speed-forward
travel, gear/corner motion and advanced linear effects are available in the app.
**Resting FOV** and **Full throttle FOV** are absolute endpoints within the configured
hard bounds. The lens smoothly follows the shaped driver accelerator input and
finishes exactly at its target. Speed, drift, reverse camera direction and motion
mixes do not offset the applied FOV. Full FOV can be either wider or narrower than
Resting FOV. Reverse camera direction affects camera travel without swapping FOV endpoints.
Existing extra-FOV settings remain in saved presets for compatibility; they do not
modify the endpoint-controlled lens output.

### Head / primary rotation

Primary yaw follows only wheel steering, including while stationary. The configured
angle is reached at 360 degrees of steering; smaller angles scale proportionally.
Yaw response speed controls this primary channel independently of road-speed damping.
Reverse yaw and the angle master scale still apply. Drift, speed, hidden, mixed and
other yaw layers can add separate motion; final output limits also apply.

### Head / Ultra

Spring-damper dynamics, impact bumps, weight transfer, angular inertia, adaptive
damping, gear/pedal punch, predictive lead, soft limits, road texture and engine
vibration. Controls save automatically. Live readouts show impact, weight transfer,
damping, gear punch, pedal punch and spring energy.

### Head / Twitch

On a yaw side change, the camera travels to the new side, snaps back to the previous
side, then returns and settles on the new side. Adjust minimum twitch angle, total
duration and side-change threshold. Center deadzone avoids repeated triggers from
small yaw noise. Set angle to zero or disable the toggle to stop it.

### Head / Lift

A steering-led lateral lift cycle: outward/up toward the turn, down through center,
outward/up toward the opposite side, then center. It repeats while steering above
the minimum road speed. Wheel angle controls strength; road speed scales travel;
metres travelled advance the cycle. Adjust lateral distance, lift height, lean,
full-steer angle, deadzone, speed range, cycle distance and response speed.
Center the wheel to return to rest. The final motion and roll limits remain active.

### Other features

Dynamic six-axis NeckFX, drift and track effects, Mirror Glide, Sweep Crest Lift,
handbrake tilt/downward look/lateral movement, presets, telemetry HUD, drift forward
light and optional companion FFB tuning. The additional steering/handbrake/pedal
input-effects package made before Twitch was removed; it is not part of the live runtime.

This online edition reads driver telemetry. It does not acquire a car-control override.
Automatic gearing, launch control, adaptive clutch and handbrake clutch assists are
removed. Legacy assist settings remain for preset compatibility but are forced off.

## Settings and project structure

- `CPC_DRIVE_SUITE_ONLINE_SETTINGS.JSON`: included settings snapshot and import/export file.
- `CPC_DRIVE_SUITE_ONLINE_DEFAULTS.JSON`: included defaults export snapshot.
- `settings/`: live default definitions and migration fragments; new defaults are defined here.
- `ui/`: app controls and window callbacks.
- `throttle/`: camera motion, FOV solver and linear dynamics.
- `neck/`: matching shared layout, settings synchronization and telemetry.
- `actions/`, `presets/`, `hud/`, `assets/`: helpers, presets, displays and artwork.
- `source_loader.lua`: assembles source-text fragments into complete Lua modules.
- `cockpit.lua`: backend runtime; `yaw_twitch.lua` and `lateral_lift.lua` implement the new paths.
- `backups/`: retained historical copies. Some reference superseded features and layouts.

Edit source fragments through their wrappers: a fragment may intentionally begin or
end inside a function. Compiling a fragment alone does not validate its assembled scope.
The manifest version labels predate some of the recent motion changes; install both
folders from this archive rather than matching them by their older version labels.

## Validation

For developers with Python and the `lupa` package installed, run from the app folder:

    python validate_project.py

The included suite validates LuaJIT syntax, core startup, the shared layout, motion
telemetry, drift reversal, sweeps, roll gates, stale/missing-car handling, app lifecycle,
isolated handbrake effects and throttle touch bump. Separate offline checks during
this update covered UI initialization, wheel-only primary yaw, Twitch direction and
settling, Lift distance/speed behavior, and exact monotonic FOV endpoints/live edits.
Offline checks do not confirm behavior inside a real Assetto Corsa session.

## Troubleshooting

- **Backend offline:** select the named NeckFX script and restart both components.
- **Unexpected combined movement:** inspect active motion layers and master scales;
  multiple enabled effects add together before final limits.
- **FOV does not reach a requested value:** check the FOV hard bounds, app enable state,
  cockpit view and whether another app is also setting the camera.
- **FFB processor offline:** the optional companion processor must be installed and active.
- **Lua error after updating:** replace both project folders with the same package,
  restart the session, and report the full error text and active page.
