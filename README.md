# Lilium

A minimal, full-screen 3D flower experience. The website displays a textured Stargazer lily model with gentle motion; drag to orbit and scroll to zoom. No reference photographs or image gallery are shipped with the website.

The website's model is a CC0 asset from [Mint](https://mint.gg/free-3d-models/pink-lily-flower). A separate parametric lily generator and Blender scene remain available for experimentation; the reference photographs are kept outside the website's public assets and used only by the optional Blender workflow.

## Requirements

- Python 3.11+
- Node.js 20.19+ or 22.12+ and npm (website)
- Blender 4.2+ (desktop scene)

The GLB generator uses only Python's standard library. Blender is not required for the website.

## Website setup

From the project directory in PowerShell:

```powershell
npm install
python scripts\generate_lily.py
npm run dev
```

Open the local address printed by Vite to see the 3D lily. It moves with a subtle damped, breeze-like sway; drag to orbit and scroll to zoom. The scene respects the system's reduced-motion preference.

The site is configured with relative asset paths so it can be published from a GitHub Pages project subpath. The workflow in `.github/workflows/deploy.yml` builds and deploys `dist` on pushes to `main` or `master`; set the repository's Pages source to **GitHub Actions** in repository settings before the first deployment.

To validate a production build:

```powershell
npm run typecheck
npm run build
npm run preview
```

Run `python scripts\generate_lily.py` to regenerate the separate parametric model at `assets\models\lilium-parametric.glb`. The website uses the CC0 model at `public\models\lilium.glb`, so regeneration cannot overwrite it.

## Blender desktop viewer setup

Install Blender 4.2 or newer and make the `blender` command available in PowerShell. Then run:

```powershell
python scripts\generate_lily.py
blender --background --python scripts\create_blender_scene.py
blender viewer\Lilium_001.blend
```

The setup script imports the parametric mesh, builds photo-derived petal materials from the local reference images, adds a camera, lights, and a dark backdrop, and saves an editable scene at `viewer\Lilium_001.blend`. Press **Space** in Blender to play the imported gentle-sway animation. Orbit with the middle mouse button and zoom with the wheel. The reference images are not included in the website build.

## Where to customize the flower

- **Tepal count, plant layout, stem paths, floral anatomy, and spiral leaf placement:** `scripts/generate_lily.py`. Start with `TEPALS_PER_FLOWER` and the `blooms` list inside `build_model()`.
- **Petal shape and plumpness:** edit `petal_point()` for the cup, curvature, and curl; edit `petal_mesh()` for shell thickness, surface resolution, and color falloff.
- **Leaves and stems:** edit `leaf_mesh()`, `tube_mesh()`, and the stem/leaf placement values in `build_model()`.
- **Natural sway and petal motion exported to GLB:** edit the animation keyframes near the end of `build_model()`.
- **Website camera, lighting, and motion:** edit `resizeScene()`, the light setup in `initialize()`, and the timing values in `animate()` in `src/main.ts`.
- **Website presentation:** the minimal scene markup is in `index.html`; visual styling is in `src/style.css`.
- **Blender camera, lighting, render settings, and saved scene:** edit `configure_scene()`, `configure_camera()`, and `make_area_light()` in `scripts/create_blender_scene.py`.

## Project layout

```text
.
├── index.html
├── package.json
├── scripts/
│   ├── create_blender_scene.py
│   └── generate_lily.py
├── assets/
│   ├── models/lilium-parametric.glb
│   └── references/  (Blender workflow only)
├── public/
│   └── models/lilium.glb  (CC0 website model)
├── src/
│   ├── main.ts
│   └── style.css
└── viewer/
    └── Lilium_001.blend  (created by the Blender setup script)
```

## Website model license

The default 3D lily is the CC0 1.0 pink lily model from [Mint](https://mint.gg/free-3d-models/pink-lily-flower). The asset page identifies it as CC0, so no attribution is required.

## Optional Blender reference-photo credits

These images are stored under `assets/references/` and are not copied into the website build.

- Drew de F Fawkes, “Oriental Stargazer Lily (Lilium orientalis 'Stargazer')”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Oriental_Stargazer_Lily_(Lilium_orientalis_%27Stargazer%27)_(51293648081).jpg), [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/).
- Judgefloro, “Lilium Oriental hybrids”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:09017jfLilium_Oriental_hybridsfvf_02.JPG), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- Subhrajyoti07, “Closeup of Stamen and stigma of Lilium 'Stargazer'”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Closeup_of_Stamen_and_stigma_of_Lilium_%27Stargazer%27_(the_%27Stargazer_lily%27).jpg), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Botanical references

- The [Royal Horticultural Society's 'Star Gazer' profile](https://www.rhs.org.uk/plants/71190/lilium-star-gazer-viia-c/details) describes its racemes of upward-facing deep-pink flowers, paler edges, and darker central spotting.
- [Flora of China: *Lilium*](https://efloras.org/florataxon.aspx?flora_id=2&taxon_id=118558) describes the erect leafy stem, usually alternate leaves, six stamens, a three-loculed ovary, and a slender style with a usually three-lobed stigma.
