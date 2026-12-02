
import pandas as pd
from pathlib import Path

fichier = Path("data_gbif_maroc/species_descriptions.csv")
df = pd.read_csv(fichier)

df["description"] = (
    df["description"].fillna("").astype(str).str.strip()
)

# Garder les descriptions suffisamment longues
df = df[df["description"].str.len() > 50].copy()

# Trier les descriptions par longueur
df = df.sort_values("description", key=lambda s: s.str.len(),
                    ascending=False)

print("Descriptions exploitables :", len(df))
print("\nExemples de descriptions :\n")

for i, (_, ligne) in enumerate(df.head(10).iterrows(), start=1):
    print("=" * 70)
    print(f"EXEMPLE {i}")
    print("taxonKey :", ligne.get("taxonKey"))
    print("Description :")
    print(ligne["description"])
    print()

# Enregistrer un extrait pour inspection
df.head(100).to_csv(
    "data_gbif_maroc/descriptions_a_verifier.csv",
    index=False,
    encoding="utf-8-sig"
)
