
import pandas as pd
from pathlib import Path

dossier = Path(r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc")
df = pd.read_csv(dossier / "occurrences.csv", low_memory=False)

# 1. Pays déclarés dans GBIF
print("Répartition par pays :")
print(df["country"].value_counts(dropna=False).head(15))

# 2. Vérifier les coordonnées approximatives du Maroc
maroc = (
    df["decimalLatitude"].between(21, 36.5)
    & df["decimalLongitude"].between(-17.5, -1)
)

print("\nObservations dans la fenêtre géographique du Maroc :")
print(f"{maroc.sum()} / {len(df)}")

# 3. Principales espèces observées
print("\nTop 20 des espèces par nombre d'observations :")
print(
    df.groupby("scientificName")
    .size()
    .sort_values(ascending=False)
    .head(20)
    .to_string()
)

# 4. Pays déclarés et fenêtre géographique
print("\nPays des observations hors de la fenêtre approximative :")
print(
    df.loc[~maroc, "country"]
    .value_counts(dropna=False)
    .head(15)
    .to_string()
)
