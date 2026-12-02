from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pyproj import Transformer


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_DONNEES = RACINE_PROJET / "data_gbif_maroc"
FICHIER_ENTREE = DOSSIER_DONNEES / "occurrences.csv"
FICHIER_COMPARAISON = DOSSIER_DONNEES / "comparaison_especes_cibles.csv"
FICHIER_ANNEES = DOSSIER_DONNEES / "comparaison_especes_par_annee.csv"
FICHIER_CARTE = DOSSIER_DONNEES / "comparaison_especes_cibles.png"
FICHIER_GRAPHIQUE_ANNEES = DOSSIER_DONNEES / "comparaison_especes_annees.png"

ESPECES = {
    "7341849": "Cyanistes teneriffae",
    "2481912": "Ciconia ciconia",
    "2480773": "Plegadis falcinellus",
}
TAILLE_MAILLE_METRES = 50_000
INCERTITUDE_MAX_METRES = 10_000


def lire_occurrences():
    if not FICHIER_ENTREE.exists():
        raise FileNotFoundError(f"Fichier GBIF introuvable : {FICHIER_ENTREE}")

    colonnes_utiles = {
        "gbifID",
        "taxonKey",
        "scientificName",
        "decimalLatitude",
        "decimalLongitude",
        "eventDate",
        "year",
        "coordinateUncertaintyInMeters",
        "stateProvince",
        "country",
    }
    df = pd.read_csv(
        FICHIER_ENTREE,
        usecols=lambda colonne: colonne in colonnes_utiles,
        dtype={"taxonKey": "string", "gbifID": "string"},
        low_memory=False,
    )

    colonnes_requises = {
        "taxonKey",
        "decimalLatitude",
        "decimalLongitude",
    }
    absentes = colonnes_requises.difference(df.columns)
    if absentes:
        raise ValueError(
            "Colonnes manquantes dans occurrences.csv : "
            + ", ".join(sorted(absentes))
        )

    df["taxonKey"] = df["taxonKey"].str.strip()
    df = df.loc[df["taxonKey"].isin(ESPECES)].copy()
    if df.empty:
        raise ValueError(
            "Aucune occurrence des trois taxons n'a ete trouvee dans "
            "occurrences.csv."
        )

    if "country" in df.columns:
        pays = df["country"].fillna("").astype(str).str.strip().str.casefold()
        df = df.loc[pays.isin({"morocco", "maroc"})].copy()
        if df.empty:
            raise ValueError(
                "Les occurrences selectionnees n'ont aucune valeur de pays "
                "'Morocco' ou 'Maroc' dans le fichier."
            )

    df["decimalLatitude"] = pd.to_numeric(
        df["decimalLatitude"], errors="coerce"
    )
    df["decimalLongitude"] = pd.to_numeric(
        df["decimalLongitude"], errors="coerce"
    )
    df = df.dropna(subset=["decimalLatitude", "decimalLongitude"]).copy()
    df = df.loc[
        df["decimalLatitude"].between(-90, 90)
        & df["decimalLongitude"].between(-180, 180)
    ].copy()

    if "gbifID" in df.columns:
        avec_id = df["gbifID"].notna()
        df = pd.concat(
            [
                df.loc[avec_id].drop_duplicates(subset="gbifID", keep="first"),
                df.loc[~avec_id],
            ]
        )

    date_annee = pd.Series(np.nan, index=df.index, dtype="float64")
    if "year" in df.columns:
        date_annee = pd.to_numeric(df["year"], errors="coerce")
    if "eventDate" in df.columns:
        annee_depuis_date = pd.to_numeric(
            df["eventDate"].fillna("").astype(str).str.extract(r"^(\d{4})")[0],
            errors="coerce",
        )
        date_annee = date_annee.fillna(annee_depuis_date)
    df["annee_analyse"] = date_annee.where(date_annee.between(1900, 2100))

    uncertainty = pd.to_numeric(
        df.get(
            "coordinateUncertaintyInMeters",
            pd.Series(np.nan, index=df.index),
        ),
        errors="coerce",
    )
    df["coordonnees_precises"] = uncertainty.le(INCERTITUDE_MAX_METRES)
    df["unite_administrative"] = (
        df.get("stateProvince", pd.Series("", index=df.index))
        .fillna("")
        .astype(str)
        .str.strip()
    )

    projection = Transformer.from_crs(
        "EPSG:4326", "EPSG:6933", always_xy=True
    )
    df["x_m"], df["y_m"] = projection.transform(
        df["decimalLongitude"].to_numpy(),
        df["decimalLatitude"].to_numpy(),
    )
    df["maille_x"] = np.floor(df["x_m"] / TAILLE_MAILLE_METRES).astype(int)
    df["maille_y"] = np.floor(df["y_m"] / TAILLE_MAILLE_METRES).astype(int)
    return df


def compter_espece(observations, taxon_key, debut_commun, fin_commun):
    espece = observations.loc[observations["taxonKey"].eq(taxon_key)].copy()
    annees_valides = espece["annee_analyse"].dropna().astype(int)
    annees_actives = sorted(
        annees_valides.loc[
            annees_valides.between(debut_commun, fin_commun)
        ].unique().tolist()
    )

    unites = sorted(
        valeur
        for valeur in espece["unite_administrative"].unique()
        if valeur
    )
    cellules = espece[["maille_x", "maille_y"]].drop_duplicates()
    comptes_mailles = espece.groupby(["maille_x", "maille_y"]).size()
    plus_grande_maille_pct = (
        comptes_mailles.max() / len(espece) * 100 if len(espece) else np.nan
    )
    regularite = (
        len(annees_actives) / (fin_commun - debut_commun + 1) * 100
        if fin_commun >= debut_commun
        else np.nan
    )

    resume = {
        "taxonKey": taxon_key,
        "Espece": ESPECES[taxon_key],
        "Observations georeferencees": len(espece),
        "Occurrences avec annee": int(annees_valides.size),
        "Mailles distinctes de 50 km": len(cellules),
        "Unites administratives distinctes": len(unites),
        "Unites administratives": " | ".join(unites),
        "Observations avec incertitude <= 10 km": int(
            espece["coordonnees_precises"].sum()
        ),
        "Annees actives dans la periode commune": len(annees_actives),
        "Regularite annuelle periode commune (%)": regularite,
        "Premiere annee": (
            int(annees_valides.min()) if not annees_valides.empty else np.nan
        ),
        "Derniere annee": (
            int(annees_valides.max()) if not annees_valides.empty else np.nan
        ),
        "Part des observations dans la maille la plus frequentee (%)": (
            plus_grande_maille_pct
        ),
    }
    return resume, espece, annees_actives


def calculer_score(tableau):
    criteres = (
        "Observations georeferencees",
        "Mailles distinctes de 50 km",
        "Unites administratives distinctes",
        "Annees actives dans la periode commune",
    )
    scores = []
    for colonne in criteres:
        rangs = tableau[colonne].rank(method="average", ascending=True)
        score = (rangs - 1) / max(1, len(tableau) - 1) * 100
        scores.append(score)
    tableau["Score indicatif de comparaison (/100)"] = pd.concat(
        scores, axis=1
    ).mean(axis=1)
    tableau["Rang indicatif"] = (
        tableau["Score indicatif de comparaison (/100)"]
        .rank(method="min", ascending=False)
        .astype(int)
    )
    return tableau.sort_values(
        ["Score indicatif de comparaison (/100)", "Observations georeferencees"],
        ascending=[False, False],
    )


def creer_carte(observations):
    couleurs = {
        "7341849": "#2878B5",
        "2481912": "#E07B39",
        "2480773": "#3A9D5D",
    }
    fig, axes = plt.subplots(1, 3, figsize=(15, 6), sharex=True, sharey=True)
    for axe, (taxon_key, nom) in zip(axes, ESPECES.items()):
        espece = observations.loc[observations["taxonKey"].eq(taxon_key)]
        axe.scatter(
            espece["decimalLongitude"],
            espece["decimalLatitude"],
            s=8,
            alpha=0.35,
            color=couleurs[taxon_key],
            edgecolors="none",
        )
        axe.set_title(f"{nom}\n{len(espece):,} observations".replace(",", " "))
        axe.set_xlabel("Longitude")
        axe.grid(alpha=0.2)
    axes[0].set_ylabel("Latitude")
    fig.suptitle(
        "Repartition des occurrences GBIF — comparaison des trois especes",
        fontsize=13,
    )
    fig.text(
        0.5,
        0.02,
        "Chaque point est une occurrence georeferencee; l'emprise depend des "
        "donnees disponibles.",
        ha="center",
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.05, 1, 0.93))
    fig.savefig(FICHIER_CARTE, dpi=180)
    plt.close(fig)


def creer_graphique_annees(tableau_annees, debut, fin):
    fig, axe = plt.subplots(figsize=(12, 5))
    largeur = 0.25
    positions = np.arange(debut, fin + 1)
    for indice, (taxon_key, nom) in enumerate(ESPECES.items()):
        donnees = tableau_annees.loc[
            tableau_annees["taxonKey"].eq(taxon_key)
        ].set_index("Annee")["Observations"]
        valeurs = donnees.reindex(positions, fill_value=0)
        axe.bar(
            positions + (indice - 1) * largeur,
            valeurs,
            width=largeur,
            label=nom,
        )
    axe.set_xlabel("Annee")
    axe.set_ylabel("Occurrences GBIF")
    axe.set_title("Nombre d'observations par annee (periode commune)")
    axe.set_xticks(positions)
    axe.tick_params(axis="x", rotation=45)
    axe.grid(axis="y", alpha=0.25)
    axe.legend()
    fig.tight_layout()
    fig.savefig(FICHIER_GRAPHIQUE_ANNEES, dpi=180)
    plt.close(fig)


def main():
    observations = lire_occurrences()
    annees_disponibles = observations["annee_analyse"].dropna().astype(int)
    if annees_disponibles.empty:
        raise ValueError(
            "Aucune annee exploitable pour les trois especes dans le fichier."
        )

    debut_commun = int(annees_disponibles.min())
    fin_commun = int(annees_disponibles.max())
    resumes = []
    occurrences_par_annee = []
    for taxon_key in ESPECES:
        resume, espece, _ = compter_espece(
            observations, taxon_key, debut_commun, fin_commun
        )
        resumes.append(resume)
        par_annee = (
            espece.dropna(subset=["annee_analyse"])
            .groupby("annee_analyse")
            .size()
        )
        for annee in range(debut_commun, fin_commun + 1):
            occurrences_par_annee.append(
                {
                    "taxonKey": taxon_key,
                    "Espece": ESPECES[taxon_key],
                    "Annee": annee,
                    "Observations": int(par_annee.get(annee, 0)),
                }
            )

    tableau = calculer_score(pd.DataFrame(resumes))
    tableau_annees = pd.DataFrame(occurrences_par_annee)
    tableau.to_csv(FICHIER_COMPARAISON, index=False, sep=";", encoding="utf-8-sig")
    tableau_annees.to_csv(FICHIER_ANNEES, index=False, sep=";", encoding="utf-8-sig")
    creer_carte(observations)
    creer_graphique_annees(tableau_annees, debut_commun, fin_commun)

    print(f"Periode commune comparee : {debut_commun}-{fin_commun}")
    print(
        tableau[
            [
                "Rang indicatif",
                "Espece",
                "Observations georeferencees",
                "Mailles distinctes de 50 km",
                "Unites administratives distinctes",
                "Annees actives dans la periode commune",
                "Regularite annuelle periode commune (%)",
                "Score indicatif de comparaison (/100)",
            ]
        ].to_string(index=False)
    )
    print("\nFichiers crees :")
    print(FICHIER_COMPARAISON)
    print(FICHIER_ANNEES)
    print(FICHIER_CARTE)
    print(FICHIER_GRAPHIQUE_ANNEES)
    print(
        "\nLe score est un outil de preselection (quatre criteres de poids egal), "
        "pas une mesure de qualite ecologique. Les occurrences GBIF refletent "
        "aussi l'effort et les biais d'observation."
    )


if __name__ == "__main__":
    main()
