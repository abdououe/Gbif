import calendar
import json
from pathlib import Path

import numpy as np
import pandas as pd


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_DONNEES = RACINE_PROJET / "data_gbif_maroc"
DOSSIER_ETUDE = RACINE_PROJET / "data" / "etude_ciconia"
FICHIER_OCCURRENCES = DOSSIER_DONNEES / "occurrences.csv"
DOSSIER_ERA5 = DOSSIER_DONNEES / "era5_temperature"
FICHIER_ERA5_MANUEL = (
    RACINE_PROJET / "data" / "rabat_sale" / "data_stream-moda.nc"
)
ANNEE_DEBUT = 2018
NOMBRE_ANNEES = 6
TAXON_KEY = "2481912"
PADDING_DEGRE = 0.2

NOMS_SAISONS = {
    "hiver": "Hiver",
    "printemps": "Printemps",
    "ete": "Ete",
    "automne": "Automne",
}


def charger_observations():
    colonnes = {
        "gbifID",
        "taxonKey",
        "decimalLatitude",
        "decimalLongitude",
        "eventDate",
        "year",
        "month",
        "country",
    }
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

    if "year" not in observations.columns:
        observations["year"] = np.nan
    if "month" not in observations.columns:
        observations["month"] = np.nan
    observations["year"] = pd.to_numeric(observations["year"], errors="coerce")
    observations["month"] = pd.to_numeric(
        observations["month"], errors="coerce"
    )
    if "eventDate" in observations.columns:
        dates = pd.to_datetime(
            observations["eventDate"], errors="coerce", utc=True
        )
        observations["year"] = observations["year"].fillna(dates.dt.year)
        observations["month"] = observations["month"].fillna(dates.dt.month)

    observations = observations.dropna(subset=["year", "month"]).copy()
    observations["year"] = observations["year"].astype(int)
    observations["month"] = observations["month"].astype(int)
    observations = observations.loc[
        observations["month"].between(1, 12)
    ].copy()

    observations["saison"] = observations["month"].map(
        {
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
    )
    observations["annee_saison"] = observations["year"]
    observations.loc[
        observations["month"].eq(12), "annee_saison"
    ] += 1

    annee_fin = ANNEE_DEBUT + NOMBRE_ANNEES - 1
    observations = observations.loc[
        observations["annee_saison"].between(ANNEE_DEBUT, annee_fin)
    ].copy()
    if observations.empty:
        raise ValueError(
            f"Aucune occurrence datee de Ciconia ciconia pour les saisons "
            f"{ANNEE_DEBUT}-{annee_fin}."
        )
    if "gbifID" not in observations.columns:
        observations["gbifID"] = pd.Series(
            [f"ligne_{i}" for i in range(len(observations))],
            index=observations.index,
            dtype="string",
        )
    else:
        observations["gbifID"] = observations["gbifID"].fillna(
            pd.Series(
                [f"ligne_{i}" for i in range(len(observations))],
                index=observations.index,
                dtype="string",
            )
        )
    return observations.reset_index(drop=True)


def creer_requete(occurrences):
    annees = list(range(ANNEE_DEBUT - 1, ANNEE_DEBUT + NOMBRE_ANNEES))
    nord = min(90.0, float(occurrences["decimalLatitude"].max()) + PADDING_DEGRE)
    sud = max(-90.0, float(occurrences["decimalLatitude"].min()) - PADDING_DEGRE)
    ouest = max(
        -180.0, float(occurrences["decimalLongitude"].min()) - PADDING_DEGRE
    )
    est = min(
        180.0, float(occurrences["decimalLongitude"].max()) + PADDING_DEGRE
    )
    return {
        "product_type": ["monthly_averaged_reanalysis"],
        "variable": ["2m_temperature"],
        "year": [str(annee) for annee in annees],
        "month": [f"{mois:02d}" for mois in range(1, 13)],
        "time": ["00:00"],
        "area": [nord, ouest, sud, est],
        "data_format": "netcdf",
        "download_format": "unarchived",
    }


def obtenir_fichier_era5(requete):
    if FICHIER_ERA5_MANUEL.exists():
        print(f"Utilisation du NetCDF ERA5-Land fourni : {FICHIER_ERA5_MANUEL}")
        return FICHIER_ERA5_MANUEL

    DOSSIER_ERA5.mkdir(parents=True, exist_ok=True)
    annees = requete["year"]
    fichier = DOSSIER_ERA5 / (
        f"era5_land_t2m_{annees[0]}_{annees[-1]}.nc"
    )
    fichier_requete = fichier.with_suffix(".request.json")
    requete_existante = None
    if fichier_requete.exists():
        with fichier_requete.open(encoding="utf-8") as entree:
            requete_existante = json.load(entree)
    if fichier.exists() and fichier.stat().st_size > 0:
        if requete_existante == requete:
            print(f"Fichier ERA5-Land deja present : {fichier}")
            return fichier

    try:
        import cdsapi
    except ImportError as erreur:
        raise RuntimeError(
            "Le module cdsapi est necessaire. Installe les dependances "
            "indiquees dans requirements-temperature.txt."
        ) from erreur

    print("Telechargement ERA5-Land mensuel (temperature a 2 m)...")
    client = cdsapi.Client()
    client.retrieve(
        "reanalysis-era5-land-monthly-means",
        requete,
        str(fichier),
    )
    if not fichier.exists() or fichier.stat().st_size == 0:
        raise RuntimeError(
            f"Le telechargement ERA5-Land n'a pas produit de fichier valide : "
            f"{fichier}"
        )
    with fichier_requete.open("w", encoding="utf-8") as sortie:
        json.dump(requete, sortie, indent=2)
    return fichier


def saison_mois_annees(annee_saison, saison):
    if saison == "hiver":
        return [
            (annee_saison - 1, 12),
            (annee_saison, 1),
            (annee_saison, 2),
        ]
    mois_saison = {
        "printemps": (3, 4, 5),
        "ete": (6, 7, 8),
        "automne": (9, 10, 11),
    }
    return [(annee_saison, mois) for mois in mois_saison[saison]]


def extraire_temperatures(fichier_era5, occurrences):
    try:
        import xarray as xr
    except ImportError as erreur:
        raise RuntimeError(
            "Le module xarray est necessaire. Installe les dependances "
            "indiquees dans requirements-temperature.txt."
        ) from erreur

    with xr.open_dataset(fichier_era5) as dataset:
        nom_variable = next(
            (
                nom
                for nom in ("t2m", "2m_temperature")
                if nom in dataset.data_vars
            ),
            None,
        )
        if nom_variable is None:
            raise ValueError(
                "Variable de temperature introuvable dans le NetCDF. Variables "
                f"disponibles : {list(dataset.data_vars)}"
            )
        temperature = dataset[nom_variable]
        dimension_temps = next(
            (dim for dim in temperature.dims if dim.lower() in {"time", "valid_time"}),
            None,
        )
        dimension_latitude = next(
            (
                dim
                for dim in temperature.dims
                if dim.lower() in {"latitude", "lat"}
            ),
            None,
        )
        dimension_longitude = next(
            (
                dim
                for dim in temperature.dims
                if dim.lower() in {"longitude", "lon"}
            ),
            None,
        )
        if not all(
            (dimension_temps, dimension_latitude, dimension_longitude)
        ):
            raise ValueError(
                "Le NetCDF doit contenir des dimensions temps, latitude et "
                f"longitude. Dimensions trouvees : {temperature.dims}"
            )
        for dimension in list(temperature.dims):
            if dimension not in {
                dimension_temps,
                dimension_latitude,
                dimension_longitude,
            }:
                if temperature.sizes[dimension] != 1:
                    raise ValueError(
                        f"Dimension NetCDF inattendue non singleton : {dimension}"
                    )
                temperature = temperature.isel({dimension: 0})

        unite = str(temperature.attrs.get("units", "K")).strip().lower()
        if unite in {"k", "kelvin"}:
            temperature = temperature - 273.15
        elif unite not in {"c", "°c", "degc", "celsius"}:
            raise ValueError(
                f"Unite de temperature non reconnue dans le NetCDF : {unite}"
            )

        dates_temps = pd.DatetimeIndex(
            pd.to_datetime(dataset[dimension_temps].values)
        )
        temperature = temperature.transpose(
            dimension_temps, dimension_latitude, dimension_longitude
        )
        latitudes = np.asarray(dataset[dimension_latitude].values, dtype=float)
        longitudes = np.asarray(dataset[dimension_longitude].values, dtype=float)
        latitudes_obs = occurrences["decimalLatitude"].to_numpy(dtype=float)
        longitudes_obs = occurrences["decimalLongitude"].to_numpy(dtype=float)
        if np.nanmin(longitudes) >= 0 and np.nanmax(longitudes) > 180:
            longitudes_obs = np.mod(longitudes_obs, 360)
        if (
            latitudes_obs.min() < np.nanmin(latitudes)
            or latitudes_obs.max() > np.nanmax(latitudes)
            or longitudes_obs.min() < np.nanmin(longitudes)
            or longitudes_obs.max() > np.nanmax(longitudes)
        ):
            raise ValueError(
                "La zone du fichier ERA5-Land ne couvre pas toutes les "
                "occurrences a traiter."
            )
        indices_lat = np.abs(
            latitudes[:, None] - latitudes_obs[None, :]
        ).argmin(axis=0)
        indices_lon = np.abs(
            longitudes[:, None] - longitudes_obs[None, :]
        ).argmin(axis=0)
        temperatures_cellules = temperature.values[
            :,
            indices_lat,
            indices_lon,
        ]

        sortie = occurrences[
            [
                "gbifID",
                "taxonKey",
                "year",
                "month",
                "decimalLatitude",
                "decimalLongitude",
                "saison",
                "annee_saison",
            ]
        ].copy()
        sortie["saison"] = sortie["saison"].map(NOMS_SAISONS)
        sortie["latitude_pixel_era5"] = latitudes[indices_lat]
        sortie["longitude_pixel_era5"] = longitudes[indices_lon]
        sortie["cellule_era5"] = [
            f"{index_lat}_{index_lon}"
            for index_lat, index_lon in zip(indices_lat, indices_lon)
        ]

        temperatures = []
        for index, observation in sortie.iterrows():
            saison = next(
                nom
                for nom, traduit in NOMS_SAISONS.items()
                if traduit == observation["saison"]
            )
            annee_saison = int(observation["annee_saison"])
            mois_annees = saison_mois_annees(annee_saison, saison)
            indices_temps = []
            poids_jours = []
            for annee, mois in mois_annees:
                indices = np.flatnonzero(
                    (dates_temps.year == annee)
                    & (dates_temps.month == mois)
                )
                if len(indices) != 1:
                    raise ValueError(
                        f"Il faut exactement une moyenne mensuelle pour "
                        f"{annee}-{mois:02d}; trouve : {len(indices)}."
                    )
                indices_temps.append(int(indices[0]))
                poids_jours.append(calendar.monthrange(annee, mois)[1])

            valeurs = temperatures_cellules[
                indices_temps, index
            ]
            valeurs = np.asarray(valeurs, dtype=float)
            poids = np.asarray(poids_jours, dtype=float)
            valides = np.isfinite(valeurs)
            temperature_saison = (
                float(np.average(valeurs[valides], weights=poids[valides]))
                if valides.any()
                else np.nan
            )
            temperatures.append(temperature_saison)

        sortie["temperature_moyenne_saison_C"] = temperatures
        if sortie["temperature_moyenne_saison_C"].isna().all():
            raise ValueError(
                "Aucune temperature exploitable n'a ete extraite des donnees "
                "ERA5-Land."
            )
        return sortie


def main():
    if not FICHIER_OCCURRENCES.exists():
        raise FileNotFoundError(
            f"Fichier GBIF introuvable : {FICHIER_OCCURRENCES}"
        )
    occurrences = charger_observations()
    requete = creer_requete(occurrences)
    fichier_era5 = obtenir_fichier_era5(requete)
    resultats = extraire_temperatures(fichier_era5, occurrences)

    DOSSIER_ETUDE.mkdir(parents=True, exist_ok=True)
    fichier_observations = (
        DOSSIER_ETUDE / "ciconia_temperature_par_observation.csv"
    )
    fichier_resume = DOSSIER_ETUDE / "ciconia_temperature_par_saison.csv"
    resultats.to_csv(
        fichier_observations,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )
    resume = (
        resultats.groupby(["annee_saison", "saison"], as_index=False)
        .agg(
            observations=("gbifID", "size"),
            cellules_era5_distinctes=("cellule_era5", "nunique"),
            temperature_moyenne_C=("temperature_moyenne_saison_C", "mean"),
            temperature_min_C=("temperature_moyenne_saison_C", "min"),
            temperature_max_C=("temperature_moyenne_saison_C", "max"),
        )
    )
    resume.to_csv(
        fichier_resume,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )
    print(
        f"Occurrences traitees : {len(resultats)} "
        f"({ANNEE_DEBUT}-{ANNEE_DEBUT + NOMBRE_ANNEES - 1})"
    )
    print(f"Valeurs par observation : {fichier_observations}")
    print(f"Resume par saison : {fichier_resume}")
    print(
        "La temperature ERA5-Land est une moyenne mensuelle saisonniere a "
        "environ 9 km de resolution, pas une mesure au pixel Sentinel-2."
    )


if __name__ == "__main__":
    main()
