# Floré — Lilium 001

A photo-informed, animated 3D reconstruction of a Stargazer lily plant. It uses one leafy stem with spirally arranged leaves, three flowers on pedicels, six tepals and six stamens per flower, plus an ovary, style, and three-lobed stigma. The flower meshes and gentle sway are generated in Python and exported as a binary glTF model. The same model is used by the interactive website and the editable Blender scene. The website samples two credited Stargazer lily photographs into the petal textures; all three photographs are available in the reference viewer.

This is a botanically structured parametric reconstruction, not a photogrammetry scan or a complete microscopic model of the plant. Its curved, finely veined tepals use photo-derived color and texture, with softer petal shading and lighting in the interactive view.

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

Open the local address printed by Vite to see the animated interactive 3D lily first. Drag to orbit, scroll to zoom, use **Breeze** for a short wind-driven sway, and use **Reset view** to return to the starting angle. Select a thumbnail or **Photo** to view the credited source photographs.

The site is configured with relative asset paths so it can be published from a GitHub Pages project subpath. The workflow in `.github/workflows/deploy.yml` builds and deploys `dist` on pushes to `main` or `master`; set the repository's Pages source to **GitHub Actions** in repository settings before the first deployment.

To validate a production build:

```powershell
npm run typecheck
npm run build
npm run preview
```

Run `python scripts\generate_lily.py` again after changing the flower geometry. It writes `public\models\lilium.glb`, which the website loads at startup.

## Blender desktop viewer setup

Install Blender 4.2 or newer and make the `blender` command available in PowerShell. Then run:

```powershell
python scripts\generate_lily.py
blender --background --python scripts\create_blender_scene.py
blender viewer\Lilium_001.blend
```

The setup script imports the generated mesh, builds photo-derived petal materials from the local reference images, adds a camera, lights, and a dark backdrop, and saves an editable scene at `viewer\Lilium_001.blend`. Press **Space** in Blender to play the imported gentle-sway animation. Orbit with the middle mouse button and zoom with the wheel.

## Where to customize the flower

- **Tepal count, plant layout, stem paths, floral anatomy, and spiral leaf placement:** `scripts/generate_lily.py`. Start with `TEPALS_PER_FLOWER` and the `blooms` list inside `build_model()`.
- **Petal shape and plumpness:** edit `petal_point()` for the cup, curvature, and curl; edit `petal_mesh()` for shell thickness, surface resolution, and color falloff.
- **Leaves and stems:** edit `leaf_mesh()`, `tube_mesh()`, and the stem/leaf placement values in `build_model()`.
- **Natural sway and petal motion exported to GLB:** edit the animation keyframes near the end of `build_model()`.
- **Photo texture sampling for the website:** edit `SAMPLE_CENTERS` and `createPetalTexture()` in `src/photo-textures.ts`.
- **Website camera, lighting, controls, and motion strength:** edit `resizeScene()`, the light setup in `initialize()`, and the timing values in `animate()` in `src/main.ts`.
- **Website labels and controls:** edit `index.html`; visual styling is in `src/style.css`.
- **Blender camera, lighting, render settings, and saved scene:** edit `configure_scene()`, `configure_camera()`, and `make_area_light()` in `scripts/create_blender_scene.py`.

## Project layout

```text
.
├── index.html
├── package.json
├── scripts/
│   ├── create_blender_scene.py
│   └── generate_lily.py
├── public/
│   ├── models/lilium.glb
│   └── references/
├── src/
│   ├── main.ts
│   ├── photo-textures.ts
│   └── style.css
└── viewer/
    └── Lilium_001.blend  (created by the Blender setup script)
```

## Photograph credits and licenses

The source images are stored in `public/references/` and linked in the website. Their pixels are adapted into generated petal textures; the flower geometry is created by the project.

- Drew de F Fawkes, “Oriental Stargazer Lily (Lilium orientalis 'Stargazer')”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Oriental_Stargazer_Lily_(Lilium_orientalis_%27Stargazer%27)_(51293648081).jpg), [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/).
- Judgefloro, “Lilium Oriental hybrids”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:09017jfLilium_Oriental_hybridsfvf_02.JPG), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
- Subhrajyoti07, “Closeup of Stamen and stigma of Lilium 'Stargazer'”, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Closeup_of_Stamen_and_stigma_of_Lilium_%27Stargazer%27_(the_%27Stargazer_lily%27).jpg), [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

## Botanical references

- The [Royal Horticultural Society's 'Star Gazer' profile](https://www.rhs.org.uk/plants/71190/lilium-star-gazer-viia-c/details) describes its racemes of upward-facing deep-pink flowers, paler edges, and darker central spotting.
- [Flora of China: *Lilium*](https://efloras.org/florataxon.aspx?flora_id=2&taxon_id=118558) describes the erect leafy stem, usually alternate leaves, six stamens, a three-loculed ovary, and a slender style with a usually three-lobed stigma.
