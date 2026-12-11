# 🌹 Blue Rose 3D

A glowing blue rose that grows and blooms, rendered entirely in Python and built to be recorded as a vertical (9:16) Instagram Reel.

Made by **[Brands by Muse](https://www.instagram.com/brandsby.muse)** as a creative-coding experiment.

<!-- After you upload preview.png to this repo, delete this line and uncomment the next one -->
<!-- ![Blue Rose preview](preview.png) -->

## What it does

- Loads a 3D rose model (`.glb`) and renders it with a custom **software 3D engine** (pygame + NumPy, no GPU or shaders).
- Animates a 15-second story: the stem grows, a bud appears, the rose blooms, then it fades to black. The loop is seamless.
- Adds neon rim lighting, a real bloom/glow pass, twinkling sparkles, floating light motes, a vignette and film grain.
- Has a **record mode** that renders frame by frame, so the final video is smooth even on a slow computer.

## Requirements

- Python 3.10 or newer
- A rose 3D model in `.glb` format (**not included**, see below)
- [ffmpeg](https://ffmpeg.org/) (only to turn the frames into a video)

## Quick start (Windows)

```bash
git clone https://github.com/brandsbymuse/blue-rose-3d.git
cd blue-rose-3d
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Put your model next to the script and name it `rose.glb`, then:

```bash
python blue_rose.py
```

On macOS or Linux, activate the environment with `source venv/bin/activate` instead.

## Getting a model

**The 3D model is not included in this repo.** Models have their own licenses, and I do not have the right to redistribute someone else's work.

1. Download a free rose model, for example from [Sketchfab](https://sketchfab.com/features/free-3d-models) (use the download filter) or another site.
2. **Check the license on the model's page.** Some require credit, and some forbid commercial use. If you post the result on a business account, make sure the license allows it.
3. Save it as `rose.glb` next to `blue_rose.py`, or point to it directly:

```bash
python blue_rose.py --model path/to/your_rose.glb
```

**What the model needs to look right**

- One rose standing upright (Y axis up), with the stem and leaves at the bottom and the flower head in the **top part** of the model.
- A single mesh or several meshes in one file. Around 10,000 to 30,000 triangles works well.

The script scales and centers the model automatically. Different models may need small tweaks to the settings below.

## Record the reel

```bash
python blue_rose.py --record
```

This saves every frame as a PNG in a `frames/` folder (450 frames, 15 seconds at 30 fps). It takes a few minutes. Then run the ffmpeg command the script prints, which looks like this:

```bash
ffmpeg -framerate 30 -i frames/f_%04d.png -vf "scale=1080:1920:flags=lanczos" -c:v libx264 -pix_fmt yuv420p -crf 14 -preset slow blue_rose_loop.mp4
```

Do not screen-record the live window. It renders in plain Python, so the live preview may run below 30 FPS and the recording would stutter. Record mode avoids that.

## Customize

Everything is controlled from the top of `blue_rose.py`:

| Setting | What it changes |
|---|---|
| `RW, RH` | Render size (default 720x1280). Higher is sharper but slower. |
| `LOOP_SECONDS` | Length of the whole animation. |
| `FOV`, `CAM_Z`, `CENTER_Y` | Camera zoom and framing. |
| `DEEP`, `MID`, `TIP` colors (inside `main`) | The petal color ramp. Change these for a red or purple rose. |
| `apply_bloom` | Strength of the glow. |
| `NUM_SPARKLES` | Number of twinkling points on the rose. |

The animation timeline lives in the frame loop under `# ---- timeline`: `grow` (stem), `bud` (bloom opening), and `fade`.

## How it works (short version)

1. **Load and normalize** the model, then smooth the normals while keeping the petal folds.
2. **Pose** every vertex each frame: the bloom region expands and tilts toward the camera, and the whole plant sways.
3. **Shade** each triangle with a light, a fresnel rim glow, and depth-based darkening.
4. **Draw** all triangles back to front (painter's algorithm) with `pygame.draw.polygon`.
5. **Post-process**: additive sparkles, a blurred bright-pass for bloom, vignette, grain.

## Known limitations

- This is a stylized render, not photorealistic. The renderer is software-only, with flat-shaded triangles.
- The bud-opening animation is an approximation. The model is a single mesh, so individual petals cannot move separately.
- The live preview is slow. Use `--record` for the final video.
- For photorealistic results, render a model in Blender instead.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Could not find a rose model` | Place `rose.glb` next to the script, or use `--model`. |
| `No module named 'scipy'` warning | Run `pip install scipy`. It is optional but speeds up loading. |
| Rose is tiny, huge, or off-center | Adjust `FOV` and `CENTER_Y`. |
| Flower head looks wrong on my model | The script assumes the bloom starts around 56% of the model height. Change the `0.56` in `main` to match your model. |
| `ffmpeg` is not recognized | Install it, for example `winget install ffmpeg` on Windows, then reopen the terminal. |

## Credits

- Code: [Brands by Muse](https://www.instagram.com/brandsby.muse)
- 3D model: ["Rose 3D"](https://sketchfab.com/3d-models/rose-3d-b1a5133d2af44801be6b775bb936a0e3) by [soufiane oujihi](https://sketchfab.com/soufianeoujihi), licensed under [CC BY 4.0](http://creativecommons.org/licenses/by/4.0/). Recolored and animated in code.

## License

The code is released under the [MIT License](LICENSE). The license does **not** cover any 3D model you use with it.

---

Made something with it? Tag **@brandsby.muse** on Instagram, I would love to see it. 🌹
