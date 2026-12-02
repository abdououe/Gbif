
import pandas as pd
from pathlib import Path

dossier = Path(r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc")
df = pd.read_csv(dossier / "occurrences.csv", low_memory=False)

# Étudier les observations automatiques
machine = df[df["basisOfRecord"] == "MACHINE_OBSERVATION"].copy()
humain = df[df["basisOfRecord"] == "HUMAN_OBSERVATION"].copy()

print("Observations automatiques :", len(machine))
print("Observations humaines :", len(humain))

print("\nTop espèces automatiques :")
print(machine["scientificName"].value_counts().head(15))

print("\nTop espèces humaines :")
print(humain["scientificName"].value_counts().head(15))

# Approximation : cellules géographiques d'environ 1 km
# À cette latitude, 0.01 degré représente environ 1 km.
df["cell_lat"] = (df["decimalLatitude"] / 0.01).round()
df["cell_lon"] = (df["decimalLongitude"] / 0.01).round()

print("\nCellules spatiales distinctes :")
print(df.groupby("class")[["cell_lat", "cell_lon"]].apply(
    lambda x: x.drop_duplicates().shape[0]
).sort_values(ascending=False).head(15))
