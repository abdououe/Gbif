
import pandas as pd
import re
from pathlib import Path
from bs4 import BeautifulSoup

dossier = Path("data_gbif_maroc")
df = pd.read_csv(dossier / "species_descriptions.csv")

# Nettoyer le HTML
def nettoyer_html(texte):
    if pd.isna(texte):
        return ""

    texte = BeautifulSoup(str(texte), "html.parser").get_text(" ")
    texte = re.sub(r"\s+", " ", texte)
    return texte.strip()

df["texte_propre"] = df["description"].apply(nettoyer_html)

# Mots indicateurs d'informations écologiques
motifs = {
    "habitat": r"\b(habitat|forest|woodland|wetland|grassland|desert|coastal|marsh|river|forêt|désert)\b",
    "climat": r"\b(climate|temperature|rainfall|humid|arid|dry|hotter|colder|climat|humide|sec|chaud)\b",
    "altitude": r"\b(altitude|elevation|elevational|meters above sea level|metres above sea level)\b",
    "alimentation": r"\b(feeds on|feeding|diet|prey|insectivorous|herbivorous|carnivorous|se nourrit|alimentation)\b",
    "repartition": r"\b(distribution|distributed|occurs in|native to|range|found in|répartition)\b"
}

for categorie, motif in motifs.items():
    df[categorie] = df["texte_propre"].str.contains(
        motif, case=False, regex=True, na=False
    )

categories = list(motifs)
df["nb_categories"] = df[categories].sum(axis=1)

# Conserver les textes ayant au moins un indicateur écologique
ecologiques = df[
    (df["texte_propre"].str.len() > 50)
    & (df["nb_categories"] > 0)
].copy()

ecologiques.to_csv(
    dossier / "descriptions_ecologiques_candidates.csv",
    index=False,
    encoding="utf-8-sig"
)

print("Descriptions initiales :", len(df))
print("Descriptions candidates :", len(ecologiques))
print("\nRépartition par catégorie :")

for categorie in categories:
    print(categorie, ":", int(df[categorie].sum()))

print("\nExemples à vérifier :")
for _, ligne in ecologiques.head(5).iterrows():
    print("\nTaxon :", ligne.get("taxonKey"))
    print("Catégories :", [
        c for c in categories if ligne[c]
    ])
    print(ligne["texte_propre"][:700])

print("\nFichier créé : descriptions_ecologiques_candidates.csv")
