from collections import defaultdict
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from pyproj import Transformer


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_DONNEES = RACINE_PROJET / "data_gbif_maroc"
FICHIER_ENTREE = DOSSIER_DONNEES / "occurrences.csv"
FICHIER_SORTIE = DOSSIER_DONNEES / "top20_occurrences_1km.csv"
FICHIER_EXCEL_SORTIE = DOSSIER_DONNEES / "top20_occurrences_1km.xlsx"
RAYON_METRES = 1000

MOIS_FR = {
    1: "Janvier",
    2: "Fevrier",
    3: "Mars",
    4: "Avril",
    5: "Mai",
    6: "Juin",
    7: "Juillet",
    8: "Aout",
    9: "Septembre",
    10: "Octobre",
    11: "Novembre",
    12: "Decembre",
}

SAISONS_FR = {
    "hiver": "Hiver",
    "printemps": "Printemps",
    "ete": "Ete",
    "automne": "Automne",
}


def preparer_dates(df):
    texte_dates = df["eventDate"].fillna("").astype(str).str.strip()
    dates = pd.to_datetime(
        texte_dates,
        format="mixed",
        errors="coerce",
        utc=True,
    )

    intervalles = texte_dates.str.extract(
        r"^(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})$"
    )
    debut = pd.to_datetime(intervalles[0], errors="coerce", utc=True)
    fin = pd.to_datetime(intervalles[1], errors="coerce", utc=True)
    duree_jours = (fin - debut).dt.total_seconds() / 86400
    intervalles_courts = duree_jours.le(31)
    dates_intervalles = debut + (fin - debut) / 2
    dates = dates.fillna(dates_intervalles.where(intervalles_courts))

    dates_uniquement_annee = texte_dates.str.fullmatch(r"\d{4}", na=False)
    dates.loc[dates_uniquement_annee] = pd.NaT

    annees = pd.to_numeric(df["year"], errors="coerce")
    annees_texte = pd.to_numeric(
        texte_dates.str.extract(r"^(\d{4})")[0],
        errors="coerce",
    )
    annees = annees.fillna(dates.dt.year).fillna(annees_texte)

    mois = pd.to_numeric(df["month"], errors="coerce")
    mois = mois.fillna(dates.dt.month)
    mois = mois.where(mois.between(1, 12))

    return dates, annees, mois


def intervalle_en_texte(jours):
    if pd.isna(jours):
        return "Donnees datees insuffisantes"
    if jours < 7:
        valeur = max(1, round(jours))
        unite = "jour" if valeur == 1 else "jours"
        return f"Environ {valeur} {unite}"
    if jours < 30:
        valeur = max(1, round(jours / 7))
        unite = "semaine" if valeur == 1 else "semaines"
        return f"Environ {valeur} {unite}"
    if jours < 365:
        return f"Environ {max(1, round(jours / 30.44))} mois"
    valeur = max(1, round(jours / 365.25))
    unite = "an" if valeur == 1 else "ans"
    return f"Environ {valeur} {unite}"


def trouver_meilleur_rayon(observations):
    coordonnees = (
        observations.groupby(["x_m", "y_m"], as_index=False, sort=True)
        .size()
        .rename(columns={"size": "nombre"})
    )
    x = coordonnees["x_m"].to_numpy()
    y = coordonnees["y_m"].to_numpy()
    poids = coordonnees["nombre"].to_numpy()

    cellules = defaultdict(list)
    for index, (x_coord, y_coord) in enumerate(zip(x, y)):
        cellule = (
            int(np.floor(x_coord / RAYON_METRES)),
            int(np.floor(y_coord / RAYON_METRES)),
        )
        cellules[cellule].append(index)

    meilleur_nombre = 0
    meilleur_centre = (x[0], y[0])
    for centre_index, (x_centre, y_centre) in enumerate(zip(x, y)):
        cellule_x = int(np.floor(x_centre / RAYON_METRES))
        cellule_y = int(np.floor(y_centre / RAYON_METRES))
        candidats = [
            index
            for decalage_x in (-1, 0, 1)
            for decalage_y in (-1, 0, 1)
            for index in cellules.get(
                (cellule_x + decalage_x, cellule_y + decalage_y),
                (),
            )
        ]
        candidats = np.asarray(candidats, dtype=int)
        distances_carrees = (
            (x[candidats] - x_centre) ** 2
            + (y[candidats] - y_centre) ** 2
        )
        dans_rayon = candidats[distances_carrees <= RAYON_METRES**2]
        nombre = int(poids[dans_rayon].sum())

        if nombre > meilleur_nombre:
            meilleur_nombre = nombre
            meilleur_centre = (x_centre, y_centre)

    return meilleur_centre, meilleur_nombre


def analyser_espece(observations, annees_etude):
    nom = observations["scientificName"].dropna().iloc[0]
    taxon_key = observations["taxonKey"].dropna()
    taxon_key = taxon_key.iloc[0] if not taxon_key.empty else ""

    (centre_x, centre_y), nombre_rayon = trouver_meilleur_rayon(observations)
    distances_carrees = (
        (observations["x_m"] - centre_x) ** 2
        + (observations["y_m"] - centre_y) ** 2
    )
    dans_rayon = observations.loc[
        distances_carrees <= RAYON_METRES**2
    ].copy()

    centre_longitude, centre_latitude = Transformer.from_crs(
        "EPSG:32629",
        "EPSG:4326",
        always_xy=True,
    ).transform(centre_x, centre_y)

    mois_valides = dans_rayon["mois_analyse"].dropna().astype(int)
    compte_mois = mois_valides.value_counts().sort_index()
    mois_pic = int(compte_mois.idxmax()) if not compte_mois.empty else None

    saison_par_mois = {
        12: "hiver", 1: "hiver", 2: "hiver",
        3: "printemps", 4: "printemps", 5: "printemps",
        6: "ete", 7: "ete", 8: "ete",
        9: "automne", 10: "automne", 11: "automne",
    }
    saisons = mois_valides.map(saison_par_mois)
    compte_saisons = saisons.value_counts()
    saison_pic = (
        SAISONS_FR[compte_saisons.idxmax()]
        if not compte_saisons.empty
        else "Donnees insuffisantes"
    )

    annees_valides = dans_rayon["annee_analyse"].dropna().astype(int)
    annees_observees = sorted(annees_valides.unique().tolist())
    if mois_pic is not None:
        mois_fenetre = {
            ((mois_pic - 2) % 12) + 1,
            mois_pic,
            (mois_pic % 12) + 1,
        }
        annees_meme_periode = sorted(
            dans_rayon.loc[
                dans_rayon["mois_analyse"].isin(mois_fenetre),
                "annee_analyse",
            ]
            .dropna()
            .astype(int)
            .unique()
            .tolist()
        )
        regularite = (
            len(annees_meme_periode) / annees_etude * 100
            if annees_etude
            else np.nan
        )
    else:
        mois_fenetre = set()
        annees_meme_periode = []
        regularite = np.nan

    dates_valides = (
        dans_rayon["date_analyse"]
        .dropna()
        .dt.normalize()
        .drop_duplicates()
        .sort_values()
    )
    ecarts = dates_valides.diff().dt.total_seconds().div(86400).dropna()
    intervalle_median = float(ecarts.median()) if not ecarts.empty else np.nan

    return {
        "taxonKey": taxon_key,
        "Nom scientifique": nom,
        "Observations totales dans la zone": len(observations),
        "Observations dans le meilleur rayon de 1 km": nombre_rayon,
        "Latitude du centre du rayon": centre_latitude,
        "Longitude du centre du rayon": centre_longitude,
        "Saison la plus observee": saison_pic,
        "Mois le plus observe": MOIS_FR.get(mois_pic, "Indetermine"),
        "Observations du mois pic": (
            int(compte_mois.loc[mois_pic]) if mois_pic is not None else 0
        ),
        "Intervalle median entre dates (jours)": intervalle_median,
        "Intervalle median interprete": intervalle_en_texte(intervalle_median),
        "Annees observees dans ce rayon": len(annees_observees),
        "Annees avec observation autour du mois pic": len(annees_meme_periode),
        "Annees dans la periode etudiee": annees_etude,
        "Regularite meme periode (%)": regularite,
        "Premiere date exploitable": (
            dates_valides.min().strftime("%Y-%m-%d")
            if not dates_valides.empty
            else "Indeterminee"
        ),
        "Derniere date exploitable": (
            dates_valides.max().strftime("%Y-%m-%d")
            if not dates_valides.empty
            else "Indeterminee"
        ),
    }


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    if not FICHIER_ENTREE.exists():
        raise FileNotFoundError(f"Fichier introuvable : {FICHIER_ENTREE}")

    df = pd.read_csv(FICHIER_ENTREE, low_memory=False)
    colonnes_requises = {
        "scientificName",
        "taxonKey",
        "decimalLatitude",
        "decimalLongitude",
        "eventDate",
        "year",
        "month",
    }
    colonnes_absentes = colonnes_requises.difference(df.columns)
    if colonnes_absentes:
        raise ValueError(
            "Colonnes manquantes dans occurrences.csv : "
            + ", ".join(sorted(colonnes_absentes))
        )

    df["decimalLatitude"] = pd.to_numeric(
        df["decimalLatitude"], errors="coerce"
    )
    df["decimalLongitude"] = pd.to_numeric(
        df["decimalLongitude"], errors="coerce"
    )
    df = df.dropna(
        subset=["scientificName", "decimalLatitude", "decimalLongitude"]
    ).copy()
    df = df[
        df["decimalLatitude"].between(-90, 90)
        & df["decimalLongitude"].between(-180, 180)
    ].copy()

    dates, annees, mois = preparer_dates(df)
    df["date_analyse"] = dates
    df["annee_analyse"] = annees
    df["mois_analyse"] = mois

    annees_valides = df["annee_analyse"].dropna().astype(int)
    annees_etude = (
        int(annees_valides.max() - annees_valides.min() + 1)
        if not annees_valides.empty
        else 0
    )

    projection = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:32629",
        always_xy=True,
    )
    df["x_m"], df["y_m"] = projection.transform(
        df["decimalLongitude"].to_numpy(),
        df["decimalLatitude"].to_numpy(),
    )

    taxon_keys = df["taxonKey"].astype("string")
    noms = df["scientificName"].astype("string").str.strip()
    df["id_espece"] = taxon_keys.where(
        taxon_keys.notna() & taxon_keys.ne(""),
        "nom:" + noms,
    )

    resultats = [
        analyser_espece(groupe, annees_etude)
        for _, groupe in df.groupby("id_espece", sort=False, dropna=False)
    ]
    classement = pd.DataFrame(resultats).sort_values(
        [
            "Observations dans le meilleur rayon de 1 km",
            "Observations totales dans la zone",
        ],
        ascending=[False, False],
    )
    classement.insert(0, "Rang", range(1, len(classement) + 1))
    top20 = classement.head(20).copy()

    # CSV compatible avec les paramètres régionaux français d'Excel
    top20.to_csv(
        FICHIER_SORTIE,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )

    with pd.ExcelWriter(FICHIER_EXCEL_SORTIE, engine="openpyxl") as writer:
        top20.to_excel(writer, sheet_name="Top 20", index=False)
        feuille = writer.sheets["Top 20"]
        feuille.freeze_panes = "A2"
        feuille.auto_filter.ref = feuille.dimensions
        for colonne in feuille.columns:
            largeur = max(len(str(cellule.value or "")) for cellule in colonne)
            feuille.column_dimensions[colonne[0].column_letter].width = min(
                largeur + 2, 48
            )

    colonnes_console = [
        "Rang",
        "Nom scientifique",
        "Observations totales dans la zone",
        "Observations dans le meilleur rayon de 1 km",
        "Saison la plus observee",
        "Mois le plus observe",
        "Intervalle median interprete",
        "Annees avec observation autour du mois pic",
        "Annees dans la periode etudiee",
        "Regularite meme periode (%)",
    ]
    print(f"Observations avec coordonnees : {len(df)}")
    print(f"Especes analysees : {len(classement)}")
    print(f"Periode couverte : {annees_valides.min()} - {annees_valides.max()}")
    print("\nTOP 20 - classement par occurrences dans un rayon de 1 km")
    print(top20[colonnes_console].to_string(index=False))
    print(f"\nFichier CSV cree : {FICHIER_SORTIE}")
    print(f"Fichier Excel cree : {FICHIER_EXCEL_SORTIE}")


if __name__ == "__main__":
    main()
