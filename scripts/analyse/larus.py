
import pandas as pd
from pathlib import Path

dossier = Path(r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc")
df = pd.read_csv(dossier / "occurrences.csv", low_memory=False)

goelands = df[
    df["scientificName"].str.contains(
        "Larus fuscus", case=False, na=False
    )
].copy()

print("Nombre d'observations :", len(goelands))

for colonne in [
    "datasetName",
    "institutionCode",
    "basisOfRecord",
    "recordedBy"
]:
    print(f"\n--- {colonne} ---")
    print(
        goelands[colonne]
        .fillna("Inconnu")
        .value_counts()
        .head(10)
        .to_string()
    )

print("\nCoordonnées distinctes :")
print("Latitudes :", goelands["decimalLatitude"].nunique())
print("Longitudes :", goelands["decimalLongitude"].nunique())

print("\nDates :")
print("Première date :", goelands["eventDate"].min())
print("Dernière date :", goelands["eventDate"].max())

print("\nAperçu des observations :")
colonnes = [
    "scientificName",
    "decimalLatitude",
    "decimalLongitude",
    "eventDate",
    "datasetName",
    "basisOfRecord",
    "recordedBy"
]
print(goelands[colonnes].head(10).to_string(index=False))
