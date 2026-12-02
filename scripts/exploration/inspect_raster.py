import rasterio
import numpy as np
import matplotlib.pyplot as plt


file = "data/rabat_sale/images/2025-01-05/sentinel2_test.tiff"


with rasterio.open(file) as src:

    print("=" * 60)
    print("INFORMATIONS RASTER")
    print("=" * 60)

    print("Nombre de bandes :", src.count)

    print(
        "Dimensions :",
        src.width,
        "x",
        src.height
    )

    print(
        "CRS :",
        src.crs
    )

    print(
        "Résolution :",
        src.res
    )

    print(
        "Type :",
        src.dtypes
    )

    print(
        "Bounds :",
        src.bounds
    )

    print()


    # Lire les 3 bandes
    blue = src.read(1)
    green = src.read(2)
    red = src.read(3)


    print("=" * 60)
    print("STATISTIQUES")
    print("=" * 60)

    print(
        "B02 - Bleu"
    )

    print(
        "Min :",
        np.nanmin(blue)
    )

    print(
        "Max :",
        np.nanmax(blue)
    )

    print(
        "Moyenne :",
        np.nanmean(blue)
    )

    print()

    print(
        "B03 - Vert"
    )

    print(
        "Min :",
        np.nanmin(green)
    )

    print(
        "Max :",
        np.nanmax(green)
    )

    print(
        "Moyenne :",
        np.nanmean(green)
    )

    print()

    print(
        "B04 - Rouge"
    )

    print(
        "Min :",
        np.nanmin(red)
    )

    print(
        "Max :",
        np.nanmax(red)
    )

    print(
        "Moyenne :",
        np.nanmean(red)
    )


# ============================================================
# AFFICHAGE RGB
# ============================================================

rgb = np.stack(
    [
        red,
        green,
        blue
    ],
    axis=2
)


# Normalisation pour affichage
rgb_min = np.percentile(rgb, 2)
rgb_max = np.percentile(rgb, 98)

rgb = (
    rgb - rgb_min
) / (
    rgb_max - rgb_min
)

rgb = np.clip(
    rgb,
    0,
    1
)


plt.figure(
    figsize=(10, 8)
)

plt.imshow(rgb)

plt.title(
    "Rabat-Salé - Sentinel-2 - 2025-01-05"
)

plt.axis("off")

plt.show()