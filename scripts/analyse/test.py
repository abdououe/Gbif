
import pandas as pd
from pathlib import Path

fichier = Path(
    r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc\occurrences.csv"
)

df = pd.read_csv(fichier, low_memory=False)

# Identifier les principales sources des observations
for colonne in ["datasetName", "institutionCode", "basisOfRecord"]:
    print(f"\n{'=' * 60}")
    print(f"Répartition par {colonne}")
    print("=" * 60)

    print(
        df[colonne]
        .fillna("Inconnu")
        .value_counts()
        .head(15)
        .to_string()
    )

# Vérifier les coordonnées et les dates
print("\nCoordonnées manquantes :")
print(df[["decimalLatitude", "decimalLongitude"]].isna().sum())

print("\nDates manquantes :", df["eventDate"].isna().sum())
