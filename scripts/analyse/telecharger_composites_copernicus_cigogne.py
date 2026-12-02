import argparse
import math
import os
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer
from rasterio.io import MemoryFile
from rasterio.mask import mask as raster_mask
from rasterio.transform import from_bounds
from sentinelhub import (
    BBox,
    CRS,
    DataCollection,
    MimeType,
    MosaickingOrder,
    SHConfig,
    SentinelHubRequest,
)
from shapely.geometry import mapping, shape
from shapely.ops import transform


RACINE_PROJET = Path(__file__).resolve().parents[2]
DOSSIER_ETUDE = RACINE_PROJET / "data" / "etude_ciconia"
FICHIER_ZONES = DOSSIER_ETUDE / "ciconia_zones_tampon_1km.geojson"
FICHIER_SORTIE = DOSSIER_ETUDE / "ciconia_sentinel2_par_observation.csv"
FICHIER_RESUME = DOSSIER_ETUDE / "ciconia_sentinel2_par_saison.csv"

ANNEE_DEBUT = 2018
NOMBRE_ANNEES = 6
RESOLUTION_METRES = 100
INCERTITUDE_MAX_METRES = 1000
COUVERTURE_NUAGEUSE_MAX = 80
CRS_METRIQUE = 32629
TAXON_KEY = "2481912"
RAYON_ATTENDU_METRES = 1000

BANDES_SENTINEL2 = [
    "B01",
    "B02",
    "B03",
    "B04",
    "B05",
    "B06",
    "B07",
    "B08",
    "B8A",
    "B09",
    "B11",
    "B12",
]
INDICES = ["NDVI", "NDWI"]
NOMS_CANAUX = BANDES_SENTINEL2 + INDICES + ["clear_mask"]
NODATA = -9999.0

EVALSCRIPT = """
//VERSION=3

const bands = [
  "B01", "B02", "B03", "B04", "B05", "B06",
  "B07", "B08", "B8A", "B09", "B11", "B12"
];
const rejectedScl = [0, 1, 3, 7, 8, 9, 10, 11];

function setup() {
  return {
    input: [
      {
        bands: bands.concat(["SCL", "dataMask"]),
        units: Array(bands.length).fill("REFLECTANCE").concat(["DN", "DN"])
      }
    ],
    output: { bands: 15, sampleType: "FLOAT32", nodataValue: -9999 },
    mosaicking: "ORBIT"
  };
}

function median(values) {
  values.sort((a, b) => a - b);
  const middle = Math.floor(values.length / 2);
  return values.length % 2
    ? values[middle]
    : (values[middle - 1] + values[middle]) / 2;
}

function evaluatePixel(samples) {
  const clearSamples = samples.filter(sample =>
    sample.dataMask === 1 &&
    !rejectedScl.includes(sample.SCL)
  );

  if (clearSamples.length === 0) {
    return Array(14).fill(-9999).concat([0]);
  }

  const output = bands.map(band =>
    median(clearSamples.map(sample => sample[band]))
  );
  const ndvi = clearSamples
    .map(sample => {
      const denominator = sample.B08 + sample.B04;
      return Math.abs(denominator) > 1e-8
        ? (sample.B08 - sample.B04) / denominator
        : NaN;
    })
    .filter(Number.isFinite);
  const ndwi = clearSamples
    .map(sample => {
      const denominator = sample.B03 + sample.B08;
      return Math.abs(denominator) > 1e-8
        ? (sample.B03 - sample.B08) / denominator
        : NaN;
    })
    .filter(Number.isFinite);

  output.push(ndvi.length ? median(ndvi) : -9999);
  output.push(ndwi.length ? median(ndwi) : -9999);
  output.push(1);
  return output;
}
"""


def charger_zones():
    if not FICHIER_ZONES.exists():
        raise FileNotFoundError(
            f"GeoJSON des tampons introuvable : {FICHIER_ZONES}. "
            "Lance d'abord creer_zones_observations_cigogne.py."
        )

    import json

    with FICHIER_ZONES.open(encoding="utf-8") as entree:
        collection = json.load(entree)
    transformateur = Transformer.from_crs(
        "EPSG:4326", f"EPSG:{CRS_METRIQUE}", always_xy=True
    ).transform
    observations = []
    for feature in collection.get("features", []):
        proprietes = feature.get("properties", {})
        if str(proprietes.get("taxonKey", "")) != TAXON_KEY:
            continue
        annee = proprietes.get("annee_saison")
        saison = str(proprietes.get("saison", "")).lower()
        if annee is None or saison not in {
            "hiver",
            "printemps",
            "ete",
            "automne",
        }:
            continue
        annee = int(annee)
        if not ANNEE_DEBUT <= annee < ANNEE_DEBUT + NOMBRE_ANNEES:
            continue
        rayon = float(proprietes.get("buffer_radius_m", 0))
        if not math.isclose(rayon, RAYON_ATTENDU_METRES, abs_tol=1):
            raise ValueError(
                f"Le tampon {proprietes.get('gbifID')} a un rayon de "
                f"{rayon} m au lieu de {RAYON_ATTENDU_METRES} m."
            )
        geom = transform(transformateur, shape(feature["geometry"]))
        observations.append(
            {
                "gbifID": str(proprietes.get("gbifID", "")),
                "year": proprietes.get("year"),
                "month": proprietes.get("month"),
                "eventDate": proprietes.get("eventDate"),
                "saison": saison,
                "annee_saison": annee,
                "latitude": proprietes.get("observation_latitude"),
                "longitude": proprietes.get("observation_longitude"),
                "coordinate_uncertainty_m": proprietes.get(
                    "coordinate_uncertainty_m"
                ),
                "geometry": geom,
            }
        )
    if not observations:
        raise ValueError(
            "Aucun tampon date de Ciconia ciconia n'a ete trouve pour "
            f"{ANNEE_DEBUT}-{ANNEE_DEBUT + NOMBRE_ANNEES - 1}."
        )
    return observations


def intervalle_saison(annee, saison):
    debut = {
        "hiver": date(annee - 1, 12, 1),
        "printemps": date(annee, 3, 1),
        "ete": date(annee, 6, 1),
        "automne": date(annee, 9, 1),
    }[saison]
    fin = {
        "hiver": date(annee, 3, 1),
        "printemps": date(annee, 6, 1),
        "ete": date(annee, 9, 1),
        "automne": date(annee, 12, 1),
    }[saison]
    return (
        f"{debut.isoformat()}T00:00:00Z",
        f"{fin.isoformat()}T00:00:00Z",
    )


def creer_grille(observations):
    minx = min(obs["geometry"].bounds[0] for obs in observations)
    miny = min(obs["geometry"].bounds[1] for obs in observations)
    maxx = max(obs["geometry"].bounds[2] for obs in observations)
    maxy = max(obs["geometry"].bounds[3] for obs in observations)
    resolution = RESOLUTION_METRES
    minx = math.floor(minx / resolution) * resolution
    miny = math.floor(miny / resolution) * resolution
    maxx = math.ceil(maxx / resolution) * resolution
    maxy = math.ceil(maxy / resolution) * resolution
    width = int(round((maxx - minx) / resolution))
    height = int(round((maxy - miny) / resolution))
    return (minx, miny, maxx, maxy), (width, height)


def creer_configuration():
    client_id = os.environ.get("CDSE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("CDSE_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise RuntimeError(
            "Identifiants OAuth Copernicus Data Space absents. Dans PowerShell, "
            "definis CDSE_CLIENT_ID et CDSE_CLIENT_SECRET avant de lancer "
            "le script. La cle API du Climate Data Store (.cdsapirc) n'est "
            "pas utilisable pour Sentinel-2."
        )

    config = SHConfig()
    config.sh_client_id = client_id
    config.sh_client_secret = client_secret
    config.sh_base_url = "https://sh.dataspace.copernicus.eu"
    config.sh_token_url = (
        "https://identity.dataspace.copernicus.eu/"
        "auth/realms/CDSE/protocol/openid-connect/token"
    )
    return config


def creer_composite(
    config,
    data_collection,
    groupe,
    bbox_projete,
    taille,
):
    annee = int(groupe[0]["annee_saison"])
    saison = str(groupe[0]["saison"])
    debut, fin = intervalle_saison(annee, saison)
    bbox = BBox(bbox=bbox_projete, crs=CRS(CRS_METRIQUE))
    requete = SentinelHubRequest(
        evalscript=EVALSCRIPT,
        input_data=[
            SentinelHubRequest.input_data(
                data_collection=data_collection,
                time_interval=(debut, fin),
                maxcc=COUVERTURE_NUAGEUSE_MAX / 100,
                mosaicking_order=MosaickingOrder.LEAST_CC,
            )
        ],
        responses=[
            SentinelHubRequest.output_response("default", MimeType.TIFF)
        ],
        bbox=bbox,
        size=taille,
        config=config,
    )
    reponses = requete.get_data(save_data=False)
    if len(reponses) != 1:
        raise RuntimeError(
            f"Le service Copernicus a retourne {len(reponses)} reponses "
            f"pour {saison} {annee}; une seule etait attendue."
        )
    image = np.asarray(reponses[0], dtype=np.float32)
    if image.ndim != 3 or image.shape[-1] != len(NOMS_CANAUX):
        raise ValueError(
            f"Image inattendue pour {saison} {annee}: forme {image.shape}; "
            f"{len(NOMS_CANAUX)} bandes etaient attendues."
        )
    return image


def statistiques_tampon(image, transform_raster, observation):
    geometrie = observation["geometry"]
    with MemoryFile() as memoire:
        with memoire.open(
            driver="GTiff",
            height=image.shape[0],
            width=image.shape[1],
            count=image.shape[2],
            dtype="float32",
            crs=f"EPSG:{CRS_METRIQUE}",
            transform=transform_raster,
            nodata=NODATA,
        ) as raster:
            raster.write(np.moveaxis(image, -1, 0))
            valeurs, _ = raster_mask(
                raster,
                [mapping(geometrie)],
                crop=True,
                filled=False,
                indexes=list(range(1, image.shape[2] + 1)),
                all_touched=False,
            )

    masque_exterieur = np.ma.getmaskarray(valeurs[-1])
    dans_tampon = ~masque_exterieur
    pixels_tampon = int(dans_tampon.sum())
    masque_clair = np.asarray(valeurs[-1].filled(0)) == 1
    pixels_clairs = int((dans_tampon & masque_clair).sum())

    resultat = {
        "gbifID": observation["gbifID"],
        "year": observation["year"],
        "month": observation["month"],
        "eventDate": observation["eventDate"],
        "saison": observation["saison"],
        "annee_saison": observation["annee_saison"],
        "observation_latitude": observation["latitude"],
        "observation_longitude": observation["longitude"],
        "coordinate_uncertainty_m": observation[
            "coordinate_uncertainty_m"
        ],
        "incertitude_inconnue": pd.isna(
            observation["coordinate_uncertainty_m"]
        ),
        "incertitude_superieure_au_rayon": (
            float(observation["coordinate_uncertainty_m"])
            > INCERTITUDE_MAX_METRES
            if pd.notna(observation["coordinate_uncertainty_m"])
            else False
        ),
        "buffer_radius_m": RAYON_ATTENDU_METRES,
        "resolution_m": RESOLUTION_METRES,
        "pixels_dans_tampon": pixels_tampon,
        "pixels_sans_nuage": pixels_clairs,
        "pourcentage_pixels_sans_nuage": (
            pixels_clairs / pixels_tampon * 100 if pixels_tampon else np.nan
        ),
    }
    for index, nom_canal in enumerate(NOMS_CANAUX[:-1]):
        bande = valeurs[index]
        echantillon = np.asarray(bande.compressed(), dtype=np.float32)
        echantillon = echantillon[
            np.isfinite(echantillon) & (echantillon != NODATA)
        ]
        if nom_canal == "clear_mask":
            continue
        if pixels_clairs == 0 or echantillon.size == 0:
            resultat[f"{nom_canal}_mean"] = np.nan
            resultat[f"{nom_canal}_median"] = np.nan
        else:
            resultat[f"{nom_canal}_mean"] = float(echantillon.mean())
            resultat[f"{nom_canal}_median"] = float(
                np.median(echantillon)
            )
    return resultat


def calculer_resume(resultats):
    colonnes_valeurs = [
        f"{nom}_{stat}"
        for nom in BANDES_SENTINEL2 + INDICES
        for stat in ("mean", "median")
    ]
    aggregations = {
        "observations": ("gbifID", "size"),
        "pourcentage_pixels_sans_nuage_moyen": (
            "pourcentage_pixels_sans_nuage",
            "mean",
        ),
    }
    aggregations.update(
        {
            f"{colonne}_moyenne_observations": (colonne, "mean")
            for colonne in colonnes_valeurs
        }
    )
    return (
        resultats.groupby(["annee_saison", "saison"], as_index=False)
        .agg(**aggregations)
        .sort_values(["annee_saison", "saison"])
    )


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Telecharge des composites Sentinel-2 saisonniers et extrait les "
            "bandes/indices dans les tampons GBIF de 1 km."
        )
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Affiche les saisons et la taille prevues sans appeler Copernicus.",
    )
    arguments = parser.parse_args()

    observations = charger_zones()
    groupes = defaultdict(list)
    for observation in observations:
        groupes[
            (observation["annee_saison"], observation["saison"])
        ].append(observation)
    bbox_projete, taille = creer_grille(observations)

    if arguments.preview:
        print(f"Observations dans la periode : {len(observations)}")
        print(f"Composites saisonniers necessaires : {len(groupes)}")
        print(f"Resolution de sortie : {RESOLUTION_METRES} m")
        print(f"Dimensions par composite : {taille[0]} x {taille[1]} pixels")
        print(
            f"Surface emprise : {taille[0] * taille[1] * RESOLUTION_METRES**2 / 1e6:.1f} km2"
        )
        for annee, saison in sorted(groupes):
            debut, fin = intervalle_saison(annee, saison)
            print(
                f"{annee} {saison}: {len(groupes[(annee, saison)])} "
                f"observations; images entre {debut[:10]} et "
                f"{(pd.Timestamp(fin) - pd.Timedelta(days=1)).date()}"
            )
        print("Aucun identifiant Copernicus n'a ete utilise.")
        return

    config = creer_configuration()
    collection_cdse = DataCollection.define(
        "SENTINEL2_L2A_COPERNICUS_DATA_SPACE",
        api_id=DataCollection.SENTINEL2_L2A.api_id,
        catalog_id=DataCollection.SENTINEL2_L2A.catalog_id,
        service_url=config.sh_base_url,
        bands=DataCollection.SENTINEL2_L2A.bands,
        metabands=DataCollection.SENTINEL2_L2A.metabands,
        has_cloud_coverage=DataCollection.SENTINEL2_L2A.has_cloud_coverage,
    )
    xmin, ymin, xmax, ymax = bbox_projete
    transform_raster = from_bounds(
        xmin,
        ymin,
        xmax,
        ymax,
        taille[0],
        taille[1],
    )
    resultats = []
    total_groupes = len(groupes)
    for numero, cle in enumerate(sorted(groupes), start=1):
        annee, saison = cle
        groupe = groupes[cle]
        print(
            f"[{numero}/{total_groupes}] Composite Sentinel-2 "
            f"{saison} {annee} ({len(groupe)} observations)"
        )
        image = creer_composite(
            config,
            collection_cdse,
            groupe,
            bbox_projete,
            taille,
        )
        debut, fin = intervalle_saison(int(annee), str(saison))
        pixels_valides = int(np.count_nonzero(image[:, :, -1] == 1))
        if pixels_valides == 0:
            raise RuntimeError(
                f"Aucun pixel sans nuage exploitable pour {saison} {annee}. "
                "Elargis la periode de composite ou augmente "
                "COUVERTURE_NUAGEUSE_MAX."
            )
        for observation in groupe:
                statistiques = statistiques_tampon(
                    image, transform_raster, observation
            )
                statistiques["periode_composite_debut_utc"] = debut
                statistiques["periode_composite_fin_utc_exclusive"] = fin
                statistiques["couverture_nuageuse_max_produits_pct"] = (
                    COUVERTURE_NUAGEUSE_MAX
                )
                resultats.append(statistiques)
        print(
            f"  Pixels sans nuage dans l'emprise : {pixels_valides} / "
            f"{image.shape[0] * image.shape[1]}"
        )
        del image

    tableau = pd.DataFrame(resultats).sort_values(
        ["annee_saison", "saison", "gbifID"]
    )
    if tableau.empty:
        raise RuntimeError("Aucune statistique Sentinel-2 n'a ete produite.")
    resume = calculer_resume(tableau)
    DOSSIER_ETUDE.mkdir(parents=True, exist_ok=True)
    tableau.to_csv(
        FICHIER_SORTIE,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )
    resume.to_csv(
        FICHIER_RESUME,
        index=False,
        sep=";",
        encoding="utf-8-sig",
    )
    print(f"Observations traitees : {len(tableau)}")
    print(f"Statistiques par observation : {FICHIER_SORTIE}")
    print(f"Resume par saison : {FICHIER_RESUME}")
    print(
        "Les composites raster n'ont pas ete enregistres sur le disque; "
        "seules les statistiques par tampon sont conservees."
    )


if __name__ == "__main__":
    main()
