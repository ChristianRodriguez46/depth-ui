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

3. Look at all six next to each other:

   ```
   uv run --with pillow python render-kit/sheet.py cup ../renders/cup.png
   ```

## Make your own object

1. Copy `objects/can.py` and give it a new name.
2. Replace what is inside `build(colors, dark)`. It returns a list of everything it made.
3. Build around the middle, standing on the floor (z = 0), with the front toward +X.
4. `FRAMING` at the top says how much of the picture it fills. The camera places itself.

`kit.py` has helpers: `glaze` (soft ceramic), `lathe` (spins a line into a round shape), `tube`, `solid_mesh` and `softbox` (a light that shows up in reflections).

A backdrop works the same way, but its file places its own camera and lights.

## Theme colors

No model has a theme color of its own. They all read `themes.json`, which has the same values as `src/css/themes/`.

| Name | Where it goes |
|---|---|
| `ground` | The page behind the object, and the light around it |
| `raised` | Light parts, such as the inside of a cup |
| `deep` | The body of an object in light looks, its second color in dark ones |
| `spark` | The bright color: the body in dark looks, a band or an edge in light ones |
| `link`, `ink` | Small extra tones |

- **Change a color:** edit its line, then render only that look: add `fig-light` after the output folder.
- **Add a theme:** add two lines, `name-light` and `name-dark`, and a matching file in `src/css/themes/`.

Colors of real things, such as coffee, beans and milk, are at the top of the object's own file or next to the part they color.

## Size limits

| File | Limit |
|---|---|
| Still | 50 KB |
| Sheet of frames | 350 KB |
| Backdrop | 90 KB |

`pack.py` lowers the quality until a file fits and warns if it can't. Fine patterns and noise cost the most, so make shapes simpler first.

## License

What your own script builds is yours. If you use a downloaded model, write its source and license next to the object file, and check that the license allows it on a website. Leave out brand names, logos and label designs.
