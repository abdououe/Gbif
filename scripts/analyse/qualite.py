
from pathlib import Path
import pandas as pd

RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER = RACINE_PROJET / "data_gbif_maroc"

fichier = DOSSIER / "descriptions_ecologiques_a_verifier.csv"
df = pd.read_csv(fichier, encoding="utf-8-sig")

print("Dimensions :", df.shape)

print("\n--- TYPES DE DESCRIPTIONS ---")
print(df["type"].fillna("Inconnu").value_counts().head(20))

print("\n--- LANGUES ---")
print(df["language"].fillna("Inconnue").value_counts().head(20))

print("\n--- SOURCES ---")
print(df["source"].fillna("Inconnue").value_counts().head(20))

print("\n--- EXEMPLES À CONTRÔLER ---")
colonnes = [
    "taxonKey",
    "type",
    "language",
    "source",
    "description_clean",
    "preuve_habitat",
    "preuve_climat",
    "preuve_alimentation",
    "preuve_repartition"
]

colonnes = [c for c in colonnes if c in df.columns]

for _, ligne in df.head(20).iterrows():
    print("\n" + "=" * 80)
    for col in colonnes:
        valeur = str(ligne[col])
        print(f"{col}: {valeur[:1000]}")
