# Coastal Forest Retreat Dashboard — North Carolina, 1985–2021

An interactive web map of coastal land cover change on the Albemarle–Pamlico Peninsula, built on:

> Tajudeen, T., Martin, K., Ardón, M., & Tulbure, M. (2026). *Mapping coastal forest retreat using convolutional
> neural networks and different satellite imagery.* PLOS ONE. https://doi.org/10.1371/journal.pone.0357346

Data: [Dryad, doi:10.5061/dryad.w9ghx3g5w](https://doi.org/10.5061/dryad.w9ghx3g5w) — land cover for 1985 and 2021,
classes −1 (invalid), 0 Marsh, 1 Shrub, 2 Ghost Forest, 3 Forest, 4 Cultivated, 5 Water.

## What's on the page

- **Swipe map**: drag the slider to compare 1985 and 2021 over satellite imagery.
- **Where forest was lost**: shows only the 1985 forest that became ghost forest, marsh, shrub, water or cultivated land.
- **Click any spot** to see its class in both years.
- Headline numbers, class areas, where the 1985 forest went, and a full transition (Sankey) diagram.

No server is needed. The page is plain static files, so it runs on GitHub Pages for free.

## Repo layout

```
prepare_layers.py   turns the two GeoTIFFs into web layers + stats (run once)
requirements.txt    Python packages for prepare_layers.py
docs/               the website (GitHub Pages serves this folder)
  index.html
  lib/              MapLibre GL JS 5.24 and Plotly 3.7 (bundled, no CDN needed)
  data/             made by prepare_layers.py: lc1985.png, lc2021.png, change.png, layers.json, stats.json
```

## Rebuild the layers

```bash
conda create -n gfdash python=3.11 -y
conda activate gfdash
pip install -r requirements.txt
python prepare_layers.py --y1 path/to/pred_Landcover1985.tif --y2 path/to/pred_Landcover2021.tif
```

The script reprojects to Web Mercator with nearest-neighbour resampling (so classes are never blended),
makes the background transparent and computes every number shown on the page from the same rasters.

## Preview locally

The page loads its data with `fetch`, so open it through a small local server rather than double-clicking:

```bash
cd docs
python -m http.server 8000
# then open http://localhost:8000
```

## Publish on GitHub Pages

1. Push this repo to GitHub.
2. Go to **Settings → Pages**. Under **Build and deployment**, choose **Deploy from a branch**, branch `main`, folder `/docs`.
3. After a minute the site is live at `https://<username>.github.io/<repo-name>/`.

## Roadmap

- [x] Dashboard: swipe map, forest-loss layer, click query, charts
- [ ] Add the 2010 map to show the post-2010 acceleration
- [ ] Tool: package `prepare_layers.py` so it works for any pair of classified rasters
- [ ] Agent: a chat panel that answers questions about the change data

## License

Code: MIT. Data: see the Dryad record.
