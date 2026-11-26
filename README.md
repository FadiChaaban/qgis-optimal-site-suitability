# Sélection de site optimal sous QGIS (FOSS-GIS)
### *Optimal Site Selection Analysis — From QGIS 2.18 (2017) to QGIS 3.44 LTR Automation*

Ce dépôt présente l'automatisation complète d'une chaîne d'analyse spatiale multicritère pour l'identification de sites optimaux d'aménagement urbain, développée sous **QGIS 3.44 LTR** sans aucune dépendance externe (ni SAGA, ni GRASS).

Ce travail s'appuie sur la méthodologie publiée en 2017 (*Chaaban & Darwishe, University of Lattakia (formerly Tishreen), Journal*) et illustre la modernisation du workflow vers des outils natifs, portables et reproductibles.

---

## Contenu du dépôt / Repository Contents

1. **`optimal_site_selection.model3`** — Modèle graphique QGIS (*Graphical Modeler*) :
   - Remplacement des anciens fichiers texte externes (`r.reclass`) par l'outil natif **`Reclassification par table`**.
   - Calcul du NDVI sous Sentinel-2, alignement raster, pondération multicritère, filtrage morphologique (`Tamiser`), vectorisation et extraction surfacique.

2. **`optimal_site_selection.py`** — Algorithme de traitement **PyQGIS** (`QgsProcessingAlgorithm`) :
   - **Détection automatique de la grille MNT** : lit dynamiquement la résolution, les dimensions et l'emprise du MNT sans rééchantillonnage destructif.
   - **Validation du SCR** : vérifie automatiquement que le MNT utilise un système de coordonnées projeté (métrique).
   - **Pondération dynamique** : poids personnalisables pour les 5 critères avec normalisation automatique (somme = 1).
   - **Filtre majoritaire 3×3 itératif en NumPy/GDAL** : implémentation autonome en Python pur remplaçant le *Majority Filter* de SAGA tout en préservant les valeurs `NoData`.
   - **Extraction vectorielle** : sélection selon une surface minimale configurable (par défaut `4.0 ha`) avec calcul automatique du champ **`area_ha`**.

---

## Utilisation rapide dans QGIS 3.44+

### Option A — Script PyQGIS (Recommandé)
1. Ouvrez la **Boîte à outils de traitements** (`Ctrl + Alt + T`).
2. Cliquez sur l'icône **Python** → *Ajouter un script à la boîte à outils...* et sélectionnez `optimal_site_selection.py`.
3. L'outil apparaît sous : `Scripts → Analyse multicritère (SIG) → Sélection de site optimal (FOSS-GIS)`.

### Option B — Modèle graphique
1. Ouvrez la **Boîte à outils de traitements** → icône **Modèles** → *Ouvrir un modèle existant...* et sélectionnez `optimal_site_selection.model3`.

### Données en entrée requises
- **MNT / DEM** (système projeté métrique, ex. UTM).
- **Réseau routier** (couche linéaire).
- **Réseau hydrographique / Cours d'eau** (couche linéaire).
- **Bandes Sentinel-2** : Bande 08 (NIR) et Bande 04 (Rouge).

---

## Référence académique / Academic Citation

> Chaaban, F., & Darwishe, H. (2017). *Potential of Free and Open Source Geographic Information Systems (FOSS_GIS): Applications in Optimal Site Selection Analysis of Urban Project*. Tishreen University Journal for Research and Scientific Studies - Engineering Sciences Series, Vol. 39, No. 3.

---
## Auteurs & Licence
- **Auteur  :** Dr. Eng. Fadi Chaaban — Ingénieur Géomaticien / Enseignant-Chercheur en SIG & Télédétection (Lille, France). PhD in Civil Engineering.
- **Co-auteure :** Dr. Eng. Hanan Darwishe —Enseignant-Chercheur en SIG & Télédétection (LGCgE - Lille, France). PhD in Civil Engineering.
- **Licence :** GNU General Public License v3.0 (`GPL-3.0`).

