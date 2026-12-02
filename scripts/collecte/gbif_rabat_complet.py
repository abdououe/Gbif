
import csv
import json
import time
from pathlib import Path

import requests


# ============================================================
# CONFIGURATION
# ============================================================

BASE_URL = "https://api.gbif.org/v1"

# Zone geographique autour de Rabat
MIN_LON = -7.0
MIN_LAT = 33.8
MAX_LON = -6.7
MAX_LAT = 34.1

# Periode de recherche
START_YEAR = 2000
END_YEAR = 2025

# Dossier de sortie
OUTPUT_DIR = Path("data_gbif_maroc")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Nombre de resultats demandes par page
PAGE_SIZE = 300

session = requests.Session()
session.headers.update({
    "User-Agent": "AnimalHabitatResearch/1.0"
})


# ============================================================
# FONCTIONS UTILITAIRES
# ============================================================

def get_json(url, params=None):
    response = session.get(
        url,
        params=params,
        timeout=30
    )
    response.raise_for_status()
    return response.json()


def normalize_rows(data, text_field=None):
    """
    Normalise une reponse GBIF en liste de dictionnaires.
    Gere les listes, les objets pagines, les dictionnaires
    simples et les chaines de caracteres.
    """
    if data is None:
        return []

    if isinstance(data, dict):
        if isinstance(data.get("results"), list):
            data = data["results"]
        else:
            return [data]

    if isinstance(data, str):
        data = [data]

    if not isinstance(data, list):
        return []

    rows = []

    for item in data:
        if isinstance(item, dict):
            rows.append(item)

        elif isinstance(item, str) and text_field:
            rows.append({text_field: item})

    return rows


def save_csv(filename, rows, fieldnames):
    """Enregistre une liste de dictionnaires dans un CSV."""
    filepath = OUTPUT_DIR / filename

    with open(filepath, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
            extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Fichier sauvegarde : {filepath} ({len(rows)} lignes)")


def save_jsonl(filename, rows):
    """Enregistre les objets JSON, un par ligne."""
    filepath = OUTPUT_DIR / filename

    with open(filepath, "w", encoding="utf-8") as file:
        for row in rows:
            file.write(
                json.dumps(row, ensure_ascii=False, default=str) + "\n"
            )

    print(f"Fichier sauvegarde : {filepath} ({len(rows)} lignes)")


def safe_get(url, params=None):
    """Interroge GBIF sans interrompre tout le programme."""
    try:
        result = get_json(url, params=params)
        time.sleep(0.1)
        return result

    except (requests.RequestException, ValueError) as exc:
        print(f"  Erreur API : {url}")
        print(f"  Detail : {exc}")
        return None


def get_text(value):
    """Convertit une valeur en texte exploitable."""
    if value is None:
        return None

    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)

    return str(value)


# ============================================================
# 1. RECUPERATION DES OBSERVATIONS ANIMALES
# ============================================================

def get_occurrences():
    print("\nRecherche des observations GBIF...")

    geometry = (
        f"POLYGON (({MIN_LON} {MIN_LAT}, "
        f"{MAX_LON} {MIN_LAT}, "
        f"{MAX_LON} {MAX_LAT}, "
        f"{MIN_LON} {MAX_LAT}, "
        f"{MIN_LON} {MIN_LAT}))"
    )

    params = {
        "geometry": geometry,
        "eventDate": f"{START_YEAR},{END_YEAR}",
        "kingdomKey": 1,
        "hasCoordinate": "true",
        "hasGeospatialIssue": "false",
        "limit": PAGE_SIZE,
        "offset": 0
    }

    occurrences = []
    total = None

    while True:
        result = safe_get(
            f"{BASE_URL}/occurrence/search",
            params=params
        )

        if not isinstance(result, dict):
            break

        if total is None:
            total = result.get("count", 0)
            print(f"Nombre de resultats annonces : {total}")

        page = result.get("results", [])

        if not isinstance(page, list) or not page:
            break

        occurrences.extend(page)

        print(
            f"Observations traitees : "
            f"{len(occurrences)} / {total}"
        )

        if len(page) < PAGE_SIZE:
            break

        params["offset"] += len(page)

        if total is not None and len(occurrences) >= total:
            break

    # Ne conserver que les enregistrements de taxons animaux
    # avec des coordonnees.
    animal_occurrences = []

    for occurrence in occurrences:
        if not isinstance(occurrence, dict):
            continue

        kingdom = str(occurrence.get("kingdom", "")).lower()

        if kingdom and kingdom != "animalia":
            continue

        if (
            occurrence.get("decimalLatitude") is None
            or occurrence.get("decimalLongitude") is None
        ):
            continue

        animal_occurrences.append(occurrence)

    print(
        f"Observations animales conservees : "
        f"{len(animal_occurrences)}"
    )

    return animal_occurrences


# ============================================================
# 2. PREPARATION DES OBSERVATIONS ET DES IMAGES
# ============================================================

def prepare_occurrences(occurrences):
    occurrence_rows = []
    image_rows = []
    taxon_keys = set()

    for occurrence in occurrences:
        occurrence_id = occurrence.get("key")

        # La cle de l'espece est preferee quand elle existe.
        taxon_key = (
            occurrence.get("speciesKey")
            or occurrence.get("taxonKey")
        )

        if taxon_key is not None:
            taxon_keys.add(taxon_key)

        occurrence_rows.append({
            "gbifID": occurrence_id,
            "taxonKey": taxon_key,
            "scientificName": occurrence.get("scientificName"),
            "kingdom": occurrence.get("kingdom"),
            "phylum": occurrence.get("phylum"),
            "class": occurrence.get("class"),
            "order": occurrence.get("order"),
            "family": occurrence.get("family"),
            "genus": occurrence.get("genus"),
            "species": occurrence.get("species"),
            "decimalLatitude": occurrence.get("decimalLatitude"),
            "decimalLongitude": occurrence.get("decimalLongitude"),
            "eventDate": occurrence.get("eventDate"),
            "year": occurrence.get("year"),
            "month": occurrence.get("month"),
            "day": occurrence.get("day"),
            "basisOfRecord": occurrence.get("basisOfRecord"),
            "occurrenceStatus": occurrence.get("occurrenceStatus"),
            "recordedBy": occurrence.get("recordedBy"),
            "institutionCode": occurrence.get("institutionCode"),
            "collectionCode": occurrence.get("collectionCode"),
            "datasetName": occurrence.get("datasetName"),
            "license": occurrence.get("license"),
            "coordinateUncertaintyInMeters":
                occurrence.get("coordinateUncertaintyInMeters"),
            "stateProvince": occurrence.get("stateProvince"),
            "country": occurrence.get("country"),
            "locality": occurrence.get("locality"),
            "occurrenceRemarks": occurrence.get("occurrenceRemarks"),
            "references": occurrence.get("references")
        })

        # Images et autres medias associes a l'observation
        media = occurrence.get("media") or []

        for item in normalize_rows(media):
            image_rows.append({
                "gbifID": occurrence_id,
                "taxonKey": taxon_key,
                "scientificName": occurrence.get("scientificName"),
                "identifier": item.get("identifier"),
                "type": item.get("type"),
                "format": item.get("format"),
                "title": item.get("title"),
                "description": item.get("description"),
                "creator": item.get("creator"),
                "license": item.get("license"),
                "references": item.get("references")
            })

    return occurrence_rows, image_rows, sorted(taxon_keys)


# ============================================================
# 3. INFORMATIONS DETAILLEES SUR LES ESPECES
# ============================================================

def get_species_information(taxon_keys):
    taxonomy_rows = []
    vernacular_rows = []
    description_rows = []
    media_rows = []
    profile_rows = []

    endpoints = {
        "vernacularNames": "vernacularNames",
        "descriptions": "descriptions",
        "media": "media",
        "speciesProfiles": "speciesProfiles"
    }

    for index, taxon_key in enumerate(taxon_keys, start=1):
        print(
            f"\nEspece {index}/{len(taxon_keys)} "
            f"(taxonKey={taxon_key})"
        )

        # ----------------------------------------------------
        # Taxonomie
        # ----------------------------------------------------

        taxon = safe_get(
            f"{BASE_URL}/species/{taxon_key}"
        )

        if isinstance(taxon, dict):
            taxonomy_rows.append({
                "taxonKey": taxon_key,
                "scientificName": taxon.get("scientificName"),
                "canonicalName": taxon.get("canonicalName"),
                "rank": taxon.get("rank"),
                "taxonomicStatus": taxon.get("taxonomicStatus"),
                "kingdom": taxon.get("kingdom"),
                "phylum": taxon.get("phylum"),
                "class": taxon.get("class"),
                "order": taxon.get("order"),
                "family": taxon.get("family"),
                "genus": taxon.get("genus"),
                "species": taxon.get("species"),
                "authorship": taxon.get("authorship"),
                "acceptedKey": taxon.get("acceptedKey"),
                "parentKey": taxon.get("parentKey"),
                "numDescendants": taxon.get("numDescendants"),
                "vernacularName": taxon.get("vernacularName")
            })

        # ----------------------------------------------------
        # Noms communs
        # ----------------------------------------------------

        data = safe_get(
            f"{BASE_URL}/species/{taxon_key}/"
            f"{endpoints['vernacularNames']}"
        )

        for row in normalize_rows(data, text_field="vernacularName"):
            vernacular_rows.append({
                "taxonKey": taxon_key,
                "vernacularName": row.get("vernacularName"),
                "language": row.get("language"),
                "source": row.get("source"),
                "country": row.get("country")
            })

        # ----------------------------------------------------
        # Descriptions textuelles
        # ----------------------------------------------------

        data = safe_get(
            f"{BASE_URL}/species/{taxon_key}/"
            f"{endpoints['descriptions']}"
        )

        for row in normalize_rows(data, text_field="description"):
            description_rows.append({
                "taxonKey": taxon_key,
                "description": get_text(row.get("description")),
                "type": row.get("type"),
                "language": row.get("language"),
                "source": row.get("source")
            })

        # ----------------------------------------------------
        # Medias associes au taxon
        # ----------------------------------------------------

        data = safe_get(
            f"{BASE_URL}/species/{taxon_key}/"
            f"{endpoints['media']}"
        )

        for row in normalize_rows(data, text_field="identifier"):
            media_rows.append({
                "taxonKey": taxon_key,
                "identifier": row.get("identifier"),
                "type": row.get("type"),
                "format": row.get("format"),
                "title": row.get("title"),
                "description": row.get("description"),
                "creator": row.get("creator"),
                "license": row.get("license"),
                "references": row.get("references")
            })

        # ----------------------------------------------------
        # Profils de l'espece
        # ----------------------------------------------------

        data = safe_get(
            f"{BASE_URL}/species/{taxon_key}/"
            f"{endpoints['speciesProfiles']}"
        )

        for row in normalize_rows(data, text_field="description"):
            profile_rows.append({
                "taxonKey": taxon_key,
                "description": get_text(row.get("description")),
                "type": row.get("type"),
                "language": row.get("language"),
                "source": row.get("source"),
                "format": row.get("format")
            })

    return (
        taxonomy_rows,
        vernacular_rows,
        description_rows,
        media_rows,
        profile_rows
    )


# ============================================================
# 4. PROGRAMME PRINCIPAL
# ============================================================

def main():
    occurrences = get_occurrences()

    if not occurrences:
        print(
            "\nAucune observation trouvee pour cette zone "
            "et cette periode."
        )
        print(
            "Verifie les dates, les coordonnees et les filtres."
        )
        return

    # Preparations des donnees
    occurrence_rows, image_rows, taxon_keys = (
        prepare_occurrences(occurrences)
    )

    print(f"\nObservations sauvegardees : {len(occurrence_rows)}")
    print(f"Images referencees : {len(image_rows)}")
    print(f"Taxons a documenter : {len(taxon_keys)}")

    # Sauvegarde des observations
    save_csv(
        "occurrences.csv",
        occurrence_rows,
        [
            "gbifID", "taxonKey", "scientificName",
            "kingdom", "phylum", "class", "order",
            "family", "genus", "species",
            "decimalLatitude", "decimalLongitude",
            "eventDate", "year", "month", "day",
            "basisOfRecord", "occurrenceStatus",
            "recordedBy", "institutionCode",
            "collectionCode", "datasetName", "license",
            "coordinateUncertaintyInMeters",
            "stateProvince", "country", "locality",
            "occurrenceRemarks", "references"
        ]
    )

    save_jsonl(
        "occurrences_raw.jsonl",
        occurrences
    )

    save_csv(
        "observation_images.csv",
        image_rows,
        [
            "gbifID", "taxonKey", "scientificName",
            "identifier", "type", "format", "title",
            "description", "creator", "license", "references"
        ]
    )

    # Informations detaillees des taxons
    (
        taxonomy_rows,
        vernacular_rows,
        description_rows,
        media_rows,
        profile_rows
    ) = get_species_information(taxon_keys)

    save_csv(
        "species_taxonomy.csv",
        taxonomy_rows,
        [
            "taxonKey", "scientificName", "canonicalName",
            "rank", "taxonomicStatus", "kingdom", "phylum",
            "class", "order", "family", "genus", "species",
            "authorship", "acceptedKey", "parentKey",
            "numDescendants", "vernacularName"
        ]
    )

    save_csv(
        "species_vernacular_names.csv",
        vernacular_rows,
        [
            "taxonKey", "vernacularName",
            "language", "source", "country"
        ]
    )

    save_csv(
        "species_descriptions.csv",
        description_rows,
        [
            "taxonKey", "description",
            "type", "language", "source"
        ]
    )

    save_csv(
        "species_media.csv",
        media_rows,
        [
            "taxonKey", "identifier", "type", "format",
            "title", "description", "creator",
            "license", "references"
        ]
    )

    save_csv(
        "species_profiles.csv",
        profile_rows,
        [
            "taxonKey", "description", "type",
            "language", "source", "format"
        ]
    )

    print("\n" + "=" * 55)
    print("RECUPERATION TERMINEE")
    print("=" * 55)
    print(f"Dossier des resultats : {OUTPUT_DIR.resolve()}")
    print(f"Observations : {len(occurrence_rows)}")
    print(f"Taxons identifies : {len(taxon_keys)}")
    print(f"Images d'observations : {len(image_rows)}")
    print(f"Descriptions : {len(description_rows)}")
    print(f"Medias des taxons : {len(media_rows)}")
    print(f"Profils : {len(profile_rows)}")


if __name__ == "__main__":
    main()
