from pathlib import Path

import os

import pandas as pd
import requests


# ============================================================
# 1. CONFIGURATION
# ============================================================

CLIENT_ID = os.environ.get("CDSE_CLIENT_ID", "").strip()
CLIENT_SECRET = os.environ.get("CDSE_CLIENT_SECRET", "").strip()

if not CLIENT_ID or not CLIENT_SECRET:
    raise RuntimeError("Definis CDSE_CLIENT_ID et CDSE_CLIENT_SECRET avant de lancer ce script.")

TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/"
    "auth/realms/CDSE/protocol/openid-connect/token"
)

PROCESS_URL = (
    "https://sh.dataspace.copernicus.eu/"
    "process/v1"
)


# ============================================================
# 2. ZONE RABAT - SALE
# ============================================================

bbox = [
    -7.0,
    33.8,
    -6.7,
    34.1
]


# ============================================================
# 3. PERIODE
# ============================================================

start_date = "2025-01-01"
end_date = "2025-01-31"

MAX_CLOUD = 20.0


# ============================================================
# 4. DOSSIERS
# ============================================================

base_dir = Path("data/rabat_sale")

image_dir = base_dir / "images"

image_dir.mkdir(
    parents=True,
    exist_ok=True
)


# ============================================================
# 5. OBTENIR LE TOKEN
# ============================================================

print("=" * 60)
print("AUTHENTIFICATION COPERNICUS")
print("=" * 60)

token_response = requests.post(

    TOKEN_URL,

    data={
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET
    }

)


if token_response.status_code != 200:

    print("ERREUR AUTHENTIFICATION")

    print(
        token_response.text
    )

    exit()


access_token = token_response.json()["access_token"]

print("Authentification OK")
print()


# ============================================================
# 6. RECHERCHE DU CATALOGUE
# ============================================================

from sentinelhub import (
    SHConfig,
    BBox,
    CRS,
    DataCollection,
    SentinelHubCatalog
)


config = SHConfig()

config.sh_client_id = CLIENT_ID
config.sh_client_secret = CLIENT_SECRET

config.sh_base_url = (
    "https://sh.dataspace.copernicus.eu"
)

config.sh_token_url = TOKEN_URL


bbox_object = BBox(
    bbox=bbox,
    crs=CRS.WGS84
)


catalog = SentinelHubCatalog(
    config=config
)


print("=" * 60)
print("RECHERCHE DES IMAGES SENTINEL-2")
print("=" * 60)

print("Zone :", bbox)

print(
    "Periode :",
    start_date,
    "->",
    end_date
)

print(
    "Nuages maximum :",
    MAX_CLOUD,
    "%"
)

print()


search_iterator = catalog.search(

    DataCollection.SENTINEL2_L2A,

    bbox=bbox_object,

    time=(
        start_date,
        end_date
    ),

    filter=f"eo:cloud_cover <= {MAX_CLOUD}",

    fields={
        "include": [
            "id",
            "properties.datetime",
            "properties.eo:cloud_cover"
        ],
        "exclude": []
    }

)


results = list(
    search_iterator
)


print(
    "Nombre de produits trouves :",
    len(results)
)

print()


# ============================================================
# 7. RECUPERATION DES ACQUISITIONS
# ============================================================

acquisitions = []


for item in results:

    properties = item["properties"]

    acquisitions.append(

        {
            "id": item["id"],

            "datetime": properties.get(
                "datetime"
            ),

            "cloud_cover": properties.get(
                "eo:cloud_cover"
            )
        }

    )


df = pd.DataFrame(
    acquisitions
)


if df.empty:

    print(
        "Aucune image trouvee."
    )

    exit()


# ============================================================
# 8. DATES
# ============================================================

df["date"] = pd.to_datetime(
    df["datetime"]
).dt.date


dates = sorted(
    df["date"].unique()
)


print(
    "Nombre de dates disponibles :",
    len(dates)
)

print()


print("Acquisitions trouvees :")
print()


for _, row in df.iterrows():

    print(

        row["datetime"],
        "| Nuages :",
        row["cloud_cover"],
        "|",
        row["id"]

    )


print()


# ============================================================
# 9. SAUVEGARDER LE CATALOGUE
# ============================================================

catalog_path = (
    base_dir /
    "acquisitions.csv"
)


df.to_csv(
    catalog_path,
    index=False
)


print(
    "Catalogue sauvegarde dans :",
    catalog_path
)

print()


# ============================================================
# 10. EVALSCRIPT
# ============================================================

# Test avec 3 bandes seulement :
# B02 = Bleu
# B03 = Vert
# B04 = Rouge

# ============================================================
# 10. EVALSCRIPT
# ============================================================
evalscript = """
//VERSION=3

function setup() {

    return {

        input: [
            {
                bands: [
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
                    "B12"
                ],
                units: "REFLECTANCE"
            }
        ],

        output: {
            bands: 12,
            sampleType: "FLOAT32"
        }

    };

}


function evaluatePixel(sample) {

    return [
        sample.B01,
        sample.B02,
        sample.B03,
        sample.B04,
        sample.B05,
        sample.B06,
        sample.B07,
        sample.B08,
        sample.B8A,
        sample.B09,
        sample.B11,
        sample.B12
    ];

}
"""


# ============================================================
# 11. TELECHARGEMENT
# ============================================================

for i, date in enumerate(dates):

    date_str = str(date)

    print("=" * 60)

    print(
        f"[{i + 1}/{len(dates)}] "
        f"Telechargement : {date_str}"
    )

    print("=" * 60)


    output_folder = (
        image_dir /
        date_str
    )


    output_folder.mkdir(
        parents=True,
        exist_ok=True
    )


    # --------------------------------------------------------
    # REQUETE PROCESS API
    # --------------------------------------------------------

    request_body = {

        "input": {

            "bounds": {

                "properties": {

                    "crs":
                    "http://www.opengis.net/def/crs/OGC/1.3/CRS84"

                },

                "bbox": bbox

            },

            "data": [

                {

                    "type":
                    "sentinel-2-l2a",

                    "dataFilter": {

                        "timeRange": {

                            "from": (
                                f"{date_str}"
                                "T00:00:00Z"
                            ),

                            "to": (
                                f"{date_str}"
                                "T23:59:59Z"
                            )

                        }

                    }

                }

            ]

        },


        "output": {

            "width": 1352,

            "height": 1693,

            "responses": [

                {

                    "identifier":
                    "default",

                    "format": {

                        "type":
                        "image/tiff"

                    }

                }

            ]

        },


        "evalscript":
        evalscript

    }


    # --------------------------------------------------------
    # HEADERS
    # --------------------------------------------------------

    headers = {

        "Authorization":
        f"Bearer {access_token}",

        "Content-Type":
        "application/json"

    }


    # --------------------------------------------------------
    # VERIFICATION
    # --------------------------------------------------------

    print(
        "URL :",
        PROCESS_URL
    )

    print(
        "Dataset :",
        request_body[
            "input"
        ][
            "data"
        ][0][
            "type"
        ]
    )


    # --------------------------------------------------------
    # APPEL API
    # --------------------------------------------------------

    try:

        response = requests.post(

            PROCESS_URL,

            headers=headers,

            json=request_body,

            timeout=300

        )


        print(
            "HTTP :",
            response.status_code
        )


        if response.status_code != 200:

            print(
                "ERREUR API :"
            )

            print(
                response.text
            )

            continue


        # ----------------------------------------------------
        # SAUVEGARDE
        # ----------------------------------------------------

        output_file = (

            output_folder /
            "sentinel2_14bands.tiff"

        )


        with open(

            output_file,
            "wb"

        ) as f:

            f.write(
                response.content
            )


        print()

        print(
            "OK :",
            date_str
        )

        print(
            "Fichier :",
            output_file
        )

        print(
            "Taille :",
            round(
                len(response.content)
                / 1024
                / 1024,
                2
            ),
            "MB"
        )


    except Exception as e:

        print()

        print(
            "ERREUR :",
            date_str
        )

        print(e)


# ============================================================
# 12. FIN
# ============================================================

print()

print("=" * 60)

print(
    "TELECHARGEMENT TERMINE"
)

print("=" * 60)