import json
from pathlib import Path

import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_DONNEES = RACINE_PROJET / "data_gbif_maroc"
DOSSIER_ETUDE = RACINE_PROJET / "data" / "etude_ciconia"
FICHIER_OCCURRENCES = DOSSIER_DONNEES / "occurrences.csv"
FICHIER_CSV_SORTIE = DOSSIER_ETUDE / "ciconia_zones_tampon_1km.csv"
FICHIER_GEOJSON_SORTIE = DOSSIER_ETUDE / "ciconia_zones_tampon_1km.geojson"

TAXON_KEY = "2481912"
RAYON_METRES = 1000
SEGMENTS_PAR_QUADRANT = 16
CRS_METRIQUE = "EPSG:32629"
CRS_GEOJSON = "EPSG:4326"

MOIS_VERS_SAISON = {
    12: "hiver",
    1: "hiver",
    2: "hiver",
    3: "printemps",
    4: "printemps",
    5: "printemps",
    6: "ete",
    7: "ete",
    8: "ete",
    9: "automne",
    10: "automne",
    11: "automne",
}


def charger_observations():
    colonnes = {
        "gbifID",
        "taxonKey",
        "scientificName",
        "decimalLatitude",
        "decimalLongitude",
        "eventDate",
        "year",
        "month",
        "coordinateUncertaintyInMeters",
        "country",
    }
    if not FICHIER_OCCURRENCES.exists():
        raise FileNotFoundError(
            f"Fichier GBIF introuvable : {FICHIER_OCCURRENCES}"
        )

    observations = pd.read_csv(
        FICHIER_OCCURRENCES,
        usecols=lambda colonne: colonne in colonnes,
        dtype={"gbifID": "string", "taxonKey": "string"},
        low_memory=False,
    )
    colonnes_requises = {
        "taxonKey",
        "decimalLatitude",
        "decimalLongitude",
    }
    absentes = colonnes_requises.difference(observations.columns)
    if absentes:
        raise ValueError(
            "Colonnes manquantes dans occurrences.csv : "
            + ", ".join(sorted(absentes))
        )

    observations["taxonKey"] = observations["taxonKey"].str.strip()
    observations = observations.loc[
        observations["taxonKey"].eq(TAXON_KEY)
    ].copy()
    if "country" in observations.columns:
        pays = observations["country"].fillna("").astype(str).str.strip().str.casefold()
        observations = observations.loc[pays.isin({"morocco", "maroc"})].copy()

    for colonne in ("decimalLatitude", "decimalLongitude"):
        observations[colonne] = pd.to_numeric(
            observations[colonne], errors="coerce"
        )
    observations = observations.dropna(
        subset=["decimalLatitude", "decimalLongitude"]
    ).copy()
    observations = observations.loc[
        observations["decimalLatitude"].between(-90, 90)
        & observations["decimalLongitude"].between(-180, 180)
    ].copy()
    if observations.empty:
        raise ValueError(
            "Aucune occurrence georeferencee de Ciconia ciconia au Maroc."
        )

    dates = pd.to_datetime(
        observations.get(
            "eventDate", pd.Series("", index=observations.index)
        ),
        errors="coerce",
        utc=True,
    )
    for colonne, date_valeur in (("year", dates.dt.year), ("month", dates.dt.month)):
        if colonne in observations.columns:
            observations[colonne] = pd.to_numeric(
                observations[colonne], errors="coerce"
            ).fillna(date_valeur)
        else:
            observations[colonne] = date_valeur
        observations[colonne] = observations[colonne].where(
            observations[colonne].between(1 if colonne == "month" else 1900, 12 if colonne == "month" else 2100)
        )

    observations["year"] = observations["year"].astype("Int64")
    observations["month"] = observations["month"].astype("Int64")
    observations["saison"] = observations["month"].map(
        lambda mois: MOIS_VERS_SAISON.get(int(mois))
        if pd.notna(mois)
        else None
    )
    observations["annee_saison"] = observations["year"]
    observation_decembre = observations["month"].eq(12)
    observations.loc[observation_decembre, "annee_saison"] += 1
    observations["annee_saison"] = observations["annee_saison"].astype("Int64")

    if "gbifID" not in observations.columns:
        observations["gbifID"] = pd.Series(
            [pd.NA] * len(observations),
            index=observations.index,
            dtype="string",
        )
    observations["gbifID"] = observations["gbifID"].fillna("")

    if "eventDate" not in observations.columns:
        observations["eventDate"] = pd.Series(
            [pd.NA] * len(observations),
            index=observations.index,
            dtype="string",
        )
    if "scientificName" not in observations.columns:
        observations["scientificName"] = "Ciconia ciconia"
    if "coordinateUncertaintyInMeters" not in observations.columns:
        observations["coordinateUncertaintyInMeters"] = np.nan
    observations["coordinateUncertaintyInMeters"] = pd.to_numeric(
        observations["coordinateUncertaintyInMeters"], errors="coerce"
    )
    return observations.reset_index(drop=True)


def creer_tampons(observations):
    vers_metres = Transformer.from_crs(
        CRS_GEOJSON, CRS_METRIQUE, always_xy=True
    ).transform
    vers_geojson = Transformer.from_crs(
        CRS_METRIQUE, CRS_GEOJSON, always_xy=True
    ).transform
    lignes_csv = []
    entites_geojson = []

    for index, observation in observations.iterrows():
        longitude = float(observation["decimalLongitude"])
        latitude = float(observation["decimalLatitude"])
        x, y = vers_metres(longitude, latitude)
        point_metrique = shape(
            {"type": "Point", "coordinates": (x, y)}
        )
        tampon_metrique = point_metrique.buffer(
            RAYON_METRES,
            quad_segs=SEGMENTS_PAR_QUADRANT,
        )
        tampon_geojson = transform(vers_geojson, tampon_metrique)
        feature_id = index + 1
        annee = observation["year"]
        mois = observation["month"]
        annee_saison = observation["annee_saison"]
        incertitude = observation["coordinateUncertaintyInMeters"]
        date_brute = observation["eventDate"]
        date_export = (
            str(date_brute)
            if pd.notna(date_brute) and str(date_brute).strip()
            else (
                f"{int(annee):04d}-{int(mois):02d}"
                if pd.notna(annee) and pd.notna(mois)
                else None
            )
        )
        propriete = {
            "feature_id": feature_id,
            "gbifID": str(observation["gbifID"]),
            "taxonKey": TAXON_KEY,
            "scientificName": str(observation["scientificName"]),
            "observation_latitude": latitude,
            "observation_longitude": longitude,
            "eventDate": date_export,
            "year": int(annee) if pd.notna(annee) else None,
            "month": int(mois) if pd.notna(mois) else None,
            "saison": observation["saison"],
            "annee_saison": (
                int(annee_saison) if pd.notna(annee_saison) else None
            ),
            "coordinate_uncertainty_m": (
                float(incertitude) if pd.notna(incertitude) else None
            ),
            "buffer_radius_m": RAYON_METRES,
            "buffer_area_km2": round(tampon_metrique.area / 1_000_000, 6),
        }
        entites_geojson.append(
            {
                "type": "Feature",
                "id": feature_id,
                "geometry": mapping(tampon_geojson),
                "properties": propriete,
            }
        )
        lignes_csv.append(propriete)

    return lignes_csv, entites_geojson


def main():
    observations = charger_observations()
    lignes_csv, entites_geojson = creer_tampons(observations)
    DOSSIER_ETUDE.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(lignes_csv).to_csv(
        FICHIER_CSV_SORTIE,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )
    collection = {
        "type": "FeatureCollection",
        "name": "ciconia_zones_tampon_1km",
        "crs": {"type": "name", "properties": {"name": CRS_GEOJSON}},
        "features": entites_geojson,
    }
    with FICHIER_GEOJSON_SORTIE.open("w", encoding="utf-8") as sortie:
        json.dump(collection, sortie, ensure_ascii=False)

    dates_absentes = sum(
        pd.isna(ligne["year"]) or pd.isna(ligne["month"])
        for ligne in lignes_csv
    )
    print(f"Occurrences traitees : {len(lignes_csv)}")
    print(f"Tampon par occurrence : rayon de {RAYON_METRES} m")
    print(f"Observations sans mois/annee exploitable : {dates_absentes}")
    print(f"CSV des attributs : {FICHIER_CSV_SORTIE}")
    print(f"GeoJSON des polygones pour QGIS : {FICHIER_GEOJSON_SORTIE}")
    print(
        "Ces fichiers contiennent les zones et les informations GBIF; "
        "ils n'incluent pas encore de statistiques Sentinel-2."
    )


if __name__ == "__main__":
    main()
