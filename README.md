# Modelisation des habitats des especes au Maroc

## Objectif

Construire, a terme, des cartes de suitability d'habitat pour des especes au Maroc a partir des occurrences GBIF et de variables environnementales (climat, occupation du sol, vegetation et autres variables pertinentes). Spark pourra servir au traitement distribue lorsque le volume le justifie; l'apprentissage automatique vient apres la constitution d'un jeu d'apprentissage fiable.

## Organisation actuelle

```text
Animal/
|-- README.md
|-- scripts/
|   |-- collecte/
|   |-- preparation/
|   |-- analyse/
|   |-- exploration/
|   `-- experiences/
|-- data_gbif_maroc/       # occurrences et donnees taxonomiques/descriptives
|-- data_gbif_rabat/       # autre extraction GBIF, a comparer/dedoublonner
`-- data/rabat_sale/       # acquisitions Copernicus: CSV et images raster
```

Les donnees restent a la racine pour conserver les chemins actuellement inscrits dans les scripts. Lance les commandes depuis le dossier `Animal`, par exemple:

```powershell
python scripts/collecte/gbif_rabat_complet.py
python scripts/collecte/download_rabat_sale.py.py
```

Les noms de scripts sont conserves tels quels; aucun code n'a ete modifie.

## Comparer les especes candidates

Pour comparer la couverture spatiale et temporelle de *Cyanistes teneriffae*,
*Ciconia ciconia* et *Plegadis falcinellus* a partir de
`data_gbif_maroc/occurrences.csv`, lancer depuis le dossier `Animal`:

```powershell
.\.venv\Scripts\python.exe scripts\analyse\comparer_especes_cibles.py
```

Le script ecrit dans `data_gbif_maroc/` un tableau de comparaison, le nombre
d'observations par annee, une carte des occurrences et un graphique annuel. La
couverture spatiale est estimee par le nombre de mailles de 50 km et d'unites
administratives distinctes dans les donnees. Le score indicatif combine a poids
egal le nombre d'observations georeferencees, les mailles, les unites
administratives et les annees actives dans la periode commune. Il sert a la
preselction seulement : il ne corrige pas les biais d'effort d'observation et ne
mesure pas la qualite d'un futur modele d'habitat.

## Temperature saisonniere pour la cigogne blanche

Les bandes Sentinel-2 ne mesurent pas directement la temperature de l'air.
Pour cette variable, le script utilise ERA5-Land mensuel (temperature a 2 m),
dont les donnees du CDS sont sur une grille d'environ 0,1 degre. Il calcule une
moyenne saisonniere ponderee par le nombre de jours des trois mois, puis
associe cette temperature a chaque occurrence datee de *Ciconia ciconia*.

Par defaut, il traite six annees de saison, de 2018 a 2023. L'hiver est nomme
par son annee janvier-fevrier : l'hiver 2018 comprend decembre 2017, janvier
2018 et fevrier 2018. Le script recupere donc aussi les donnees mensuelles de
2017 pour calculer le premier hiver.

Avant le premier lancement, installer les dependances:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-temperature.txt
```

Il faut egalement un compte CDS, accepter les conditions du jeu de donnees
ERA5-Land monthly means et configurer la cle API CDS dans
`%USERPROFILE%\.cdsapirc` (ne pas mettre cette cle dans le code). Puis lancer
depuis le dossier `Animal`:

```powershell
.\.venv\Scripts\python.exe scripts\analyse\temperature_saisonniere_cigogne.py
```

Si `data/rabat_sale/data_stream-moda.nc` existe, le script l'utilise en priorite
et ne fait pas de requete au CDS. Pour la temperature saisonniere, `moda`
(monthly averaged reanalysis) est le bon fichier. `data_stream-mnth.nc`
correspond a la moyenne mensuelle par heure de la journee; avec `00:00`, il
represente uniquement le creneau de minuit et ne doit pas remplacer `moda`.

Les resultats de l'etude sont ecrits dans `data/etude_ciconia/`, separes des
donnees GBIF utilisees pour comparer et choisir l'espece:
`ciconia_temperature_par_observation.csv` contient une valeur saisonniere par
occurrence et `ciconia_temperature_par_saison.csv` contient le resume par saison
et annee. Le fichier ERA5-Land telecharge est conserve dans
`data_gbif_maroc/era5_temperature/` et reutilise si la requete est identique.
La valeur est celle de la cellule ERA5 la plus proche (environ 9 km); des
observations voisines peuvent donc partager la meme valeur. Elle represente le
contexte climatique regional, pas la temperature precise au lieu d'observation.

## Zones de 1 km autour des observations de cigogne

Pour preparer l'inspection de l'ecosysteme local, creer un tampon de 1 km de
rayon autour de chaque occurrence georeferencee de *Ciconia ciconia* au Maroc:

```powershell
.\.venv\Scripts\python.exe scripts\analyse\creer_zones_observations_cigogne.py
```

Le script produit dans `data/etude_ciconia/` un CSV avec les attributs GBIF et
un GeoJSON WGS84 contenant
les polygones, importable dans QGIS. Il conserve les observations individuellement,
meme lorsque plusieurs occurrences partagent les memes coordonnees. Le GeoJSON
permet de superposer les zones aux images, mais ne calcule pas encore les
statistiques des bandes.

Les scenes Sentinel-2 actuellement presentes sont datees de janvier 2025; elles
ne sont donc pas associees aux observations d'autres saisons ou annees. Pour
entrainer le modele, utiliser plutot un composite par saison et par annee
d'observation. Cela signifie quatre saisons (hiver, printemps, ete, automne),
donc jusqu'a 24 composites pour 2018-2023, et non trois images par an. L'hiver
doit couvrir decembre de l'annee precedente et janvier-fevrier de l'annee
nommee. Pour limiter le stockage, masquer les nuages, calculer un composite
median sur les images de chaque saison, puis extraire les statistiques des
bandes et indices dans chaque tampon; conserver les tables de resultats et ne
garder les rasters que si necessaire. L'ete 2020 ne comporte pas d'observation
dans le jeu GBIF date, donc ce composite n'est pas necessaire pour l'extraction
par observation.

Le rayon de 1 km est aussi a interpreter avec prudence lorsque l'incertitude
GBIF des coordonnees est inconnue ou superieure a cette distance.

## Extraire Sentinel-2 dans les tampons

Pour demander a Copernicus Data Space des composites Sentinel-2 L2A et calculer
les statistiques dans les tampons de 1 km, lancer d'abord une previsualisation:

```powershell
.\.venv\Scripts\python.exe scripts\analyse\telecharger_composites_copernicus_cigogne.py --preview
```

Le script traite uniquement les couples annee-saison qui ont des observations
datees entre 2018 et 2023; il y en a 23 dans les donnees actuelles. Il forme un
composite median par pixel sur les images de la saison, retire les pixels
nuageux/incertains avec la couche SCL et produit les statistiques des 12 bandes
Sentinel-2 L2A disponibles dans le traitement (B01-B09 sauf B10, puis B8A,
B11 et B12), ainsi que NDVI et NDWI. Les bandes sont ramenees a une grille de
100 m pour limiter le transfert; ce choix convient a une synthese dans un
rayon de 1 km, mais ne conserve pas les details a 10 m. Les images composites
sont traitees en memoire et ne sont pas stockees en fichiers raster.

Pour le telechargement, il faut des identifiants OAuth **Copernicus Data Space
Ecosystem** pour Sentinel Hub, distincts de la cle API ERA5/CDS. Dans la meme
session PowerShell, definir sans les inscrire dans le code:

```powershell
$env:CDSE_CLIENT_ID = "ton_client_id"
$env:CDSE_CLIENT_SECRET = "ton_client_secret"
.\.venv\Scripts\python.exe scripts\analyse\telecharger_composites_copernicus_cigogne.py
```

Le script envoie les requetes a `https://sh.dataspace.copernicus.eu`; les
identifiants sont ceux d'un client OAuth cree dans les reglages du compte
Copernicus Data Space. Ils ne sont pas les identifiants de compte CDS pour
ERA5. Le script utilise une collection Sentinel-2 configuree explicitement
pour l'endpoint CDSE. L'ancien script `scripts/collecte/download_rabat_sale.py.py`
utilise les memes variables d'environnement.

Les resultats sont ecrits dans `data/etude_ciconia/`:
`ciconia_sentinel2_par_observation.csv` contient une ligne par observation et
les moyennes/medians des bandes et indices dans son tampon, la periode du
composite et un indicateur d'incertitude des coordonnees;
`ciconia_sentinel2_par_saison.csv` resume ces valeurs par annee-saison. Une
faible couverture sans nuage donne des statistiques manquantes dans les lignes
concernees et le pourcentage de pixels valides permet de les reperer. Aucun
raster Sentinel-2 complet n'est conserve.

## Etapes conseillees pour le projet

1. **Definir la question ecologique**: especes cible, zone, periode, resolution spatiale et sens precis de « preference d'habitat ». Une carte de suitability predit une association spatiale, pas une preference causale.
2. **Constituer les occurrences**: collecter GBIF, harmoniser les noms et identifiants taxonomiques, retirer doublons et coordonnees douteuses, filtrer les incertitudes et documenter la couverture d'observation.
3. **Preparer les variables environnementales**: choisir les variables pertinentes, par exemple climat ERA5, bandes/indices Sentinel-2, elevation et occupation du sol. Reprojeter les sources, definir une grille commune, aligner dates et resolutions et traiter les valeurs manquantes.
4. **Construire le jeu d'apprentissage**: extraire les variables aux lieux d'occurrence et definir des points de fond ou pseudo-absences avec une strategie explicite. Les occurrences GBIF sont des presences opportunistes, pas un echantillonnage aleatoire des presences et absences.
5. **Etablir une reference simple**: tester d'abord une methode adaptee aux donnees presence-seule et une validation spatiale. Eviter une separation aleatoire simple qui peut placer des observations voisines dans l'entrainement et le test.
6. **Entrainement et comparaison**: comparer une baseline a plusieurs modeles; utiliser Spark pour les jointures, transformations et entrainements distribues si le volume de donnees le necessite. L'automatisation doit conserver une validation spatiale et des parametres reproductibles.
7. **Evaluer et cartographier**: rapporter plusieurs mesures appropriees (par exemple AUC/PR-AUC et taux d'omission, selon le protocole), produire les cartes de suitability et d'incertitude, puis documenter limites et domaine d'application.

## Etat actuel constate

- La collecte GBIF, l'inspection/nettoyage de descriptions, l'analyse exploratoire et le telechargement/traitement de rasters sont amorces.
- Les scripts visibles utilisent surtout pandas; Spark et l'entrainement du modele ne sont pas encore materialises.
- Les descriptions ecologiques peuvent aider a documenter une espece, mais ne remplacent pas les occurrences georeferencees et les covariables environnementales pour apprendre une suitability.
- `gbif_rabat_complet.py` interroge une emprise autour de Rabat mais ecrit dans `data_gbif_maroc`; `data_gbif_rabat/` existe aussi. Clarifier quelle extraction est la reference avant de fusionner les fichiers.
- Les acquisitions Sentinel-2 ne sont qu'une partie des variables environnementales; il faudra aussi obtenir et aligner les autres couches prevues, dont ERA5 si elles sont retenues.
- Les scripts Copernicus lisent leurs identifiants depuis `CDSE_CLIENT_ID` et
  `CDSE_CLIENT_SECRET`. Si des identifiants ont deja ete inscrits dans une
  ancienne version du code, les revoquer et en generer de nouveaux; ne jamais
  publier de secrets.
