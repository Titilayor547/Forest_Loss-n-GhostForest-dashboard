"""
prepare_layers.py
-----------------
Turns the two classified land cover rasters (1985 and 2021) into small,
web-ready layers for the dashboard in docs/.

What it makes (in docs/data/ by default):
  lc1985.png, lc2021.png  land cover, reprojected to Web Mercator, colour-coded,
                          background transparent
  change.png              where forest in the first year became something else
  lc1985_merged.png, ...  same maps with forest + ghost forest + shrub merged into one class
  marsh_forest.png        marsh gain (forest -> marsh) and marsh loss (marsh -> forest), merged classes
  layers.json             image corners (lon/lat) for MapLibre, classes, colours
  stats.json              class areas (ha), the full transition matrix (ha),
                          and forest-loss totals, computed from these same rasters

Run (from the repo folder):
  python prepare_layers.py --y1 path/to/pred_Landcover1985.tif \
                           --y2 path/to/pred_Landcover2021.tif

Inputs: the Dryad rasters (doi:10.5061/dryad.w9ghx3g5w) or any pair of
classified rasters on the same grid with classes -1 (invalid) and 0-5.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import Resampling, calculate_default_transform, reproject, transform_bounds

# ------------------------------------------------------------------
# Classes and colours (same as the paper's figures)
# ------------------------------------------------------------------
CLASSES = {
    0: ("Marsh", "#6495ED"),
    1: ("Shrub", "#32CD32"),
    2: ("Ghost Forest", "#8B0000"),
    3: ("Forest", "#006400"),
    4: ("Cultivated", "#DAA520"),
    5: ("Water", "#00008B"),
}
INVALID = -1
FOREST = 3

# Change layer: what forest in year 1 became in year 2
CHANGE = {
    1: ("Forest → Ghost Forest", "#8B0000", 2),
    2: ("Forest → Marsh", "#6495ED", 0),
    3: ("Forest → Shrub", "#32CD32", 1),
    4: ("Forest → Water", "#00008B", 5),
    5: ("Forest → Cultivated", "#DAA520", 4),
}

# Merged view: forest, ghost forest and shrub become one "Forest" class
MERGE_TO_FOREST = (1, 2, 3)
MERGED = {
    0: ("Marsh", "#6495ED"),
    3: ("Forest (incl. ghost forest, shrub)", "#006400"),
    4: ("Cultivated", "#DAA520"),
    5: ("Water", "#00008B"),
}
# Marsh-forest change on the merged classes
MARSH_FOREST = {
    1: ("Forest–marsh loss (forest → marsh)", "#ff7f0e"),
    2: ("Marsh–forest gain (marsh → forest)", "#1f77b4"),
}

DST_CRS = "EPSG:3857"


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def read_class_raster(path):
    with rasterio.open(path) as src:
        arr = src.read(1).astype(np.int16)
        return arr, src.profile, src.transform, src.crs, src.res


def to_web_mercator(arr, src_transform, src_crs, nodata):
    """Reproject a class raster to Web Mercator with nearest neighbour (keeps classes intact)."""
    h, w = arr.shape
    left = src_transform.c
    top = src_transform.f
    right = left + w * src_transform.a
    bottom = top + h * src_transform.e
    dst_transform, dst_w, dst_h = calculate_default_transform(
        src_crs, DST_CRS, w, h, left=left, bottom=bottom, right=right, top=top
    )
    dst = np.full((dst_h, dst_w), nodata, dtype=np.int16)
    reproject(
        source=arr,
        destination=dst,
        src_transform=src_transform,
        src_crs=src_crs,
        src_nodata=nodata,
        dst_transform=dst_transform,
        dst_crs=DST_CRS,
        dst_nodata=nodata,
        resampling=Resampling.nearest,
    )
    return dst, dst_transform


def save_palette_png(arr, colours, path):
    """Save codes as an indexed PNG: code k -> colours[k]; every other value transparent."""
    max_code = max(colours)
    idx = np.full(arr.shape, 255, dtype=np.uint8)  # 255 = transparent
    for code in colours:
        idx[arr == code] = code
    palette = []
    for k in range(256):
        palette += list(hex_to_rgb(colours[k])) if k in colours else [0, 0, 0]
    img = Image.fromarray(idx, mode="P")
    img.putpalette(palette)
    alpha = bytes(255 if k in colours else 0 for k in range(max_code + 1))
    alpha += bytes(256 - len(alpha))
    img.info["transparency"] = alpha
    img.save(path, transparency=alpha)


def image_corners(dst_transform, shape):
    """Lon/lat corners in the order MapLibre wants: TL, TR, BR, BL."""
    h, w = shape
    left, top = dst_transform.c, dst_transform.f
    right = left + w * dst_transform.a
    bottom = top + h * dst_transform.e
    w_, s_, e_, n_ = transform_bounds(DST_CRS, "EPSG:4326", left, bottom, right, top)
    return [[w_, n_], [e_, n_], [e_, s_], [w_, s_]], [w_, s_, e_, n_]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--y1", required=True, help="classified raster, first year")
    ap.add_argument("--y2", required=True, help="classified raster, second year")
    ap.add_argument("--year1", default="1985")
    ap.add_argument("--year2", default="2021")
    ap.add_argument("--out", default="docs/data")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    a, prof_a, tr_a, crs_a, res = read_class_raster(args.y1)
    b, prof_b, tr_b, crs_b, _ = read_class_raster(args.y2)
    if a.shape != b.shape or tr_a != tr_b or crs_a != crs_b:
        raise SystemExit("The two rasters are not on the same grid; align them first.")

    # A pixel counts only where both years are valid
    valid = (a != INVALID) & (b != INVALID)
    px_ha = abs(res[0] * res[1]) / 10_000  # 30 m pixel = 0.09 ha

    # ---------------- statistics ----------------
    names = [CLASSES[k][0] for k in sorted(CLASSES)]
    area_y1 = {CLASSES[k][0]: round(float(((a == k) & valid).sum() * px_ha), 1) for k in CLASSES}
    area_y2 = {CLASSES[k][0]: round(float(((b == k) & valid).sum() * px_ha), 1) for k in CLASSES}
    matrix = []
    for i in sorted(CLASSES):
        row = []
        for j in sorted(CLASSES):
            row.append(round(float(((a == i) & (b == j) & valid).sum() * px_ha), 1))
        matrix.append(row)

    forest_y1 = area_y1["Forest"]
    forest_lost = round(sum(matrix[FOREST][j] for j in sorted(CLASSES) if j != FOREST), 1)
    to_wetland = round(matrix[FOREST][0] + matrix[FOREST][1] + matrix[FOREST][2], 1)

    stats = {
        "years": [args.year1, args.year2],
        "pixel_area_ha": px_ha,
        "classes": names,
        "area_ha": {args.year1: area_y1, args.year2: area_y2},
        "transition_ha": {"from_rows_to_cols": names, "matrix": matrix},
        "forest": {
            "area_y1_ha": forest_y1,
            "area_y2_ha": area_y2["Forest"],
            "lost_ha": forest_lost,
            "lost_pct_of_y1": round(100 * forest_lost / forest_y1, 1) if forest_y1 else None,
            "to_marsh_shrub_ghost_ha": to_wetland,
        },
        "note": "Areas count only pixels valid in both years. Computed by prepare_layers.py.",
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2))

    # ---------------- change raster ----------------
    change = np.zeros(a.shape, dtype=np.int16)  # 0 = no forest loss (transparent)
    for code, (_, _, to_cls) in CHANGE.items():
        change[(a == FOREST) & (b == to_cls) & valid] = code
    change[~valid] = INVALID

    # ---------------- merged classes ----------------
    a_m = np.where(np.isin(a, MERGE_TO_FOREST), FOREST, a)
    b_m = np.where(np.isin(b, MERGE_TO_FOREST), FOREST, b)
    mf = np.zeros(a.shape, dtype=np.int16)
    mf[(a_m == FOREST) & (b_m == 0) & valid] = 1
    mf[(a_m == 0) & (b_m == FOREST) & valid] = 2
    mf[~valid] = INVALID
    f2m = round(float((mf == 1).sum() * px_ha), 1)
    m2f = round(float((mf == 2).sum() * px_ha), 1)
    stats["marsh_forest"] = {
        "forest_to_marsh_ha": f2m,
        "marsh_to_forest_ha": m2f,
        "net_marsh_gain_ha": round(f2m - m2f, 1),
        "note": "Forest here = forest + ghost forest + shrub.",
    }
    (out / "stats.json").write_text(json.dumps(stats, indent=2))

    # ---------------- web layers ----------------
    class_colours = {k: v[1] for k, v in CLASSES.items()}
    change_colours = {k: v[1] for k, v in CHANGE.items()}

    corners = bbox = None
    for arr, name, colours in [
        (np.where(valid, a, INVALID), f"lc{args.year1}.png", class_colours),
        (np.where(valid, b, INVALID), f"lc{args.year2}.png", class_colours),
        (change, "change.png", change_colours),
        (np.where(valid, a_m, INVALID), f"lc{args.year1}_merged.png", {k: v[1] for k, v in MERGED.items()}),
        (np.where(valid, b_m, INVALID), f"lc{args.year2}_merged.png", {k: v[1] for k, v in MERGED.items()}),
        (mf, "marsh_forest.png", {k: v[1] for k, v in MARSH_FOREST.items()}),
    ]:
        merc, merc_tr = to_web_mercator(arr, tr_a, crs_a, INVALID)
        save_palette_png(merc, colours, out / name)
        corners, bbox = image_corners(merc_tr, merc.shape)
        print(f"wrote {out / name}  ({merc.shape[1]} x {merc.shape[0]} px)")

    layers = {
        "years": [args.year1, args.year2],
        "corners": corners,
        "bbox": bbox,
        "images": {
            args.year1: f"data/lc{args.year1}.png",
            args.year2: f"data/lc{args.year2}.png",
            "change": "data/change.png",
            f"{args.year1}_merged": f"data/lc{args.year1}_merged.png",
            f"{args.year2}_merged": f"data/lc{args.year2}_merged.png",
            "marsh_forest": "data/marsh_forest.png",
        },
        "classes": [{"code": k, "name": v[0], "color": v[1]} for k, v in CLASSES.items()],
        "change_classes": [{"code": k, "name": v[0], "color": v[1]} for k, v in CHANGE.items()],
        "merged_classes": [{"code": k, "name": v[0], "color": v[1]} for k, v in MERGED.items()],
        "marsh_forest_classes": [{"code": k, "name": v[0], "color": v[1]} for k, v in MARSH_FOREST.items()],
    }
    (out / "layers.json").write_text(json.dumps(layers, indent=2))
    print(f"wrote {out / 'layers.json'} and {out / 'stats.json'}")
    print(f"forest lost {forest_lost:,.0f} ha ({stats['forest']['lost_pct_of_y1']}% of {args.year1} forest)")


if __name__ == "__main__":
    main()
