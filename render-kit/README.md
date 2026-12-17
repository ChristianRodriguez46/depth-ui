# Render kit

Makes the 3D pictures for Depth UI, in the colors of every theme. Everything is built by code, so there is no Blender file to keep.

| Kind | What you get for each look |
|---|---|
| Object (`objects/`) | A still picture, 960 by 960 and see-through, and a sheet of 35 small frames in which the object turns a little left and right |
| Backdrop (`backdrops/`) | One wide picture, 1600 by 1000 |

There are six looks: three themes, each in light and dark.

## What is here

| Name | What it is | Good for |
|---|---|---|
| `cup` | Black coffee on a saucer, with a few beans | Coffee shops, bakeries |
| `latte` | The same cup with a leaf poured in milk | Coffee shops, cafes |
| `can` | A cold drinks can with a plain flowing band | Drinks, stores, snack bars |
| `folds` | Large soft folds, lit from the side | Behind cards on any page |
| `hills` | Layered hills in mist with a low sun and a lake | Travel, outdoors, events |

## Make the pictures

You need Blender 4.2 or later, and [uv](https://docs.astral.sh/uv/). Run these from the top folder of the repo. `renders` can be any folder outside the repo.

1. Render the frames:

   ```
   blender --background --factory-startup --python render-kit/render.py -- cup ../renders/cup
   ```

   Add look names to make only some (`fig-light fig-dark`). Add `preview` for a quick, small test.

2. Pack them for the web:

   ```
   uv run --with pillow python render-kit/pack.py ../renders/cup cup
   ```

The files land in `assets/objects/cup/` or `assets/backdrops/<name>/`.

## Make your own object

1. Copy `objects/can.py` and give it a new name.
2. Replace what is inside `build(colors, dark)`. It returns a list of everything it made.
3. Build around the middle, standing on the floor (z = 0), with the front toward +X.
4. `FRAMING` at the top says how much of the picture it fills. The camera places itself.

`kit.py` has helpers: `glaze` (soft ceramic), `lathe` (spins a line into a round shape), `tube`, `solid_mesh` and `softbox` (a light that shows up in reflections).

A backdrop works the same way, but its file places its own camera and lights.

## Theme colors

They are in `themes.json`, the same values as in `src/css/themes/`. To add a theme, add two lines: `name-light` and `name-dark`.

## Size limits

| File | Limit |
|---|---|
| Still | 50 KB |
| Sheet of frames | 350 KB |
| Backdrop | 90 KB |

`pack.py` lowers the quality until a file fits and warns if it can't. Fine patterns and noise cost the most, so make shapes simpler first.

## License

What your own script builds is yours. If you use a downloaded model, write its source and license next to the object file, and check that the license allows it on a website. Leave out brand names, logos and label designs.
