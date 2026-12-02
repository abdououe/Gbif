
import pandas as pd
from pathlib import Path

RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER = RACINE_PROJET / "data_gbif_maroc"

gbif = pd.read_csv(DOSSIER / "occurrences.csv")
descriptions = pd.read_csv(DOSSIER / "species_descriptions.csv")

# Nombre d'observations par identifiant d'espèce
comptes = (
    gbif.dropna(subset=["taxonKey"])
    .groupby("taxonKey")
    .agg(
        observations=("taxonKey", "size"),
        nom=("scientificName", "first")
    )
    .reset_index()
)

# Nombre de descriptions et longueur totale du texte par taxon
descriptions["description"] = (
    descriptions["description"].fillna("").astype(str).str.strip()
)

textes = (
    descriptions[descriptions["description"].str.len() > 50]
    .groupby("taxonKey")
    .agg(
        nb_descriptions=("description", "count"),
        longueur_totale=("description",
                         lambda s: s.str.len().sum())
    )
    .reset_index()
)

# Relier les observations et les descriptions
resultat = comptes.merge(textes, on="taxonKey", how="left")
resultat["nb_descriptions"] = (
    resultat["nb_descriptions"].fillna(0).astype(int)
)

# Repérer les candidats pour une première expérimentation
resultat["candidat"] = (
    (resultat["observations"] >= 100)
    & (resultat["nb_descriptions"] >= 1)
)

resultat = resultat.sort_values(
    ["candidat", "observations"],
    ascending=[False, False]
)

sortie = DOSSIER / "analyse_especes.csv"
resultat.to_csv(sortie, index=False, encoding="utf-8-sig")

print("Nombre de taxons :", len(resultat))
print("Taxons avec au moins 100 observations :",
      (resultat["observations"] >= 100).sum())
print("Taxons avec observations et description :",
      resultat["candidat"].sum())

print("\nPremiers candidats :")
print(resultat[resultat["candidat"]].head(20).to_string(index=False))

print("\nFichier créé :", sortie)
