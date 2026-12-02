
import pandas as pd
from pathlib import Path

dossier = Path(r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc")

# Charger les données
occurrences = pd.read_csv(
    dossier / "occurrences.csv",
    low_memory=False
)

taxonomie = pd.read_csv(
    dossier / "species_taxonomy.csv",
    low_memory=False
)

print("Nombre d'observations :", len(occurrences))
print("Colonnes des occurrences :")
print(occurrences.columns.tolist())

# Vérifier les colonnes nécessaires
if "taxonKey" not in occurrences.columns:
    raise ValueError("La colonne taxonKey est absente des occurrences.")

# Une ligne de taxonomie par taxonKey
taxonomie = taxonomie.drop_duplicates(subset=["taxonKey"])


# Les occurrences contiennent déjà la classe taxonomique.
# On utilise directement cette colonne pour compter les observations.

print("\nObservations par classe :")
print(
    occurrences["class"]
    .fillna("Classe inconnue")
    .value_counts()
    .to_string()
)

print("\nNombre de taxons distincts par classe :")
print(
    occurrences.groupby("class", dropna=False)["taxonKey"]
    .nunique()
    .sort_values(ascending=False)
    .to_string()
)

# Enregistrer les résultats
resultat = (
    occurrences.groupby("class", dropna=False)
    .agg(
        nombre_observations=("gbifID", "count"),
        nombre_taxons=("taxonKey", "nunique")
    )
    .sort_values("nombre_observations", ascending=False)
)

resultat.to_csv(
    dossier / "observations_par_classe.csv",
    encoding="utf-8-sig"
)

print("\nRésultat enregistré dans observations_par_classe.csv")
