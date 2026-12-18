<p align="center">
  <img src="assets/logo.svg" width="640" alt="AC Car Studio logo">
</p>

# AC Car Studio

A personal Assetto Corsa toolkit: Python studio tools that work on your car files outside the game, plus in-game Lua apps and camera scripts that run inside it. Everything here is built for Assetto Corsa with **Custom Shaders Patch (CSP)**.

This archive keeps the same folder layout as the game. Its top level is the Assetto Corsa install folder, so you extract it over (or merge it into) `C:\Program Files (x86)\Steam\steamapps\common\assettocorsa`.

```
apps/lua/                 in-game Lua apps (app bar on the right of the game)
extension/lua/            CSP extension scripts (camera modes, NeckFX backends)
ac_car_studio/            Python / batch studio tools (run outside the game)
```

## Requirements

- Assetto Corsa with Custom Shaders Patch (needed for every Lua app and for NeckFX).
- Content Manager is recommended for enabling apps and choosing camera and NeckFX scripts.
- Studio tools: Python 3.9 or newer with `pillow` and `numpy`. The Widebody preview also uses `moderngl` and `pyopengltk`, but it falls back to a CPU preview without them.

## Installing

1. Back up your existing `apps\lua` and `extension\lua` folders and any car folders you plan to change.
2. Extract this archive into your Assetto Corsa folder and merge the folders.
3. Enable the Lua apps you want in Content Manager (Settings > Custom Shaders Patch > General).
4. Select the camera or NeckFX script you want from the in-game camera settings or CSP NeckFX.

## In-game packages

### Lua apps (`apps/lua/`)

These show up in the app bar in game. Open them from the bar on the right side of the screen.

| Folder | What it does in game |
|---|---|
| `TaxiLight` | **Taxi Roof Light System PRO.** Draws a customisable, animated taxi roof sign on the car with three lights: centre, left door and right door. Positions and animation are set in the app window. |
| `WebHUD` | **Web HUD Sender.** Posts speed, RPM, gear and drift angle about 20 times a second to a local web server (`http://127.0.0.1:8765/telemetry`), so a browser page can display the HUD. The receiving server is not in this archive. |
| `cpc_drive_suite_online` | **CPC Drive Suite Online 3.10.1.** Online edition of the CPC camera suite: throttle-driven camera and FOV, head/NeckFX movement (yaw, twitch, lift, ultra dynamics), presets, a driver HUD window and drift forward light. It does not override gears, clutch or handbrake. Its `backups/` subfolder holds old snapshots and is not needed to run the app. |
| `DriftCountersteerv1` | **Drift Countersteer 3.4.** Adaptive countersteer assist. When the car slides rear-first and the wheel is past 720 degrees, it winds further into the current lock, at a speed and strength set by road speed. It starts when you first open its window. |
| `EngineSoundLab` | **Engine Sound Lab 1.0.0.** Live editor for the car's engine sound: volume, pitch, RPM and throttle mapping, FMOD effects and parameters, sound swaps from other cars, per-car profiles that load automatically, and export to a CSP car config. |
| `hide all except wheels` | **Hide All Except Wheels 1.0.0.** Visual isolation: hides every mesh except the running gear (wheels, brakes, suspension, axles, engine bay, exhaust) so you can watch them work. Physics and car files are untouched, and everything comes back when you turn it off, change car or close the game. |
| `KirbyHUD3D` | **KirbyHUD 3D 2.0.** A large speed, RPM and drift-angle readout attached to the car in world space, with radar rings, speed rays and a shift-alert flare. |
| `speed_sensation` | **Speed Sensation 1.2.2.** Adjusts the field of view with speed and G-forces. |

### CSP extension scripts (`extension/lua/`)

These are not app-bar apps. Pick them in the game's camera settings or in CSP NeckFX.

| Folder | What it does in game |
|---|---|
| `chaser-camera/kirbycam` | **KirbyCam 1.0b.** A chase camera with throttle-linked field of view. Base by KirbyCam and x4fab. |
| `cockpit-camera/cpc_drive_suite_online` | **CPC Drive Suite Online NeckFX Backend 3.9.2.** The NeckFX backend for the CPC app above. Select **CPC Drive Suite Online - NeckFX Backend** in CSP NeckFX, then check that the app's Head settings show *BACKEND ONLINE*. Keep only one CPC camera owner active at a time. |
| `cockpit-camera/default` | **Default NeckFX example.** Aligns the cockpit camera with the ground, follows steering, slide and track, and adds G-force tilt and bump shake. Its settings are in `settings.ini`. |

## Studio tools (`ac_car_studio/`)

These run on your files outside the game. Double-click a `.bat` file, or run the `.py` file with Python.

| File | What it does |
|---|---|
| `AC Car Studio.bat` | Opens the main window on the **Paint & Livery** tab. |
| `AC Skin Color Studio.bat` | Same window, opened on the paint side. |
| `AC Car Studio (Widebody).bat` | Same window with the Widebody tab turned on for the new car. |
| `Widebody Lab OBJ.bat` | Opens the **Widebody & Body Kit** tab, for flaring arches, skirts, splitters, diffusers and stance on a `.kn5` or `.obj`. |
| `Mini Random Car Gen.bat` | A small window that builds a new car from any car in your library, with two paint colours, a PNG tiled over the paint, a fender-only widebody and resized flames. |
| `apply_drift_mod.bat` / `.py` | Applies the drift package (steering kit, handbrake, inertia, grip, flames) to a car folder. Supports `--dry-run`, `--no-gearing` and `--restore`. |
| `car_cloner.py` | Copies a car to a new folder, optionally with the drift package applied. The original car is never changed. |
| `ac_skin_studio.py` | The skin studio itself: recolour only one colour in a texture, and build livery text and patterns. |
| `widebody_lab_obj.py` | The widebody lab used by the Widebody tab. |
| `flames_editor.py` | Reads, edits and writes a car's `data/flames.ini`. |
| `car_text_fonts.py` | Font pools and Assetto Corsa bitmap font generation for dash fonts and skin icons. |
| `cm_text_styles.py` | Swaps car detail letters for Unicode styled alphabets, so Content Manager shows them in another style. |
| `kn5_format.py`, `kn5_importer.py`, `kn5_exporter.py` | Read and write Assetto Corsa `.kn5` models. The importer and exporter are a Blender add-on that uses the format module. |
| `studio_settings.json` | The studio's saved window state and generator settings. |
| `ac_studio_debug.log` | Output log from the studio's debug mode. Not needed to run anything. |

## Important notes

- **These tools change car files.** Edited `.kn5` and data files are written over the originals in some modes. The widebody tool keeps the original as `<name>.kn5.bak`, but back up the car folders you care about before running anything.
- **Car content is not included.** This archive contains tools and scripts only. Cars, skins and sounds stay in your own Assetto Corsa install. Do not redistribute other people's car content.
- **Some features need files that are not in this archive.** Sticker tiles and some artwork read PNG files from a `PNGS` folder in `ac_car_studio`. The WebHUD sender needs its own local server. The CPC optional FFB features need a separate companion processor.
- **Test in game.** The Lua apps and CSP scripts have been checked outside the game, but behaviour in a real session can differ, especially with server or CSP restrictions.

## Credits

- **CPC Drive Suite Online** by CPC.
- **KirbyCam** by kirbyguy22 (base by KirbyCam and x4fab).
- **Speed Sensation** by dizastermasterr.
- **Default NeckFX example** by Dmitrii Alekseev.
- Everything else in this archive is by the author of this repository.
