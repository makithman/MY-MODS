# AC Skin Color Studio

Pick a car, pick one of its skins, pick a texture, click a colour — and recolour
**only** that colour, leaving everything else in the texture untouched.

Built for this Assetto Corsa install:
`C:\Program Files (x86)\Steam\steamapps\common\assettocorsa` (293 cars detected).

![workflow](doc_shot.png)

## Running it

Double-click **`AC Car Studio.bat`** (or **`AC Skin Color Studio.bat`**, which
opens the same window), or:

```powershell
python "C:\Program Files (x86)\Steam\steamapps\common\assettocorsa\ac_skin_studio\ac_skin_studio.py"
```

The window, **AC Car Studio**, has two tabs:

- **PAINT & LIVERY** — this skin studio: everything in this README up to
  *Widebody & Body Kit tab*.
- **WIDEBODY & BODY KIT** — the Widebody Lab (`widebody_lab_obj.py`): flares
  the arches, adds aero and sets the stance on the car's `.kn5` model. See
  [Widebody & Body Kit tab](#widebody--body-kit-tab).

`Widebody Lab OBJ.bat` opens the same window on the Widebody tab; drop a
`.kn5` or `.obj` on it to open that file there. Either tool still runs on its
own with `--standalone`, and `widebody_lab_obj.py ... --export out.kn5` still
works with no window.

Needs Python 3.9+, `pillow` and `numpy` (both already installed here).
The Widebody tab also needs `kn5_format.py` next to the app, and uses
`moderngl` + `pyopengltk` for its GPU preview (it falls back to a CPU preview
without them).
Point it at a different install with `--root "D:\...\assettocorsa"`, or with the
**Change AC folder…** button — the choice is remembered in `ac_root.txt`.

## Workflow

1. **Car** — dropdown of every car in `content\cars`, shown by brand and real
   name from `ui_car.json`. The box above it filters the list as you type.
2. **Skin** — every folder in `<car>\skins`, labelled with the display name from
   `ui_skin.json`.
3. **Texture** — every image in the skin folder, with its size, DDS compression
   and file size. The list is ordered so the car's paint sheet comes first and
   normal maps, plates, crew and the `livery.png` badge sink to the bottom.
4. **Click the colour you want on the texture** (or click one of the palette
   swatches sampled from it).
5. Set **view** to *highlight* or *isolate* to see exactly which pixels are
   selected, and tune the tolerances until the selection is clean.
6. **Recolour** — shift the hue, or replace with a colour you choose.
7. **Apply edit**, then **Save as NEW skin…**.

Want words and artwork on the car rather than a different colour? That is the
**Livery builder** tab, below.

## Livery builder

![livery builder](doc_livery.png)

The third tab puts your own text and artwork on the skin. It works on the
texture that is selected in the list, which for most cars is the paint sheet,
so an element lands on the car wherever that part of the sheet is mapped.

**Elements** — `+ Text` and `+ Pattern` add one. The list keeps them in
drawing order; `Up` / `Down` restack, `Clone` duplicates, `on` hides one
without deleting it. Every element has its own colour, size, rotation and
opacity.

**Text** — type it, then pick any font installed on this machine (147 were
found here), or `File…` for a `.ttf` / `.otf` you downloaded. Impact is the
default, being the classic livery face.

| Control | What it does |
|---|---|
| letter space | spreads the letters out, or tightens them |
| outline | a second colour drawn around the glyphs — keeps text readable on a busy sheet |
| gradient | the fill fades from the colour into the 2nd colour, top to bottom |

**Patterns** — weed leaf, buds, flames, fire, smoke, flower, flower with many
petals, mushroom, pills, skull, star, lightning, paint splatter, tribal
swoosh, heart, checker block, camo blobs and stripes. They are drawn as
vectors, so they stay crisp at any size. Several are two-tone and use the 2nd
colour for their detail — the pistils on a bud, the spots on a mushroom, the
inner licks of a flame. `Shuffle` re-rolls the ones built from randomness
(splatter and camo).

**Repeat it over the whole texture** tiles the pattern across the sheet —
`across` sets how many fit in a row, `scatter` knocks them off the grid so it
does not look like wallpaper. A tiled weed leaf at 8 across covers a whole car.

**Placing** — click the texture to drop the selected element where you
clicked, or use the `across (x)` / `down (y)` sliders, or `Centre`. Drag to
pan and the wheel to zoom, as everywhere else.

**Bake decals into the texture** writes them into the pixels at full
resolution (the live view is the proxy, so the result is sharper than the
preview). Baking is one undo step. The texture's alpha channel — the gloss and
metallic mask AC reads — is left exactly as it was, so a decal takes the shine
of the paint underneath it. The one exception is a sheet the game tints with a
detail texture (see *Paint under a detail texture* below): there the decal's
texels get alpha 255 so it shows in its own colours. Then save with **Save as
NEW skin…** as usual.

Decals do not show up as artwork on the **Car preview** tab: that is a recolour
of a flat render, and there is no way to project texture artwork onto it. A
decal only moves the preview's colours when it covers a large share of a paint
colour (a pattern tiled over the whole sheet, say). Take a showroom screenshot
if you want a preview picture that shows the livery.

## Widebody & Body Kit tab

The second tab is the Widebody Lab, and it follows the car picked on the
paint side. Open the tab and it loads that car's main model: the file
`data/lods.ini` names when the car's data folder is unpacked, otherwise the
biggest `.kn5` in the car folder (leaving out `collider.kn5`). Pick another
car on the paint side and the tab loads that one the next time you open it.
**Open the picked car** reloads it; **Load .obj / .kn5** opens any other
file, which then stays until you load something else.

- Presets and sliders shape the arches, skirts, splitter, diffuser and roof;
  the parts list picks which meshes move. Right-click a slider to reset it.
- **Export .kn5** writes the edited model. Only the vertices that moved are
  rewritten — textures, materials, shaders and the node tree go back out
  exactly as they came in. Writing over the car's own `.kn5` keeps the
  original as `<name>.kn5.bak` the first time.
- Camber is preview-only on a `.kn5`: AC spins each wheel about its own axle,
  so a tilted wheel mesh would wobble. Set `STATIC_CAMBER` in the car's
  `data/suspensions.ini` instead. Wheel track moves the wheel meshes only.
- Only the main model is edited; the car's distant-view LODs (`_B`, `_C`,
  `_D`) and `collider.kn5` stay stock.
- Cars protected by Custom Shaders Patch keep their real meshes encrypted
  inside the `.kn5`. The tab says so when it opens one: edits to those meshes
  most likely will not show in game.

The keyboard shortcuts under *Keys* belong to the paint side; they do
nothing while the Widebody tab is in front.

## Flames tab and Flame editor

The FLAMES tab has two pages. **Colours & sizes** is the flame texture
recolour and the length / width sliders. **Flame editor** edits the car's
`data\flames.ini` one flame at a time:

- Pick a flame in the list, then type its position, direction, width at the
  exit and tip, and length, or nudge it with the step buttons.
- **Add flame**, **Duplicate**, **Mirror to other side** and **Delete** change
  the list. **Make a row** puts copies every *Spacing* metres along X, Y or Z
  (a negative spacing runs the other way); **Make a fan** fans copies across
  the *Spread* from the same spot. *Variation* changes their length and width
  by up to that percent.
- The top and side sketches show the flames as they are now, before Save.
- The editor works on the selected car's own `data\flames.ini`, read when you pick the car.
  Nothing is created until you press the purple **Export to selected car** button.
  That button writes the flame shapes to `flames.ini` and also, when the Colours &
  sizes page has the car's flame textures loaded, writes their colour and the
  in-game `COLOR_MULT`, so one press applies both.
- **GENERATE / Save as new car** export the editor's unsaved edits first, and the
  new car keeps the selected car's own flame positions. The drift package only
  writes its generic rear-exhaust flames for a car that has no flames at all.
  The Flame length / size sliders change sizes only, never positions.
- Every edit shows on the **Widebody 3D view** straight away (before Export), so you can
  see the result first. The file on disk changes only when you press Export.
- A packed car (`data.acd` only) is read without changing it; Export unpacks it and
  renames `data.acd` to `data.acd.bak`, so the game loads the edited folder.
- The saved sizes are kept in step with the Flame length / size sliders: a
  copy of the flames divided by the sliders goes to
  `flames.ini.before-flamesize`. Apply to ALL flames and GENERATE scale from
  that copy, so they keep your edits instead of undoing them.

### Flame colour in the game

CSP draws its own exhaust flames and does not take their colour from
`texture\flames`. Their colour is `[PARTICLES_FX_EXHAUST_FLAMES] COLOR_MULT` in
`extension\ext_config.ini`, a multiplier on CSP's warm (orange) base flame.
**Apply to ALL flames**, **Export to selected car** and **GENERATE** now all
write it. The app puts CSP's base colour through the same hue / saturation /
brightness / tint settings as the textures, and `COLOR_MULT` is new ÷ base.
For bright blue, set **Tint colour** to blue and **Tint amount** to 1.
`ext_config.ini` gets a `.before-flames` copy the first time.

- CSP's base colour is an estimate (`CSP_FLAME_BASE` in `ac_skin_studio.py`),
  because CSP ships no shader source. It is kept slightly warm so blue edits
  don't drift to cyan. The old multiplier (new ÷ old texture average) turned
  blue edits green in the game.
- **Saturation** works on the final colour, after the tint. Above x1 it
  pushes the weaker channels towards 0, so x1.5-x2 gives a deep, pure colour.
  It used to act before the tint, where the near-grey flame textures had
  nothing to boost, and with a tint it made the colour greyer.
- **Apply to ALL flames** changes flame sizes only when the Flame length /
  size sliders were moved since the car was picked. A colour-only Apply
  leaves `flames.ini` alone.
- **Flame size** box: **Length** and **Width** are percent of the flames as
  they are now (100 % = no change, 10-500 %, Ctrl+click to type any value).
  Quick buttons per row: -25%, +25%, x2, and 100% to cancel. **Link length
  and width** moves both together. While you drag, the Widebody 3D view shows
  the new size before anything is written. **Apply size only** writes just the
  sizes (no textures, no colour); **Apply to ALL flames** writes colour and
  sizes. After an apply both go back to 100 %. **Reset sliders** puts them back
  to 100 % too.
- With unsaved Flame editor edits, a size apply scales the editor's list and
  **Export** writes it. A Length / Width change that is not applied yet stays
  pending through an Export.
- Underneath, the old x-multipliers of the stored originals still drive
  GENERATE and the size copy (`flames.ini.before-flamesize`, default x30). If
  that copy no longer matches `flames.ini`, Apply and GENERATE re-sync it first
  instead of jumping back to old sizes. The size step edits `ext_config.ini` as
  it is now, so the in-game colour (`COLOR_MULT`) is kept. Before, it rebuilt
  the file from its old copy and wiped the colour.
- The line under the size controls shows the current LSIZE / VSIZE values
  (average over the flames) and what Apply will make of them.

## Colour isolation

The selection is a soft mask built in HSV, so a recolour keeps the paint's
shading, highlights, flake and dirt instead of flattening it.

| Control | What it does |
|---|---|
| **hue+sat+val** | matches one specific shade |
| **hue only** | every tone of that colour — shadowed and highlighted paint included. **Best for car paint.** |
| **rgb** | plain distance in RGB |
| hue / sat / val tol | how far from the picked colour still counts |
| min sat | ignores near-greys, so a red pick doesn't grab grey panels |
| edge soft | ramps the selection out instead of cutting it hard — stops jagged edges on DXT-compressed textures |
| feather / grow-shrink | blurs or expands the mask in pixels |
| **keep shadows / keep highlights** | pushes very dark and very bright pixels out of the selection, so chrome, glass, black trim and specular hits stay as they were |
| contiguous | only the patch you clicked, not every matching pixel on the sheet |
| invert | select everything *except* that colour |

**Recolour** has two modes. *Replace with colour* sets the hue absolutely and
offsets saturation and brightness, which keeps every bit of shading detail —
switch **preserve shading** off if you want a flat fill instead. *Shift / tune*
rotates the hue and scales saturation, brightness and contrast. **Strength**
blends the whole thing back toward the original.

## Views

- **mask off / highlight / isolate / mask only** — see the selection directly.
- **alpha** — AC uses a skin's alpha channel as a gloss/metallic mask, not as
  transparency. This shows it so you can check it; the editor never alters it,
  except on a sheet tinted by a detail texture, where repainted texels are
  saved with alpha 255 (see *Paint under a detail texture*).
- **Car preview** tab — recolours the skin's `preview.jpg` render from the
  changed DDS: every edited texture is compared with its original file, and
  the colour change measured there is carried over to the car in the render.
  It includes live slider moves, applied edits and every texture you edit in
  the skin. What you see here is what gets written as the new skin's preview
  when you save.
- **Livery builder** tab — the texture with your text and patterns drawn over
  it, before they are baked in.

Click to sample, drag to pan, wheel to zoom, `f` to fit, `1:1` for actual
pixels.

## Saving

The **3 · APPLY & SAVE** panel is pinned to the bottom right, so it stays
reachable however small the window is.

- **Save as NEW skin…** (recommended) copies the whole skin folder to a new
  name, writes the edited texture into the copy and sets `skinname` in its
  `ui_skin.json`. Your original skin is never touched, and the new one shows up
  in AC straight away.
- **A new preview picture** is generated with it, so the new skin does not
  inherit the source skin's picture in the AC skin list and in Content
  Manager. It is generated from the changed DDS: each edited texture is
  compared with the source skin's file, colour by colour, and the source
  skin's render is recoloured by what actually changed — whether that came
  from layers, Randomize, a contiguous pick or a baked pattern — at the
  picture's own resolution, and written over the copied `preview.jpg` (or
  `preview.png`, whichever that skin uses). Untick **generate a new preview
  picture** in the save dialog to keep the original one instead. It is a
  recolour of a render, not a new render: a skin whose paint changes shape,
  rather than colour, still needs a real showroom screenshot. Skins with no
  preview file of their own get nothing — there is nothing to recolour.
- **Overwrite** writes in place, after copying the original to
  `<name>.acss-backup` the first time. **Restore** puts that backup back.
- **Export PNG…** writes the edited texture out as a PNG.
- **Folder** opens the skin folder in Explorer.

DDS files are written back in the source's compression: DXT1 stays DXT1,
DXT5 stays DXT5, uncompressed stays uncompressed. DXT3 and BC7/DX10 sources are
written as DXT5, because Pillow cannot encode those two and DXT5 carries the
same alpha. Saved files have no mipmaps; AC loads them fine.

## Keys

| | |
|---|---|
| `Ctrl` + `Z` / `Ctrl` + `Y` | undo / redo (10 steps) |
| `Ctrl` + `Enter` | apply edit |
| `Ctrl` + `S` | save as new skin |
| `Ctrl` + `1` … `4` | jump to the PAINT, TYRES, FLAMES or WIDEBODY tab |
| `Ctrl` + `F` | find a car in the list (`Esc` clears the search) |
| `f` | fit the texture to the window (ignored while typing in a box) |
| right-click a colour chip | copy its hex code |
| `F1` | help |

## Things worth knowing

- **About a third of the cars here (98 of 291) have no paint texture in their
  skin folders.** Those are mostly stock Kunos cars that keep the paint inside
  the car's `.kn5` model, so their skins only carry a badge, plates and crew
  textures. The app says so in the status bar when you open one. Nothing can
  recolour those without a `.kn5` editor — the other ~190 cars, including every
  modded one here, work fully.
- Editing runs on a downscaled proxy so the sliders stay live; **Apply edit**
  recomputes the mask and the recolour at full resolution, in bands, so a 4K
  texture does not blow up memory.
- Uncompressed DDS files are read and written directly rather than through
  Pillow, whose uncompressed path takes about nine seconds for a 2048×2048
  where DXT5 takes a fiftieth of a second. Around two dozen of the mod cars
  here ship uncompressed body textures; they now open in about a third of a
  second. Odd variants (24-bit, 16-bit, padded rows) still go through Pillow.
- Very large textures (over 48 MB — some mods ship 8K AO maps) ask for
  confirmation before loading.
- **Pillow 13 resizes RGBA images in premultiplied-alpha space**, which drags
  the colour of low-alpha pixels toward black. An AC skin keeps a gloss mask in
  its alpha channel, not transparency, and 83% of a typical paint sheet has a
  low alpha — so on Pillow 13 the proxy came out almost black, and with it the
  texture view, the sampled palette and the selection preview. Colour and alpha
  are now resized separately (`resize_rgba`), which the screenshot above shows.
  The saved pixels were never affected: full-resolution work does not resize.
- **Paint under a detail texture.** Most cars here colour their paint with a
  detail texture: the paint material (`useDetail = 1`) multiplies the sheet by
  `txDetail` wherever the sheet's alpha is below 255. On every VDC car the
  body sheet (`EXT_BODY.dds`) is a white sheet with alpha 0, and each skin's
  `EXT_DETAIL.dds` holds the colour — bayside blue is RGB 0, 33, 93. New paint
  written into that sheet used to be multiplied by the old colour in game (red
  × blue is black, blue drops to a third), so it came out dark and weak.
  Every save now writes **alpha 255 on the texels the edit repainted**, so the
  game shows them exactly as painted; texels left alone keep their alpha and
  look as before. This covers Generate, Save as NEW skin, Overwrite, Bake, the
  6000×6000 save and the new car's HIRES skin, and the preview picture is
  measured in the colours the game shows. It is skipped when the detail is
  nearly white (under 10 % darker, e.g. `gravygarage_street_s13_tim`), when
  the paint material is see-through, or when the car's CSP config reads the
  diffuse alpha as a mask on the paint (`UseDiffuseAlphaAsMask = 1` and the
  like). Parts another material draws from the same sheet with a different
  detail — the black plastic skirts on the S15 and GT86 — are found from the
  `.kn5` UVs and left alone. The detail textures themselves are never changed.
- Text is drawn with the fonts already installed on this machine, read once on
  first use of the Livery builder tab. Patterns are drawn as polygons at 3×
  size and downsampled, so they have clean edges at any size.
- Hover any button or colour chip for a short note. A `●` in front of the
  window title means there are edits that have not been saved to disk yet.
- The window reopens where you left it. If that spot is now off the desktop
  (a monitor was unplugged, say), it is moved back onto the screen.
- `ac_studio_debug.log` rolls over to `ac_studio_debug.log.1` once it passes
  2 MB, so it does not grow without limit.

## Mini Random Car Gen

Double-click **`Mini Random Car Gen.bat`** (`mini_car_gen.py`). One small
window builds a new car from any car in the library. It is laid out in six
numbered steps, each with a line saying what it does and a hover note on every
control; it uses the Bahnschrift font (Segoe UI where that is missing):

- **Car** — pick one, or tick *random car every build* (cars whose folder
  starts with a group symbol, i.e. ones you already made, are left out; cars
  with no paint texture in their skin are skipped).
- **Paint - 2 colours** — click a chip to pick a colour, or **RANDOM** for a
  vivid pair (*Opposites*, *Any two* or *Close shades*).
- **Tiled picture (PNG)** — Browse to your PNG and set **Size** (share of the
  paint sheet), **Tiles across** (density), opacity, random turn, random size
  and gap. The preview shows the whole sheet. The PNG keeps its own colours
  unless *tint the PNG in the two paint colours* is ticked; with no PNG a
  random pattern in the two colours is tiled. *Random words too* adds the
  RANDOM LOOK words.
- **Widebody - fenders + wheel track only** — starts from the stock body and
  changes only these, front and rear apart: **width** (how far the fenders
  flare out), **size** (the fender arch radius) and **track** (how far the
  wheels move out, per side). No side skirts, bumper tuck, arch lift, camber
  or preset are added (the studio's RANDOM LOOK button still uses its Drift
  Stagger preset). RANDOM keeps the rear at least as wide as the front and
  each wheel track inside its fender.
- **Flames** — a colour (or one of the paint colours) and Length / Width in %.
  100 % is the flame size the studio's own GENERATE gives with the FLAMES tab
  as you last left it.
- **Text on the car** — words painted on the paint sheet: your own words
  (comma separated), the car's short name (e.g. SILVIA PS13), your folder tag,
  and built-in drift words for the other spots. Your words, the name and the
  tag are always painted; how many words, their sizes and outline are set on
  sliders. Words are placed on the painted panels (not the black gaps between
  them), so they show on the car in the CM showroom and in game.
- **Fonts** — every word gets its own font: *Random bold fonts* (the bold,
  readable fonts installed), *Random from all fonts* (symbol fonts such as
  Wingdings left out), or *Only the fonts I tick* in the list (tick one font
  to use only that one). Hover a font to preview it. A font that cannot draw
  a word's letters is never used for it.
- **Content Manager icons + dash** — one font per car is also used for the
  skin icon (`livery.png`: both colours split corner to corner with the text),
  the car badge (`ui/badge.png`) and the in-car digital dash: the car's
  `data/digital_instruments.ini` is pointed at an Assetto Corsa dash font made
  from the chosen Windows font (`content\fonts\mcg_<font>.png` + `.txt`, made
  once and reused; the original ini is kept as `.before-fonts`). The icon /
  badge text is `{tag}` (your folder tag), `{name}` (the short car name) or
  anything you type. Cars without a digital dash are left as they are.
- **Content Manager car details** — Content Manager draws every car's name and
  details in its own font, and a car cannot change that font, so the letters
  themselves are swapped for Unicode's styled alphabets (`cm_text_styles.py`):
  bold, italic, script, fraktur, double-struck, monospace, circled, fullwidth,
  small caps and more, one style per car (or a random one). Windows draws them
  with its fallback fonts (Segoe UI Symbol), so the new car's **name** (the
  folder tag stays plain), **description**, **author**, **skin name** and,
  if ticked, **brand** show in that style in CM's lists and car page.
  *Write the build details* adds the colours, widebody, flames, words and font
  of the build at the top of the description. The new car's `ui_car.json` is
  kept once as `ui_car.json.before-style`. Note: CM's search box matches styled
  names only by their styled letters, and an in-game app that draws its own
  font may show boxes for them.
- **RANDOMIZE ALL** rolls colours, tile, widebody, flames and word sizes. Each section has
  its own **RANDOM** and a *new … for every car* tick: ticked sections roll new
  values after every car, so *Cars to build: 10* makes ten different cars.
  Picking a colour or moving a slider by hand turns that section's tick off.
- **GENERATE CAR** builds with the settings shown; **STOP after this car**
  ends a run of several between cars.

It runs AC Car Studio hidden behind the window (**show full studio** brings it
up) and builds through the same path as the RANDOM LOOK + WIDEBODY button: a
new car folder named with the folder tag, with only the new skin, the widebody
baked into its `.kn5`, the flames coloured and sized, and grip / power from the
TYRES tab as you last left it. The original car is never changed. Its
settings are kept in `studio_settings.json` under `mini_gen`.

## AC Car Combiner (terminal)

Double-click **`AC Car Combiner.bat`**. It asks five questions and builds a
brand-new car in `content\cars\<new id>`:

1. **Body car** — the look and the chassis: 3D model and LODs, interior,
   lights, cameras, suspension, tyres, brakes, aero, CSP extension, and the
   paint the new liveries start from.
2. **Engine car** — the powertrain: `engine.ini`, `power.lut`, turbo
   controllers, `drivetrain.ini`, electronics, AI shift points, fuel use,
   the gear / final-drive / diff / turbo options of the setup menu, and the
   engine sound.
3. **Widebody kit** — one of the Widebody Lab presets, applied to every
   LOD of the body car's model. `TRACK` in `suspensions.ini` is widened by
   75% of the flare on each side so the wheels fill the new arches.
   Camber stays as it was (it cannot be baked into a `.kn5`).
4. **Liveries** — how many, which colours (or a random mix), and whether
   they get designs (stripes, camo, splatter, flames, checker, tribal,
   lightning, stars, skulls). Each livery is a full skin: the repainted
   texture, a recoloured `preview.jpg`, a `livery.png` swatch and a
   `ui_skin.json`.
5. **Name** and folder id.

What it does under the hood:

- Both cars' `data.acd` files are read directly (the same format Content
  Manager's *Unpack data* reads), so packed cars work without unpacking
  them first. The new car gets an unpacked `data` folder.
- Weight moves 25% of the way from the body car's toward the engine car's.
  Fuel consumption comes from the engine car. Powertrain files whose names
  the body car still uses for something else are renamed `pt_<name>`.
- The sound bank is copied as `<new id>.bank` and `GUIDs.txt` is rewritten
  for the new car (Kunos cars, whose GUIDs live in `content\sfx`, included).
- **Paint.** For most mod cars the colour is in the skin's paint sheet,
  which is repainted. The template is the skin whose paint is the cleanest
  to repaint, so never a black one. Kunos cars keep a white sheet inside
  the model and colour it per skin with `metal_detail.dds`. For those the
  detail texture is recoloured, and designs go into an override of the
  sheet.
- `ui_car.json` takes the engine car's power and torque curves and specs,
  with the new weight.
- The donor cars are never changed. A car this tool built can be built
  again with the same id; it replaces itself. A folder it did not build is
  never overwritten.

No questions asked:

```powershell
python ac_car_combiner.py --body <id> --engine <id> --widebody drift --liveries 6 --name "My Car" --yes
```

`--list` prints every car id; `--widebody none` skips the kit; `--colours
1,4,9` picks palette colours; `--solid` leaves the designs out.

## Layout

```
ac_skin_studio\
  ac_skin_studio.py          the skin studio, and the AC Car Studio window
  widebody_lab_obj.py        the Widebody Lab (the second tab)
  ac_car_combiner.py         AC Car Combiner, the terminal car builder
  AC Car Combiner.bat        launcher for it
  kn5_format.py              reads and writes Assetto Corsa .kn5 files
  AC Car Studio.bat          launcher, paint side
  AC Skin Color Studio.bat   launcher, paint side
  Widebody Lab OBJ.bat       launcher, Widebody side
  README.md
  ac_root.txt                written if you pick a different AC folder
```

`kn5_importer.py` and `kn5_exporter.py` are the Blender add-on's importer
and exporter; the app does not use them.
