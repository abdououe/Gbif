
from pathlib import Path
import pandas as pd

DOSSIER = Path(
    r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc"
)

fichier = DOSSIER / "descriptions_ecologiques_a_verifier.csv"
df = pd.read_csv(fichier, encoding="utf-8-sig")

# Normaliser les types pour éviter les différences de casse
df["type_normalise"] = (
    df["type"]
    .fillna("")
    .str.strip()
    .str.lower()
)

# Types à examiner en priorité
types_prioritaires = [
    "eunis habitat",
    "biotope",
    "biology_ecology",
    "ecofunctional group",
    "distribution",
    "native range",
]

prioritaires = df[
    df["type_normalise"].isin(types_prioritaires)
].copy()

# Sauvegarder les descriptions sélectionnées
sortie = DOSSIER / "descriptions_prioritaires.csv"
prioritaires.to_csv(
    sortie,
    index=False,
    encoding="utf-8-sig"
)

print("Descriptions candidates :", len(df))
print("Descriptions prioritaires :", len(prioritaires))

print("\nRépartition par type :")
print(prioritaires["type_normalise"].value_counts())

print("\nFichier créé :", sortie)
