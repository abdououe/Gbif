
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio


# ============================================================
# 1. CONFIGURATION
# ============================================================

input_file = Path(
    "data/rabat_sale/images/2025-01-10/"
    "sentinel2_14bands.tiff"
)

output_file = Path(
    "data/rabat_sale/csv/2025-01-10.csv"
)


# ============================================================
# 2. OUVERTURE DU TIFF
# ============================================================

print("=" * 60)
print("LECTURE DU GEOTIFF")
print("=" * 60)

with rasterio.open(input_file) as src:

    print("Nombre de bandes :", src.count)
    print("Largeur :", src.width)
    print("Hauteur :", src.height)
    print("CRS :", src.crs)
    print("Résolution :", src.res)

    # --------------------------------------------------------
    # Lire les 12 bandes
    # --------------------------------------------------------

    B01 = src.read(1).astype(np.float32)
    B02 = src.read(2).astype(np.float32)
    B03 = src.read(3).astype(np.float32)
    B04 = src.read(4).astype(np.float32)
    B05 = src.read(5).astype(np.float32)
    B06 = src.read(6).astype(np.float32)
    B07 = src.read(7).astype(np.float32)
    B08 = src.read(8).astype(np.float32)
    B8A = src.read(9).astype(np.float32)
    B09 = src.read(10).astype(np.float32)
    B11 = src.read(11).astype(np.float32)
    B12 = src.read(12).astype(np.float32)

    # --------------------------------------------------------
    # Coordonnées des pixels
    # --------------------------------------------------------

    rows, cols = np.indices(
        B01.shape
    )

    xs, ys = rasterio.transform.xy(
        src.transform,
        rows,
        cols
    )

    longitude = np.array(xs).flatten()
    latitude = np.array(ys).flatten()


# ============================================================
# 3. TRANSFORMATION DES BANDES
# ============================================================

B01 = B01.flatten()
B02 = B02.flatten()
B03 = B03.flatten()
B04 = B04.flatten()
B05 = B05.flatten()
B06 = B06.flatten()
B07 = B07.flatten()
B08 = B08.flatten()
B8A = B8A.flatten()
B09 = B09.flatten()
B11 = B11.flatten()
B12 = B12.flatten()


# ============================================================
# 4. CALCUL NDVI
# ============================================================

print()
print("Calcul du NDVI...")

denominator_ndvi = B08 + B04

NDVI = np.where(
    denominator_ndvi != 0,
    (B08 - B04) / denominator_ndvi,
    np.nan
)


# ============================================================
# 5. CALCUL NDWI
# ============================================================

print("Calcul du NDWI...")

denominator_ndwi = B03 + B08

NDWI = np.where(
    denominator_ndwi != 0,
    (B03 - B08) / denominator_ndwi,
    np.nan
)


# ============================================================
# 6. CREATION DU DATAFRAME
# ============================================================

print()
print("Création du DataFrame...")

df = pd.DataFrame({

    "latitude": latitude,
    "longitude": longitude,

    "B01": B01,
    "B02": B02,
    "B03": B03,
    "B04": B04,
    "B05": B05,
    "B06": B06,
    "B07": B07,
    "B08": B08,
    "B8A": B8A,
    "B09": B09,
    "B11": B11,
    "B12": B12,

    "NDVI": NDVI,
    "NDWI": NDWI

})


# ============================================================
# 7. SUPPRIMER LES VALEURS INVALIDES
# ============================================================

print("Nombre de pixels avant nettoyage :", len(df))

df = df.replace(
    [np.inf, -np.inf],
    np.nan
)

df = df.dropna()

print(
    "Nombre de pixels après nettoyage :",
    len(df)
)


# ============================================================
# 8. CREATION DU DOSSIER CSV
# ============================================================

output_file.parent.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# 9. SAUVEGARDE
# ============================================================

print()
print("Sauvegarde du CSV...")

df.to_csv(
    output_file,
    index=False
)


# ============================================================
# 10. RESULTATS
# ============================================================

print()
print("=" * 60)
print("CONVERSION TERMINEE")
print("=" * 60)

print()

print("Fichier :", output_file)

print(
    "Taille :",
    round(
        output_file.stat().st_size / 1024 / 1024,
        2
    ),
    "MB"
)

print()

print("Nombre de lignes :", len(df))

print()

print("Colonnes :")

print(
    list(df.columns)
)

print()

print("Premières lignes :")

print(
    df.head()
)

print()

print("Statistiques NDVI :")

print(
    df["NDVI"].describe()
)

print()

print("Statistiques NDWI :")

print(
    df["NDWI"].describe()
)