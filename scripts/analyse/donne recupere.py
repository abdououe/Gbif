
import pandas as pd
from pathlib import Path

RACINE_PROJET = Path(__file__).resolve().parents[2]
DATA_DIR = RACINE_PROJET / "data_gbif_maroc"

# Charger les observations
observations = pd.read_csv(
    DATA_DIR / "occurrences.csv"
)

# Charger les informations taxonomiques
taxonomy = pd.read_csv(
    DATA_DIR / "species_taxonomy.csv"
)

# Charger les descriptions
descriptions = pd.read_csv(
    DATA_DIR / "species_descriptions.csv"
)

print("=" * 55)
print("1. VUE GENERALE")
print("=" * 55)

print("Observations :", len(observations))
print("Taxons :", observations["taxonKey"].nunique())
print("Coordonnees manquantes :")
print(
    observations[
        ["decimalLatitude", "decimalLongitude"]
    ].isna().sum()
)

print("\n" + "=" * 55)
print("2. TOP 20 DES TAXONS OBSERVES")
print("=" * 55)

counts = (
    observations.groupby("scientificName")
    .size()
    .sort_values(ascending=False)
)

print(counts.head(20).to_string())

print("\n" + "=" * 55)
print("3. REPARTITION DES OBSERVATIONS")
print("=" * 55)

print("Taxons avec au moins 10 observations :",
      (counts >= 10).sum())

print("Taxons avec au moins 50 observations :",
      (counts >= 50).sum())

print("Taxons avec au moins 100 observations :",
      (counts >= 100).sum())

print("\n" + "=" * 55)
print("4. QUALITE DES DESCRIPTIONS")
print("=" * 55)

descriptions["description"] = (
    descriptions["description"]
    .fillna("")
    .astype(str)
    .str.strip()
)

valid_descriptions = descriptions[
    descriptions["description"].str.len() > 50
]

print("Descriptions totales :", len(descriptions))
print("Descriptions de plus de 50 caracteres :",
      len(valid_descriptions))

print("Taxons avec une description exploitable :",
      valid_descriptions["taxonKey"].nunique())

print("\n" + "=" * 55)
print("5. COUVERTURE TEMPORELLE")
print("=" * 55)

if "year" in observations.columns:
    print(
        observations["year"]
        .value_counts()
        .sort_index()
        .to_string()
    )

print("\nAnalyse terminee.")
