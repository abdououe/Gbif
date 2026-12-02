from pathlib import Path
import sys

import numpy as np
import pandas as pd
from pyproj import Transformer


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_DONNEES = RACINE_PROJET / "data_gbif_maroc"
FICHIER_ENTREE = DOSSIER_DONNEES / "occurrences.csv"
FICHIER_SORTIE = DOSSIER_DONNEES / "comparaison_observations_auto_manuelles.xlsx"

METHODES = {
    "HUMAN_OBSERVATION": "Manuelles",
    "MACHINE_OBSERVATION": "Automatiques",
}

NOMS_MOIS = {
    1: "Janvier", 2: "Fevrier", 3: "Mars", 4: "Avril",
    5: "Mai", 6: "Juin", 7: "Juillet", 8: "Aout",
    9: "Septembre", 10: "Octobre", 11: "Novembre", 12: "Decembre",
}


def preparer_dates(df):
    texte = df["eventDate"].fillna("").astype(str).str.strip()
    dates = pd.to_datetime(
        texte,
        format="mixed",
        errors="coerce",
        utc=True,
    )

    intervalles = texte.str.extract(
        r"^(\d{4}-\d{2}-\d{2})/(\d{4}-\d{2}-\d{2})$"
    )
    debut = pd.to_datetime(intervalles[0], errors="coerce", utc=True)
    fin = pd.to_datetime(intervalles[1], errors="coerce", utc=True)
    duree_jours = (fin - debut).dt.total_seconds() / 86400
    milieu = debut + (fin - debut) / 2
    dates = dates.fillna(milieu.where(duree_jours.le(31)))

    annee_seule = texte.str.fullmatch(r"\d{4}", na=False)
    dates.loc[annee_seule] = pd.NaT

    annees = pd.to_numeric(df["year"], errors="coerce")
    annee_texte = pd.to_numeric(texte.str.extract(r"^(\d{4})")[0], errors="coerce")
    annees = annees.fillna(dates.dt.year).fillna(annee_texte)

    mois = pd.to_numeric(df["month"], errors="coerce")
    mois = mois.fillna(dates.dt.month)
    mois = mois.where(mois.between(1, 12))
    return dates, annees, mois


def construire_comparatif_especes(df):
    identifiants = df["taxonKey"].astype("string")
    noms = df["scientificName"].astype("string").str.strip()
    df["id_espece"] = identifiants.where(
        identifiants.notna() & identifiants.ne(""),
        "nom:" + noms,
    )

    nom_par_id = df.groupby("id_espece", sort=False)["scientificName"].agg(
        lambda valeurs: valeurs.dropna().iloc[0] if valeurs.notna().any() else "Inconnu"
    )
    taxon_par_id = df.groupby("id_espece", sort=False)["taxonKey"].first()

    comptes = pd.crosstab(df["id_espece"], df["methode"])
    for methode in METHODES.values():
        if methode not in comptes.columns:
            comptes[methode] = 0

    comptes = comptes.rename_axis("id_espece").reset_index()
    comptes["taxonKey"] = comptes["id_espece"].map(taxon_par_id)
    comptes["Nom scientifique"] = comptes["id_espece"].map(nom_par_id)
    comptes["Ecart automatique - manuel"] = (
        comptes["Automatiques"] - comptes["Manuelles"]
    )
    comptes["Part automatique (%)"] = (
        comptes["Automatiques"]
        / (comptes["Automatiques"] + comptes["Manuelles"]).replace(0, np.nan)
    )
    return comptes.sort_values(
        ["Manuelles", "Automatiques"], ascending=False
    )


def compter_cellules_1km(df):
    avec_coordonnees = df.dropna(
        subset=["decimalLatitude", "decimalLongitude"]
    ).copy()
    avec_coordonnees = avec_coordonnees[
        avec_coordonnees["decimalLatitude"].between(-90, 90)
        & avec_coordonnees["decimalLongitude"].between(-180, 180)
    ]
    projection = Transformer.from_crs(
        "EPSG:4326", "EPSG:32629", always_xy=True
    )
    x, y = projection.transform(
        avec_coordonnees["decimalLongitude"].to_numpy(),
        avec_coordonnees["decimalLatitude"].to_numpy(),
    )
    avec_coordonnees["cellule_x"] = np.floor(np.asarray(x) / 1000).astype(int)
    avec_coordonnees["cellule_y"] = np.floor(np.asarray(y) / 1000).astype(int)

    cellules = {}
    for methode in METHODES.values():
        groupe = avec_coordonnees[avec_coordonnees["methode"] == methode]
        cellules[methode] = set(zip(groupe["cellule_x"], groupe["cellule_y"]))
    return avec_coordonnees, cellules


def construire_resume(df, coordonnees, cellules, annees, mois):
    total_compare = len(df)
    cellules_manuel = cellules["Manuelles"]
    cellules_auto = cellules["Automatiques"]
    union_cellules = cellules_manuel | cellules_auto
    jaccard_cellules = (
        len(cellules_manuel & cellules_auto) / len(union_cellules)
        if union_cellules
        else np.nan
    )

    comptes_especes = construire_comparatif_especes(df)
    taxons_manuels = set(
        df.loc[df["methode"] == "Manuelles", "id_espece"].dropna()
    )
    taxons_auto = set(
        df.loc[df["methode"] == "Automatiques", "id_espece"].dropna()
    )
    union_taxons = taxons_manuels | taxons_auto
    jaccard_taxons = (
        len(taxons_manuels & taxons_auto) / len(union_taxons)
        if union_taxons
        else np.nan
    )

    lignes_resume = []
    for methode in ("Manuelles", "Automatiques"):
        groupe = df[df["methode"] == methode]
        groupe_coord = coordonnees[coordonnees["methode"] == methode]
        precision = pd.to_numeric(
            groupe["coordinateUncertaintyInMeters"], errors="coerce"
        ).dropna()
        annees_groupe = annees.loc[groupe.index].dropna()
        mois_groupe = mois.loc[groupe.index].dropna()
        top_espece = comptes_especes.sort_values(
            methode, ascending=False
        ).iloc[0]

        lignes_resume.append(
            {
                "Methode": methode,
                "Nombre d'observations": len(groupe),
                "Part des deux methodes (%)": (
                    len(groupe) / total_compare if total_compare else np.nan
                ),
                "Taxons distincts": groupe["id_espece"].nunique(),
                "Observations avec coordonnees": len(groupe_coord),
                "Part avec coordonnees (%)": (
                    len(groupe_coord) / len(groupe) if len(groupe) else np.nan
                ),
                "Incertitude mediane des coordonnees (m)": (
                    float(precision.median()) if not precision.empty else np.nan
                ),
                "Cellules geographiques de 1 km": len(cellules[methode]),
                "Observations avec annee": int(annees_groupe.notna().sum()),
                "Observations avec mois": int(mois_groupe.notna().sum()),
                "Premiere annee": int(annees_groupe.min()) if not annees_groupe.empty else np.nan,
                "Derniere annee": int(annees_groupe.max()) if not annees_groupe.empty else np.nan,
                "Espece la plus observee": top_espece["Nom scientifique"],
                "Occurrences de cette espece": int(top_espece[methode]),
            }
        )

    resume = pd.DataFrame(lignes_resume)
    resume_complementaire = pd.DataFrame(
        [
            {"Indicateur": "Taxons observes par les deux methodes", "Valeur": len(taxons_manuels & taxons_auto)},
            {"Indicateur": "Jaccard des taxons communs (%)", "Valeur": jaccard_taxons},
            {"Indicateur": "Cellules de 1 km partagees", "Valeur": len(cellules_manuel & cellules_auto)},
            {"Indicateur": "Jaccard des cellules geographiques (%)", "Valeur": jaccard_cellules},
        ]
    )

    par_annee = pd.crosstab(df["annee_analyse"], df["methode"])
    for methode in METHODES.values():
        if methode not in par_annee.columns:
            par_annee[methode] = 0
    par_annee = par_annee.rename_axis("Annee").reset_index()
    par_annee["Ecart automatique - manuel"] = (
        par_annee["Automatiques"] - par_annee["Manuelles"]
    )

    par_mois = pd.crosstab(df["mois_analyse"], df["methode"])
    par_mois = par_mois.reindex(range(1, 13), fill_value=0)
    for methode in METHODES.values():
        if methode not in par_mois.columns:
            par_mois[methode] = 0
    par_mois.index.name = "Numero du mois"
    par_mois = par_mois.reset_index()
    par_mois["Mois"] = par_mois["Numero du mois"].map(NOMS_MOIS)
    par_mois["Part mensuelle manuelle (%)"] = (
        par_mois["Manuelles"] / max(1, par_mois["Manuelles"].sum())
    )
    par_mois["Part mensuelle automatique (%)"] = (
        par_mois["Automatiques"] / max(1, par_mois["Automatiques"].sum())
    )
    par_mois["Ecart automatique - manuel"] = (
        par_mois["Automatiques"] - par_mois["Manuelles"]
    )

    return resume, resume_complementaire, par_annee, par_mois, comptes_especes


def mettre_en_forme_excel(fichier):
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    classeur = load_workbook(fichier)
    for feuille in classeur.worksheets:
        feuille.freeze_panes = "A2"
        feuille.auto_filter.ref = feuille.dimensions
        for cellule in feuille[1]:
            cellule.font = Font(bold=True, color="FFFFFF")
            cellule.fill = PatternFill("solid", fgColor="265B4E")
            cellule.alignment = Alignment(wrap_text=True, vertical="center")
        feuille.row_dimensions[1].height = 32
        for colonne in feuille.columns:
            lettre = colonne[0].column_letter
            largeur = max(len(str(cellule.value or "")) for cellule in colonne)
            feuille.column_dimensions[lettre].width = min(largeur + 2, 48)
    classeur.save(fichier)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")

    if not FICHIER_ENTREE.exists():
        raise FileNotFoundError(f"Fichier introuvable : {FICHIER_ENTREE}")

    occurrences = pd.read_csv(FICHIER_ENTREE, low_memory=False)
    colonnes_requises = {
        "basisOfRecord", "scientificName", "taxonKey", "eventDate",
        "year", "month", "decimalLatitude", "decimalLongitude",
        "coordinateUncertaintyInMeters",
    }
    absentes = colonnes_requises.difference(occurrences.columns)
    if absentes:
        raise ValueError(
            "Colonnes manquantes : " + ", ".join(sorted(absentes))
        )

    occurrences["basis_normalise"] = (
        occurrences["basisOfRecord"].astype("string").str.strip().str.upper()
    )
    occurrences["methode"] = occurrences["basis_normalise"].map(METHODES)
    df = occurrences[occurrences["methode"].notna()].copy()
    if df.empty:
        raise ValueError(
            "Aucune ligne HUMAN_OBSERVATION ou MACHINE_OBSERVATION trouvee."
        )

    df["decimalLatitude"] = pd.to_numeric(
        df["decimalLatitude"], errors="coerce"
    )
    df["decimalLongitude"] = pd.to_numeric(
        df["decimalLongitude"], errors="coerce"
    )
    df["coordinateUncertaintyInMeters"] = pd.to_numeric(
        df["coordinateUncertaintyInMeters"], errors="coerce"
    )
    dates, annees, mois = preparer_dates(df)
    df["annee_analyse"] = annees
    df["mois_analyse"] = mois

    coordonnees, cellules = compter_cellules_1km(df)
    resume, complement, par_annee, par_mois, comparatif_especes = construire_resume(
        df, coordonnees, cellules, annees, mois
    )

    top_manuelles = comparatif_especes[
        comparatif_especes["Manuelles"] > 0
    ].sort_values("Manuelles", ascending=False).head(20).copy()
    top_manuelles.insert(0, "Rang", range(1, len(top_manuelles) + 1))
    top_automatiques = comparatif_especes[
        comparatif_especes["Automatiques"] > 0
    ].sort_values("Automatiques", ascending=False).head(20).copy()
    top_automatiques.insert(0, "Rang", range(1, len(top_automatiques) + 1))

    types_exclus = (
        occurrences.loc[occurrences["methode"].isna(), "basis_normalise"]
        .fillna("NON RENSEIGNE")
        .value_counts()
        .rename_axis("Type GBIF exclu")
        .reset_index(name="Nombre d'observations")
    )
    methode = pd.DataFrame(
        [
            ("Source", str(FICHIER_ENTREE)),
            ("Observations manuelles", "basisOfRecord = HUMAN_OBSERVATION"),
            ("Observations automatiques", "basisOfRecord = MACHINE_OBSERVATION"),
            ("Comptage des taxons", "taxonKey; le nom scientifique sert de repli si taxonKey manque."),
            ("Cellules de 1 km", "Grille de carres de 1000 m en projection EPSG:32629; ce n'est pas un cercle de rayon 1 km."),
            ("Part mensuelle", "Nombre d'observations du mois divise par le total de la methode disposant d'un mois."),
            ("Incertitude", "Mediane de coordinateUncertaintyInMeters; les valeurs manquantes sont ignorees."),
            ("Limite", "La comparaison porte sur les enregistrements GBIF et peut refleter des differences d'effort, de protocole ou de couverture entre les methodes."),
            ("Dates parsees", int(dates.notna().sum())),
        ],
        columns=["Element", "Description"],
    )

    with pd.ExcelWriter(FICHIER_SORTIE, engine="openpyxl") as writer:
        resume.to_excel(writer, sheet_name="Resume", index=False)
        complement.to_excel(writer, sheet_name="Recouvrement", index=False)
        top_manuelles.to_excel(writer, sheet_name="Top 20 manuelles", index=False)
        top_automatiques.to_excel(writer, sheet_name="Top 20 automatiques", index=False)
        comparatif_especes.to_excel(writer, sheet_name="Comparaison especes", index=False)
        par_annee.to_excel(writer, sheet_name="Par annee", index=False)
        par_mois.to_excel(writer, sheet_name="Par mois", index=False)
        types_exclus.to_excel(writer, sheet_name="Autres types GBIF", index=False)
        methode.to_excel(writer, sheet_name="Methode", index=False)
    mettre_en_forme_excel(FICHIER_SORTIE)

    print("COMPARAISON DES OBSERVATIONS GBIF")
    print(resume.to_string(index=False))
    print("\nRecouvrement des taxons et des cellules geographiques de 1 km :")
    print(complement.to_string(index=False))
    print("\nTOP 20 - observations manuelles")
    print(top_manuelles[["Rang", "Nom scientifique", "Manuelles", "Automatiques"]].to_string(index=False))
    print("\nTOP 20 - observations automatiques")
    print(top_automatiques[["Rang", "Nom scientifique", "Manuelles", "Automatiques"]].to_string(index=False))
    print("\nAutres types GBIF exclus de la comparaison :")
    print(types_exclus.to_string(index=False))
    print(f"\nClasseur Excel cree : {FICHIER_SORTIE}")


if __name__ == "__main__":
    main()