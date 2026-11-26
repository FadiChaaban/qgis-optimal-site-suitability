# -*- coding: utf-8 -*-
"""
Optimal Site Selection Analysis (FOSS-GIS) - Complete Version
Automated PyQGIS Processing Algorithm based on:
Chaaban, F. & Darwishe, H. (2017), Tishreen University Journal, Vol. 39, No. 3.
"""

import numpy as np
from osgeo import gdal

from qgis.PyQt.QtCore import QCoreApplication
from qgis.core import (
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingMultiStepFeedback,
    QgsProcessingUtils,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterVectorLayer,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterDestination,
    QgsProcessingParameterVectorDestination,
)
import processing


class OptimalSiteSelectionAlgorithm(QgsProcessingAlgorithm):
    # Input parameter keys
    INPUT_DEM = "INPUT_DEM"
    INPUT_ROADS = "INPUT_ROADS"
    INPUT_STREAMS = "INPUT_STREAMS"
    INPUT_B08 = "INPUT_B08"
    INPUT_B04 = "INPUT_B04"

    # Weights & filtering parameters
    WEIGHT_SLOPE = "WEIGHT_SLOPE"
    WEIGHT_ASPECT = "WEIGHT_ASPECT"
    WEIGHT_ROADS = "WEIGHT_ROADS"
    WEIGHT_STREAMS = "WEIGHT_STREAMS"
    WEIGHT_NDVI = "WEIGHT_NDVI"

    THRESHOLD_SCORE = "THRESHOLD_SCORE"
    MAJORITY_ITERATIONS = "MAJORITY_ITERATIONS"
    MIN_AREA_HA = "MIN_AREA_HA"

    # Output parameter keys
    OUTPUT_SUITABILITY = "OUTPUT_SUITABILITY"
    OUTPUT_SITES = "OUTPUT_SITES"

    def tr(self, string):
        return QCoreApplication.translate("Processing", string)

    def createInstance(self):
        return OptimalSiteSelectionAlgorithm()

    def name(self):
        return "optimal_site_selection_foss_gis"

    def displayName(self):
        return self.tr("Sélection de site optimal (FOSS-GIS)")

    def group(self):
        return self.tr("Analyse multicritère (SIG)")

    def groupId(self):
        return "analyse_multicritere_sig"

    def shortHelpString(self):
        return self.tr(
            "Automatise l'analyse d'aptitude spatiale multicritère (pente, exposition, "
            "proximité aux routes et cours d'eau, NDVI) en utilisant uniquement les outils "
            "natifs QGIS, GDAL et NumPy (sans dépendance SAGA ou GRASS).\n\n"
            "Fonctionnalités :\n"
            "- Détection automatique de la grille MNT et vérification du SCR métrique.\n"
            "- Pondération dynamique normalisée automatiquement.\n"
            "- Filtre majoritaire 3x3 itératif implémenté en NumPy/GDAL.\n"
            "- Extraction vectorielle avec calcul automatique de la surface en hectares (area_ha)."
        )

    def initAlgorithm(self, config=None):
        # Spatial inputs
        self.addParameter(
            QgsProcessingParameterRasterLayer(
                self.INPUT_DEM,
                self.tr("MNT / DEM (système de coordonnées métrique requis)"),
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_ROADS,
                self.tr("Réseau routier (lignes)"),
                [QgsProcessing.TypeVectorLine],
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorLayer(
                self.INPUT_STREAMS,
                self.tr("Réseau hydrographique / Cours d'eau (lignes)"),
                [QgsProcessing.TypeVectorLine],
            )
        )
        self.addParameter(
            QgsProcessingParameterRasterLayer(
                self.INPUT_B08,
                self.tr("Sentinel-2 Bande 08 (NIR)"),
            )
        )
        self.addParameter(
            QgsProcessingParameterRasterLayer(
                self.INPUT_B04,
                self.tr("Sentinel-2 Bande 04 (Rouge)"),
            )
        )

        # Dynamic criteria weights (auto-normalized)
        self.addParameter(
            QgsProcessingParameterNumber(
                self.WEIGHT_SLOPE,
                self.tr("Poids : Pente (normalisé automatiquement)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.20,
                minValue=0.0,
                maxValue=100.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.WEIGHT_ASPECT,
                self.tr("Poids : Exposition (normalisé automatiquement)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.20,
                minValue=0.0,
                maxValue=100.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.WEIGHT_ROADS,
                self.tr("Poids : Proximité aux routes (normalisé automatiquement)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.20,
                minValue=0.0,
                maxValue=100.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.WEIGHT_STREAMS,
                self.tr("Poids : Distance aux cours d'eau (normalisé automatiquement)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.20,
                minValue=0.0,
                maxValue=100.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.WEIGHT_NDVI,
                self.tr("Poids : Indice de végétation NDVI (normalisé automatiquement)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.20,
                minValue=0.0,
                maxValue=100.0,
            )
        )

        # Decision & post-processing parameters
        self.addParameter(
            QgsProcessingParameterNumber(
                self.THRESHOLD_SCORE,
                self.tr("Seuil d'aptitude minimale (ex. 8.0 sur 9)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=8.0,
                minValue=1.0,
                maxValue=9.0,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MAJORITY_ITERATIONS,
                self.tr("Itérations du filtre majoritaire 3x3 (NumPy)"),
                type=QgsProcessingParameterNumber.Integer,
                defaultValue=2,
                minValue=0,
                maxValue=10,
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                self.MIN_AREA_HA,
                self.tr("Surface minimale requise (hectares)"),
                type=QgsProcessingParameterNumber.Double,
                defaultValue=4.0,
                minValue=0.0,
                maxValue=100000.0,
            )
        )

        # Outputs
        self.addParameter(
            QgsProcessingParameterRasterDestination(
                self.OUTPUT_SUITABILITY,
                self.tr("Carte d'aptitude pondérée (1 à 9)"),
            )
        )
        self.addParameter(
            QgsProcessingParameterVectorDestination(
                self.OUTPUT_SITES,
                self.tr("Sites optimaux (polygones)"),
            )
        )

    @staticmethod
    def _threshold_and_majority_filter(src_path, dst_path, threshold, iterations):
        """
        Binarizes the suitability raster (>= threshold -> 1, < threshold -> 0, NoData -> 255)
        and applies an iterative 3x3 Majority Filter using pure NumPy while preserving NoData.
        """
        ds = gdal.Open(src_path)
        if ds is None:
            raise QgsProcessingException("Impossible d'ouvrir le raster d'aptitude pour le filtrage.")

        band = ds.GetRasterBand(1)
        arr = band.ReadAsArray()
        nodata = band.GetNoDataValue()
        geotransform = ds.GetGeoTransform()
        projection = ds.GetProjection()
        rows, cols = arr.shape
        ds = None  # Close dataset to prevent Windows file lock

        valid = np.isfinite(arr)
        if nodata is not None:
            valid &= ~np.isclose(arr, nodata)

        # Build binary mask: 1 = suitable, 0 = unsuitable, 255 = NoData
        curr = np.full((rows, cols), 255, dtype=np.uint8)
        curr[valid & (arr >= threshold)] = 1
        curr[valid & (arr < threshold)] = 0

        # Apply iterative 3x3 Majority Filter
        for _ in range(iterations):
            padded = np.pad(curr, 1, mode="constant", constant_values=255)
            count_1 = np.zeros((rows, cols), dtype=np.int16)
            count_0 = np.zeros((rows, cols), dtype=np.int16)

            for dr in (0, 1, 2):
                for dc in (0, 1, 2):
                    win = padded[dr : dr + rows, dc : dc + cols]
                    count_1 += win == 1
                    count_0 += win == 0

            next_arr = curr.copy()
            is_valid = curr != 255
            next_arr[is_valid & (count_1 > count_0)] = 1
            next_arr[is_valid & (count_0 > count_1)] = 0
            curr = next_arr

        driver = gdal.GetDriverByName("GTiff")
        out_ds = driver.Create(dst_path, cols, rows, 1, gdal.GDT_Byte)
        out_ds.SetGeoTransform(geotransform)
        out_ds.SetProjection(projection)
        out_band = out_ds.GetRasterBand(1)
        out_band.SetNoDataValue(255)
        out_band.WriteArray(curr)
        out_band.FlushCache()
        out_ds = None

    def processAlgorithm(self, parameters, context, model_feedback):
        feedback = QgsProcessingMultiStepFeedback(18, model_feedback)

        # 1. Retrieve and validate DEM layer
        dem_layer = self.parameterAsRasterLayer(parameters, self.INPUT_DEM, context)
        if dem_layer is None or not dem_layer.isValid():
            raise QgsProcessingException(self.tr("Couche MNT invalide."))

        dem_crs = dem_layer.crs()
        if not dem_crs.isValid() or dem_crs.isGeographic():
            raise QgsProcessingException(
                self.tr(
                    f"Le SCR du MNT ({dem_crs.authid()}) est géographique (en degrés). "
                    "Veuillez utiliser un système projeté métrique (ex. UTM)."
                )
            )

        dem_width = int(dem_layer.width())
        dem_height = int(dem_layer.height())
        px_x = dem_layer.rasterUnitsPerPixelX()
        px_y = dem_layer.rasterUnitsPerPixelY()

        feedback.pushInfo(
            f"Grille MNT détectée : {dem_width} x {dem_height} pixels | "
            f"Résolution : {px_x:.2f}m x {px_y:.2f}m | SCR : {dem_crs.authid()}"
        )

        # 2. Retrieve and normalize weights
        raw_weights = [
            self.parameterAsDouble(parameters, self.WEIGHT_SLOPE, context),
            self.parameterAsDouble(parameters, self.WEIGHT_ASPECT, context),
            self.parameterAsDouble(parameters, self.WEIGHT_ROADS, context),
            self.parameterAsDouble(parameters, self.WEIGHT_STREAMS, context),
            self.parameterAsDouble(parameters, self.WEIGHT_NDVI, context),
        ]
        total_weight = sum(raw_weights)
        if total_weight <= 0:
            raise QgsProcessingException(
                self.tr("La somme des poids doit être strictement supérieure à 0.")
            )

        w_slope, w_aspect, w_roads, w_streams, w_ndvi = [
            w / total_weight for w in raw_weights
        ]
        feedback.pushInfo(
            f"Poids normalisés -> Pente: {w_slope:.3f}, Exposition: {w_aspect:.3f}, "
            f"Routes: {w_roads:.3f}, Cours d'eau: {w_streams:.3f}, NDVI: {w_ndvi:.3f}"
        )

        threshold = self.parameterAsDouble(parameters, self.THRESHOLD_SCORE, context)
        maj_iter = self.parameterAsInt(parameters, self.MAJORITY_ITERATIONS, context)
        min_area_ha = self.parameterAsDouble(parameters, self.MIN_AREA_HA, context)
        min_area_m2 = min_area_ha * 10000.0

        # Step 1: Slope
        slope = processing.run(
            "native:slope",
            {"INPUT": dem_layer, "Z_FACTOR": 1, "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT},
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(1)
        if feedback.isCanceled():
            return {}

        # Step 2: Aspect
        aspect = processing.run(
            "native:aspect",
            {"INPUT": dem_layer, "Z_FACTOR": 1, "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT},
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(2)
        if feedback.isCanceled():
            return {}

        # Step 3: Rasterize Roads aligned to DEM pixel grid
        roads_ras = processing.run(
            "gdal:rasterize",
            {
                "INPUT": parameters[self.INPUT_ROADS],
                "FIELD": "",
                "BURN": 1,
                "USE_Z": False,
                "UNITS": 0,  # Pixels
                "WIDTH": dem_width,
                "HEIGHT": dem_height,
                "EXTENT": dem_layer,
                "NODATA": 0,
                "INIT": 0,
                "INVERT": False,
                "DATA_TYPE": 5,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(3)
        if feedback.isCanceled():
            return {}

        # Step 4: Distance to Roads (meters)
        roads_dist = processing.run(
            "gdal:proximity",
            {
                "INPUT": roads_ras,
                "BAND": 1,
                "VALUES": "1",
                "UNITS": 0,
                "MAX_DISTANCE": 0,
                "REPLACE": 0,
                "NODATA": 0,
                "DATA_TYPE": 5,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(4)
        if feedback.isCanceled():
            return {}

        # Step 5: Rasterize Streams aligned to DEM pixel grid
        streams_ras = processing.run(
            "gdal:rasterize",
            {
                "INPUT": parameters[self.INPUT_STREAMS],
                "FIELD": "",
                "BURN": 1,
                "USE_Z": False,
                "UNITS": 0,  # Pixels
                "WIDTH": dem_width,
                "HEIGHT": dem_height,
                "EXTENT": dem_layer,
                "NODATA": 0,
                "INIT": 0,
                "INVERT": False,
                "DATA_TYPE": 5,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(5)
        if feedback.isCanceled():
            return {}

        # Step 6: Distance to Streams (meters)
        streams_dist = processing.run(
            "gdal:proximity",
            {
                "INPUT": streams_ras,
                "BAND": 1,
                "VALUES": "1",
                "UNITS": 0,
                "MAX_DISTANCE": 0,
                "REPLACE": 0,
                "NODATA": 0,
                "DATA_TYPE": 5,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(6)
        if feedback.isCanceled():
            return {}

        # Step 7: NDVI = (B08 - B04) / (B08 + B04)
        ndvi_raw = processing.run(
            "gdal:rastercalculator",
            {
                "INPUT_A": parameters[self.INPUT_B08],
                "BAND_A": 1,
                "INPUT_B": parameters[self.INPUT_B04],
                "BAND_B": 1,
                "FORMULA": "(1.0 * A - B) / (1.0 * A + B + 1e-10)",
                "RTYPE": 5,
                "EXTENT_OPT": 0,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(7)
        if feedback.isCanceled():
            return {}

        # Step 8: Align NDVI to exact DEM grid
        ndvi_aligned = processing.run(
            "gdal:warpreproject",
            {
                "INPUT": ndvi_raw,
                "SOURCE_CRS": None,
                "TARGET_CRS": dem_crs,
                "RESAMPLING": 1,
                "NODATA": None,
                "TARGET_RESOLUTION": None,
                "DATA_TYPE": 0,
                "TARGET_EXTENT": dem_layer,
                "TARGET_EXTENT_CRS": None,
                "MULTITHREADING": False,
                "EXTRA": f"-ts {dem_width} {dem_height}",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(8)
        if feedback.isCanceled():
            return {}

        # Steps 9-13: Reclassify all 5 layers
        reclass_common = {
            "RASTER_BAND": 1,
            "NO_DATA": -9999,
            "RANGE_BOUNDARIES": 1,  # min <= value < max
            "NODATA_FOR_MISSING": False,
            "DATA_TYPE": 5,
            "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
        }

        slope_rc = processing.run(
            "native:reclassifybytable",
            {
                **reclass_common,
                "INPUT_RASTER": slope,
                "TABLE": [
                    0, 7.28, 9, 7.28, 12.31, 8, 12.31, 16.80, 7,
                    16.80, 20.99, 6, 20.99, 25.46, 5, 25.46, 30.22, 4,
                    30.22, 35.54, 3, 35.54, 42.25, 2, 42.25, 90, 1,
                ],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(9)

        aspect_rc = processing.run(
            "native:reclassifybytable",
            {
                **reclass_common,
                "INPUT_RASTER": aspect,
                "TABLE": [0, 45, 1, 45, 90, 5, 90, 276.23, 9, 276.23, 360.1, 1],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(10)

        roads_rc = processing.run(
            "native:reclassifybytable",
            {
                **reclass_common,
                "INPUT_RASTER": roads_dist,
                "TABLE": [
                    0, 289.38, 9, 289.38, 675.23, 8, 675.23, 1125.27, 7,
                    1125.27, 1575.52, 6, 1575.52, 2025.67, 5, 2025.67, 2475.82, 4,
                    2475.82, 2893.81, 3, 2893.81, 3311.81, 2, 3311.81, 999999, 1,
                ],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(11)

        streams_rc = processing.run(
            "native:reclassifybytable",
            {
                **reclass_common,
                "INPUT_RASTER": streams_dist,
                "TABLE": [
                    0, 62.58, 1, 62.58, 156.45, 2, 156.45, 250.31, 3,
                    250.31, 344.18, 4, 344.18, 438.04, 5, 438.04, 531.91, 6,
                    531.91, 625.77, 7, 625.77, 719.64, 8, 719.64, 999999, 9,
                ],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(12)

        ndvi_rc = processing.run(
            "native:reclassifybytable",
            {
                **reclass_common,
                "INPUT_RASTER": ndvi_aligned,
                "TABLE": [-1.0, 0.2, 1, 0.2, 1.01, 9],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(13)
        if feedback.isCanceled():
            return {}

        # Step 14: Weighted Overlay
        weighted_formula = (
            f"({w_slope:.6f} * A) + ({w_aspect:.6f} * B) + "
            f"({w_roads:.6f} * C) + ({w_streams:.6f} * D) + ({w_ndvi:.6f} * E)"
        )
        suitability = processing.run(
            "gdal:rastercalculator",
            {
                "INPUT_A": slope_rc, "BAND_A": 1,
                "INPUT_B": aspect_rc, "BAND_B": 1,
                "INPUT_C": roads_rc, "BAND_C": 1,
                "INPUT_D": streams_rc, "BAND_D": 1,
                "INPUT_E": ndvi_rc, "BAND_E": 1,
                "FORMULA": weighted_formula,
                "RTYPE": 5,
                "EXTENT_OPT": 0,
                "EXTRA": "",
                "OUTPUT": parameters[self.OUTPUT_SUITABILITY],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(14)
        if feedback.isCanceled():
            return {}

        # Step 15: Thresholding + Iterative 3x3 Majority Filter (NumPy/GDAL)
        feedback.pushInfo(
            f"Application du seuil (>= {threshold}) et du filtre majoritaire 3x3 ({maj_iter} itérations)..."
        )
        filtered_tif = QgsProcessingUtils.generateTempFilename("majority_filtered.tif")
        self._threshold_and_majority_filter(suitability, filtered_tif, threshold, maj_iter)
        feedback.setCurrentStep(15)
        if feedback.isCanceled():
            return {}

        # Step 16: Polygonize filtered binary raster
        polygons_all = processing.run(
            "gdal:polygonize",
            {
                "INPUT": filtered_tif,
                "BAND": 1,
                "FIELD": "DN",
                "EIGHT_CONNECTEDNESS": False,
                "EXTRA": "",
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(16)
        if feedback.isCanceled():
            return {}

        # Step 17: Extract optimal sites (DN = 1 and area >= min_area_m2)
        sites_extracted = processing.run(
            "native:extractbyexpression",
            {
                "INPUT": polygons_all,
                "EXPRESSION": f'"DN" = 1 AND $area >= {min_area_m2}',
                "OUTPUT": QgsProcessing.TEMPORARY_OUTPUT,
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(17)
        if feedback.isCanceled():
            return {}

        # Step 18: Add 'area_ha' attribute to final polygons
        sites_final = processing.run(
            "native:fieldcalculator",
            {
                "INPUT": sites_extracted,
                "FIELD_NAME": "area_ha",
                "FIELD_TYPE": 0,  # Decimal (double)
                "FIELD_LENGTH": 12,
                "FIELD_PRECISION": 2,
                "FORMULA": "round($area / 10000.0, 2)",
                "OUTPUT": parameters[self.OUTPUT_SITES],
            },
            context=context, feedback=feedback, is_child_algorithm=True,
        )["OUTPUT"]
        feedback.setCurrentStep(18)

        return {
            self.OUTPUT_SUITABILITY: suitability,
            self.OUTPUT_SITES: sites_final,
        }