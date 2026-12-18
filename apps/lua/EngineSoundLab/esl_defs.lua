-- ============================================================
-- Engine Sound Lab: definitions
-- Car audio slots, FMOD DSP effects, probed FMOD parameters and
-- built-in sound presets.
-- ============================================================

local D = {}

local E = ac.CarAudioEventID

-- One slot per sound the car plays. `ids` are CarAudioEventID values (wheels and
-- skids have one event per wheel), `ini` is the key CSP uses in [AUDIO_VOLUME],
-- [AUDIO_PITCH] and friends, `fmod` is the event name inside a car soundbank
-- (nil when the sound does not come from the car bank, so it cannot be swapped).
D.SLOTS = {
  { key = 'engine_ext',   name = 'Engine (exterior)',        ids = { E.EngineExt },          ini = 'ENGINE_EXT',           fmod = 'engine_ext',          engine = true },
  { key = 'engine_int',   name = 'Engine (interior)',        ids = { E.EngineInt },          ini = 'ENGINE_INT',           fmod = 'engine_int',          engine = true },
  { key = 'turbo',        name = 'Turbo / blow-off',         ids = { E.Turbo },              ini = 'TURBO',                fmod = 'turbo' },
  { key = 'limiter',      name = 'Rev limiter',              ids = { E.Limiter },            ini = 'LIMITER',              fmod = 'limiter' },
  { key = 'backfire_ext', name = 'Backfire (exterior)',      ids = { E.BackfireExt },        ini = 'BACKFIRE_EXT',         fmod = 'backfire_ext' },
  { key = 'backfire_int', name = 'Backfire (interior)',      ids = { E.BackfireInt },        ini = 'BACKFIRE_INT',         fmod = 'backfire_int' },
  { key = 'transmission', name = 'Transmission whine',       ids = { E.Transmission },       ini = 'TRANSMISSION',         fmod = 'transmission' },
  { key = 'gear_ext',     name = 'Gear shift (exterior)',    ids = { E.GearExt },            ini = 'GEAR_EXT',             fmod = 'gear_ext' },
  { key = 'gear_int',     name = 'Gear shift (interior)',    ids = { E.GearInt },            ini = 'GEAR_INT',             fmod = 'gear_int' },
  { key = 'downshift',    name = 'Downshift',                ids = { E.Downshift },          ini = 'DOWN_SHIFT' },
  { key = 'gear_grind',   name = 'Gear grind',               ids = { E.GearGrind },          ini = 'GEAR_GRIND',           fmod = 'gear_grind' },
  { key = 'tc_ext',       name = 'Traction control (ext)',   ids = { E.TractionControlExt }, ini = 'TRACTION_CONTROL_EXT', fmod = 'tractioncontrol_ext' },
  { key = 'tc_int',       name = 'Traction control (int)',   ids = { E.TractionControlInt }, ini = 'TRACTION_CONTROL_INT', fmod = 'tractioncontrol_int' },
  { key = 'horn',         name = 'Horn',                     ids = { E.Horn },               ini = 'HORN',                 fmod = 'horn' },
  { key = 'bodywork',     name = 'Bodywork rattle',          ids = { E.Bodywork },           ini = 'BODYWORK',             fmod = 'bodywork' },
  { key = 'wind',         name = 'Wind',                     ids = { E.Wind },               ini = 'WIND',                 fmod = 'wind' },
  { key = 'dirt',         name = 'Dirt / gravel',            ids = { E.Dirt },               ini = 'DIRT' },
  { key = 'wheels',       name = 'Wheels (rolling)',         ids = { E.WheelLF, E.WheelRF, E.WheelLR, E.WheelRR },         ini = 'WHEEL',    fmod = 'wheel' },
  { key = 'skid_ext',     name = 'Tyre skid (exterior)',     ids = { E.SkidExtLF, E.SkidExtRF, E.SkidExtLR, E.SkidExtRR }, ini = 'SKID_EXT', fmod = 'skid_ext' },
  { key = 'skid_int',     name = 'Tyre skid (interior)',     ids = { E.SkidIntLF, E.SkidIntRF, E.SkidIntLR, E.SkidIntRR }, ini = 'SKID_INT', fmod = 'skid_int' },
}

D.SLOT_BY_KEY = {}
D.SLOT_BY_FMOD = {}
for _, s in ipairs(D.SLOTS) do
  D.SLOT_BY_KEY[s.key] = s
  if s.fmod then D.SLOT_BY_FMOD[s.fmod] = s end
end

D.ENGINE_KEYS = { 'engine_ext', 'engine_int' }

-- FMOD DSP effects. `i` is the FMOD parameter index of that DSP type; `def` is the
-- value used when the effect is first switched on. `power` makes the slider finer at
-- the low end (handy for frequencies). Integer and boolean FMOD parameters are left
-- out on purpose.
D.DSP = {
  { name = 'lowpass', label = 'Low-pass filter',
    hint = 'Cuts the highs. Muffled, stock exhaust, heard-through-a-wall sound. Resonance adds a peak at the cutoff.',
    params = {
      { i = 0, label = 'Cutoff',    min = 10, max = 22000, def = 4000, fmt = '%.0f Hz', power = 3 },
      { i = 1, label = 'Resonance', min = 1,  max = 10,    def = 1,    fmt = '%.2f' },
    } },
  { name = 'highpass', label = 'High-pass filter',
    hint = 'Cuts the lows. Thinner, raspier, smaller engine. Resonance adds a peak at the cutoff.',
    params = {
      { i = 0, label = 'Cutoff',    min = 10, max = 22000, def = 80, fmt = '%.0f Hz', power = 3 },
      { i = 1, label = 'Resonance', min = 1,  max = 10,    def = 1,  fmt = '%.2f' },
    } },
  { name = 'lowpasssimple', label = 'Low-pass (gentle)',
    hint = 'A soft low-pass with no resonance. Cheap and smooth.',
    params = {
      { i = 0, label = 'Cutoff', min = 10, max = 22000, def = 6000, fmt = '%.0f Hz', power = 3 },
    } },
  { name = 'highpasssimple', label = 'High-pass (gentle)',
    hint = 'A soft high-pass with no resonance. Good for removing rumble.',
    params = {
      { i = 0, label = 'Cutoff', min = 10, max = 22000, def = 60, fmt = '%.0f Hz', power = 3 },
    } },
  { name = 'threeeq', label = '3-band EQ',
    hint = 'Bass, mids and treble. The quickest way to make an engine deeper or brighter.',
    params = {
      { i = 0, label = 'Low',            min = -40,  max = 10,    def = 0,    fmt = '%+.1f dB' },
      { i = 1, label = 'Mid',            min = -40,  max = 10,    def = 0,    fmt = '%+.1f dB' },
      { i = 2, label = 'High',           min = -40,  max = 10,    def = 0,    fmt = '%+.1f dB' },
      { i = 3, label = 'Low/mid split',  min = 10,   max = 2000,  def = 400,  fmt = '%.0f Hz', power = 2 },
      { i = 4, label = 'Mid/high split', min = 1000, max = 22000, def = 4000, fmt = '%.0f Hz', power = 2 },
    } },
  { name = 'parameq', label = 'Parametric EQ band',
    hint = 'Boost or cut one frequency band. Try 1.5-3 kHz for rasp, 80-150 Hz for chest-thumping bass.',
    params = {
      { i = 0, label = 'Frequency', min = 20,  max = 22000, def = 1000, fmt = '%.0f Hz', power = 3 },
      { i = 1, label = 'Width',     min = 0.2, max = 5,     def = 1,    fmt = '%.2f oct' },
      { i = 2, label = 'Gain',      min = -30, max = 30,    def = 0,    fmt = '%+.1f dB' },
    } },
  { name = 'distortion', label = 'Distortion',
    hint = 'Grit and crackle. Small amounts make a cleaner sound angrier; use Mix to blend it in.',
    params = {
      { i = 0, label = 'Drive', min = 0, max = 1, def = 0.3, fmt = '%.2f' },
    } },
  { name = 'fader', label = 'Gain',
    hint = 'Extra gain in decibels on top of the volume slider.',
    params = {
      { i = 0, label = 'Gain', min = -40, max = 10, def = 0, fmt = '%+.1f dB' },
    } },
  { name = 'limiter', label = 'Limiter / maximizer',
    hint = 'Raises quiet parts and stops peaks from clipping, so a loud engine stays clean.',
    params = {
      { i = 0, label = 'Release',  min = 1,   max = 1000, def = 10, fmt = '%.0f ms', power = 2 },
      { i = 1, label = 'Ceiling',  min = -12, max = 0,    def = 0,  fmt = '%.1f dB' },
      { i = 2, label = 'Maximize', min = 0,   max = 12,   def = 0,  fmt = '%+.1f dB' },
    } },
  { name = 'normalize', label = 'Normalize',
    hint = 'Evens out the level over time. Quiet idle gets louder, peaks stay put.',
    params = {
      { i = 0, label = 'Fade time',  min = 0, max = 20000, def = 5000, fmt = '%.0f ms', power = 2 },
      { i = 1, label = 'Threshold',  min = 0, max = 1,     def = 0.1,  fmt = '%.2f' },
      { i = 2, label = 'Max boost',  min = 1, max = 100,   def = 20,   fmt = 'x%.0f', power = 2 },
    } },
  { name = 'echo', label = 'Echo',
    hint = 'Repeats the sound. Short delays (40-120 ms) give a canyon or underground-car-park slap.',
    params = {
      { i = 0, label = 'Delay',    min = 10,  max = 2000, def = 120, fmt = '%.0f ms', power = 2 },
      { i = 1, label = 'Feedback', min = 0,   max = 100,  def = 25,  fmt = '%.0f%%' },
      { i = 2, label = 'Dry',      min = -80, max = 10,   def = 0,   fmt = '%.1f dB' },
      { i = 3, label = 'Wet',      min = -80, max = 10,   def = -8,  fmt = '%.1f dB' },
    } },
  { name = 'sfxreverb', label = 'Reverb',
    hint = 'Room and tunnel ambience. Longer decay = bigger space.',
    params = {
      { i = 0,  label = 'Decay',       min = 100, max = 20000, def = 1500,  fmt = '%.0f ms', power = 2 },
      { i = 1,  label = 'Early delay', min = 0,   max = 300,   def = 20,    fmt = '%.0f ms' },
      { i = 2,  label = 'Late delay',  min = 0,   max = 100,   def = 40,    fmt = '%.0f ms' },
      { i = 4,  label = 'HF decay',    min = 10,  max = 100,   def = 50,    fmt = '%.0f%%' },
      { i = 5,  label = 'Diffusion',   min = 0,   max = 100,   def = 100,   fmt = '%.0f%%' },
      { i = 6,  label = 'Density',     min = 0,   max = 100,   def = 100,   fmt = '%.0f%%' },
      { i = 9,  label = 'High cut',    min = 20,  max = 20000, def = 20000, fmt = '%.0f Hz', power = 3 },
      { i = 11, label = 'Wet',         min = -80, max = 20,    def = -10,   fmt = '%.1f dB' },
      { i = 12, label = 'Dry',         min = -80, max = 20,    def = 0,     fmt = '%.1f dB' },
    } },
  { name = 'chorus', label = 'Chorus',
    hint = 'Thickens the sound, like several engines slightly out of step.',
    params = {
      { i = 0, label = 'Mix',   min = 0, max = 100, def = 50,  fmt = '%.0f%%' },
      { i = 1, label = 'Rate',  min = 0, max = 20,  def = 0.8, fmt = '%.2f Hz' },
      { i = 2, label = 'Depth', min = 0, max = 100, def = 3,   fmt = '%.1f%%' },
    } },
  { name = 'flange', label = 'Flanger',
    hint = 'A sweeping jet-like whoosh.',
    params = {
      { i = 0, label = 'Mix',   min = 0,    max = 100, def = 50,  fmt = '%.0f%%' },
      { i = 1, label = 'Depth', min = 0.01, max = 1,   def = 1,   fmt = '%.2f' },
      { i = 2, label = 'Rate',  min = 0,    max = 20,  def = 0.1, fmt = '%.2f Hz' },
    } },
  { name = 'tremolo', label = 'Tremolo / chopper',
    hint = 'Pulses the volume. Low rates make a lumpy cam idle; high rates chop.',
    params = {
      { i = 0, label = 'Rate',  min = 0.1, max = 20, def = 5,   fmt = '%.2f Hz' },
      { i = 1, label = 'Depth', min = 0,   max = 1,  def = 1,   fmt = '%.2f' },
      { i = 2, label = 'Shape', min = 0,   max = 1,  def = 0,   fmt = '%.2f (0 sine, 1 triangle)' },
      { i = 3, label = 'Skew',  min = -1,  max = 1,  def = 0,   fmt = '%+.2f' },
      { i = 4, label = 'Duty',  min = 0,   max = 1,  def = 0.5, fmt = '%.2f' },
    } },
  { name = 'pitchshift', label = 'Pitch shift (keeps speed)',
    hint = 'Moves the tone up or down without changing how fast the sound plays, unlike the Pitch slider.',
    params = {
      { i = 0, label = 'Pitch', min = 0.5, max = 2, def = 1, fmt = 'x%.3f' },
    } },
}

D.DSP_BY_NAME = {}
for _, d in ipairs(D.DSP) do D.DSP_BY_NAME[d.name] = d end

-- FMOD parameters the app looks for on each event. Only the ones the event really
-- has are listed in the Parameters tab; any other name can be added by hand there.
D.PROBE_PARAMS = {
  'rpms', 'throttle', 'boost', 'load', 'gear', 'speed', 'drivetrain_speed',
  'limiter', 'surface', 'slip', 'skid', 'damage', 'distance', 'velocity',
  'turbo', 'rpm', 'kmh', 'brake', 'clutch', 'camera', 'interior',
}

-- Built-in sound characters for the engine (exterior and interior). They replace
-- volume, pitch and effects on both engine sounds and leave everything else alone.
D.PRESETS = {
  { name = 'Stock', hint = 'Back to the car\'s own engine sound: no effects, default volume and pitch.',
    engine = { volume = 1, pitch = 1, dsp = {} } },
  { name = 'Straight pipe', hint = 'Louder, brighter and a little gritty.',
    engine = { volume = 1.35, pitch = 1, dsp = {
      highpasssimple = { p = { p0 = 55 } },
      threeeq = { p = { p0 = 4, p1 = 0, p2 = 3, p3 = 300, p4 = 3500 } },
      distortion = { p = { p0 = 0.18 }, mix = 0.6 },
    } } },
  { name = 'Deep & bassy', hint = 'Heavier low end, slightly lower note.',
    engine = { volume = 1.1, pitch = 0.94, dsp = {
      threeeq = { p = { p0 = 6, p1 = -1, p2 = -3, p3 = 350, p4 = 4000 } },
      parameq = { p = { p0 = 110, p1 = 1.2, p2 = 5 } },
    } } },
  { name = 'Raspy', hint = 'Boosted upper mids and a touch of drive.',
    engine = { volume = 1.1, pitch = 1, dsp = {
      parameq = { p = { p0 = 2400, p1 = 1.4, p2 = 8 } },
      distortion = { p = { p0 = 0.3 }, mix = 0.5 },
    } } },
  { name = 'Muffled', hint = 'Quiet stock exhaust, closed windows.',
    engine = { volume = 0.85, pitch = 1, dsp = {
      lowpass = { p = { p0 = 2200, p1 = 1 } },
      threeeq = { p = { p0 = 2, p1 = 0, p2 = -6, p3 = 400, p4 = 4000 } },
    } } },
  { name = 'Race interior', hint = 'Loud, compressed, no insulation.',
    engine = { volume = 1.45, pitch = 1, dsp = {
      limiter = { p = { p0 = 30, p1 = -1, p2 = 6 } },
      threeeq = { p = { p0 = 3, p1 = 2, p2 = 2, p3 = 400, p4 = 4000 } },
      distortion = { p = { p0 = 0.12 }, mix = 0.5 },
    } } },
  { name = 'Tunnel', hint = 'Echo and reverb, as if you were always in a tunnel.',
    engine = { volume = 1, pitch = 1, dsp = {
      echo = { p = { p0 = 70, p1 = 20, p2 = 0, p3 = -10 } },
      sfxreverb = { p = { p0 = 2600, p11 = -6, p12 = 0 } },
    } } },
  { name = 'Quiet', hint = 'Half volume, everything else stock.',
    engine = { volume = 0.5, pitch = 1, dsp = {} } },
}

return D
