from pathlib import Path
import re
import html
import pandas as pd
from bs4 import BeautifulSoup

# Dossier du projet
DOSSIER = Path(r"C:\Users\abdou\Desktop\Animal\data_gbif_maroc")
FICHIER = DOSSIER / "species_descriptions.csv"

# Lire le fichier original
df = pd.read_csv(
    FICHIER,
    sep=None,
    engine="python",
    encoding="utf-8-sig",
    on_bad_lines="warn"
)

print("Dimensions initiales :", df.shape)
print("Colonnes :", df.columns.tolist())

# Repérer la colonne du texte
noms_texte = {
    "description", "descriptiontext", "text", "content",
    "abstract", "summary", "descriptions"
}

col_texte = next(
    (c for c in df.columns
     if re.sub(r"[^a-z]", "", c.lower()) in noms_texte),
    None
)

# Si le nom est inconnu, choisir la colonne textuelle la plus riche
if col_texte is None:
    candidats = [
        c for c in df.columns
        if df[c].dtype == "object"
    ]

    if not candidats:
        raise ValueError("Aucune colonne textuelle détectée.")

    col_texte = max(
        candidats,
        key=lambda c: df[c].fillna("").astype(str).str.len().mean()
    )

print("Colonne de description :", col_texte)

# Repérer l'identifiant du taxon, si disponible
col_taxon = next(
    (
        c for c in df.columns
        if re.sub(r"[^a-z]", "", c.lower())
        in {"taxonkey", "specieskey", "taxonid"}
    ),
    None
)

print("Colonne taxonomique :", col_taxon)

# Nettoyer le HTML et les espaces
def nettoyer_texte(valeur):
    if pd.isna(valeur):
        return ""

    texte = html.unescape(str(valeur))
    texte = BeautifulSoup(texte, "lxml").get_text(" ", strip=True)
    texte = re.sub(r"\s+", " ", texte)
    return texte.strip()


df["description_clean"] = df[col_texte].apply(nettoyer_texte)

# Supprimer les textes vides
df = df[df["description_clean"].str.len() > 0].copy()

# Clé de comparaison sans tenir compte de la casse et des espaces
df["texte_normalise"] = (
    df["description_clean"]
    .str.casefold()
    .str.replace(r"\s+", " ", regex=True)
)

# Éviter de supprimer le même texte appartenant à deux taxons différents
cles_doublons = (
    [col_taxon, "texte_normalise"]
    if col_taxon
    else ["texte_normalise"]
)

df = df.drop_duplicates(subset=cles_doublons).copy()

# Règles exploratoires : elles repèrent des phrases à vérifier
regles = {
    "habitat": re.compile(
        r"\b(habitat|habitats|inhabits|inhabited|"
        r"lives in|found in|forests?|woodlands?|"
        r"wetlands?|grasslands?|marshes|deserts?|"
        r"coastal areas?|estuaries|lakes|rivers)\b",
        re.I
    ),
    "climat": re.compile(
        r"\b(climate|climatic|arid|semi[- ]arid|"
        r"humid|temperate|tropical|mediterranean|"
        r"rainfall|precipitation|drought)\b",
        re.I
    ),
    "altitude": re.compile(
        r"\b(altitude|elevation|above sea level|"
        r"metres? above sea level|meters? above sea level)\b",
        re.I
    ),
    "alimentation": re.compile(
        r"\b(feeds on|feeding on|diet|preys on|"
        r"prey on|insectivorous|herbivorous|"
        r"carnivorous|omnivorous|frugivorous)\b",
        re.I
    ),
    "repartition": re.compile(
        r"\b(distributed|distribution|occurs in|"
        r"native to|endemic to|range extends|"
        r"geographic range|geographical range)\b",
        re.I
    )
}

def decouper_phrases(texte):
    # Découpage simple ; les abréviations peuvent nécessiter
    # un outil de segmentation plus avancé.
    return re.split(r"(?<=[.!?])\s+", texte)


def extraire_indices(texte):
    phrases = decouper_phrases(texte)
    resultats = {}

    for categorie, motif in regles.items():
        preuves = [
            phrase.strip()
            for phrase in phrases
            if motif.search(phrase)
        ]

        resultats[categorie] = bool(preuves)
        resultats[f"preuve_{categorie}"] = " || ".join(
            preuves[:5]
        )

    return pd.Series(resultats)


traits = df["description_clean"].apply(extraire_indices)
df = pd.concat([df, traits], axis=1)

# Conserver les descriptions nettoyées
fichier_nettoye = DOSSIER / "descriptions_nettoyees.csv"
df.to_csv(fichier_nettoye, index=False, encoding="utf-8-sig")

# Conserver les descriptions ayant au moins un indice écologique
categories = list(regles.keys())
masque = df[categories].any(axis=1)

candidats = df.loc[masque].copy()
fichier_candidats = DOSSIER / "descriptions_ecologiques_a_verifier.csv"
candidats.to_csv(fichier_candidats, index=False, encoding="utf-8-sig")

# Résumé
print("\n--- BILAN ---")
print("Descriptions après nettoyage :", len(df))
print("Descriptions avec au moins un indice :", len(candidats))

for categorie in categories:
    print(
        f"{categorie} :",
        int(df[categorie].sum())
    )

print("\nFichiers créés :")
print(fichier_nettoye)
print(fichier_candidats)