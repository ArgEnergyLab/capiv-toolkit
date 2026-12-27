"""Tests unitarios con DATOS SINTÉTICOS DE PRUEBA (inventados, NO reales).

Verifica:
- Cruce Cap. IV + Adjunto IV, deduplicación por mayor longitud de rama y filtros.
- Normalización de espacios en áreas, meses efectivos M0..M23 y días de año bisiesto.
- Percentiles P10/P50/P90 (convención petrolera: P10=alto, P50=mediana, P90=bajo).
- Exclusión de pozos con meses calendario faltantes en la acumulada de 180 días (M0–M5).
"""

from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

import duckdb

from capiv_toolkit import (
    IngestConfig,
    compute_type_curves,
    compute_well_180d,
    load_and_join_capiv,
)
from capiv_toolkit.ingest import M3_TO_BBL


def _write_csv(path: Path, headers: list[str], rows: list[list]) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


class TestIngestAndTypeCurvesSynthetic(unittest.TestCase):
    """Pruebas sobre un mini-dataset ficticio de 9 pozos inventados."""

    def test_join_dedup_leap_year_percentiles_and_180d(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            prod_csv = tmp / "prod_sintetico_prueba.csv"
            frac_csv = tmp / "frac_sintetico_prueba.csv"

            prod_headers = [
                "idpozo", "anio", "mes", "prod_pet", "prod_gas", "prod_agua",
                "tipopozo", "formacion", "areapermisoconcesion",
                "idempresa", "empresa", "sigla",
            ]
            frac_headers = [
                "idpozo", "longitud_rama_horizontal_m", "cantidad_fracturas",
                "arena_bombeada_nacional_tn", "arena_bombeada_importada_tn",
                "agua_inyectada_m3", "fecha_inicio_fractura", "fecha_data",
            ]

            # 5 pozos sintéticos válidos con tasas constantes por mes calendario:
            # 100, 200, 300, 400 y 500 bbl/d por cada 1.000 m de rama (rama = 1.000 m -> 100..500 bbl/d).
            # Inician en 2024-01 (incluye febrero 2024 bisiesto = 29 días).
            dias_2024 = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30}
            prod_rows: list[list] = []
            frac_rows: list[list] = []

            for idx, rate_bbld in enumerate([100.0, 200.0, 300.0, 400.0, 500.0], start=1):
                idpozo = 90000 + idx
                for mes in range(1, 7):
                    vol_m3 = rate_bbld * dias_2024[mes] / M3_TO_BBL
                    # Área con espacio al final para verificar trim()
                    prod_rows.append([
                        idpozo, 2024, mes, vol_m3, 0.0, 0.0,
                        "Petrolífero", "Vaca Muerta", "AREA TEST ",
                        "TST", "EMPRESA PRUEBA", f"TST-{idx}(h)",
                    ])
                frac_rows.append([idpozo, 1000.0, 20, 1000.0, 0.0, 10000.0, "2023-12-01", "2024-01-10"])

            # Duplicado sintético en Adjunto IV para el pozo 90001: debe quedarse con la rama de 1.000 m (no 600 m)
            frac_rows.append([90001, 600.0, 10, 500.0, 0.0, 5000.0, "2025-01-01", "2025-02-01"])

            # Pozo 90006: le falta mes 3 (2024-03) -> entra a M0/M1 pero debe quedar EXCLUIDO de 180d completos
            for mes in [1, 2, 4, 5, 6]:
                prod_rows.append([
                    90006, 2024, mes, 300.0 * dias_2024[mes] / M3_TO_BBL, 0.0, 0.0,
                    "Petrolífero", "vaca muerta", "AREA TEST",
                    "TST", "EMPRESA PRUEBA", "TST-6(h)",
                ])
            frac_rows.append([90006, 1000.0, 20, 1000.0, 0.0, 10000.0, "2023-12-01", "2024-01-10"])

            # Pozos inventados que DEBEN ser excluidos:
            # 90007: rama corta (< 500 m)
            prod_rows.append([90007, 2024, 1, 100.0, 0.0, 0.0, "Petrolífero", "vaca muerta", "AREA TEST", "TST", "EMPRESA PRUEBA", "TST-7(h)"])
            frac_rows.append([90007, 300.0, 5, 100.0, 0.0, 1000.0, "2023-12-01", "2024-01-10"])

            # 90008: sin cruce en Adjunto IV
            prod_rows.append([90008, 2024, 1, 100.0, 0.0, 0.0, "Petrolífero", "vaca muerta", "AREA TEST", "TST", "EMPRESA PRUEBA", "TST-8(h)"])

            # 90009: Gasífero
            prod_rows.append([90009, 2024, 1, 100.0, 500.0, 0.0, "Gasífero", "vaca muerta", "AREA TEST", "TST", "EMPRESA PRUEBA", "TST-9(h)"])
            frac_rows.append([90009, 2000.0, 30, 1500.0, 0.0, 15000.0, "2023-12-01", "2024-01-10"])

            _write_csv(prod_csv, prod_headers, prod_rows)
            _write_csv(frac_csv, frac_headers, frac_rows)

            con = duckdb.connect()
            try:
                meta = load_and_join_capiv(
                    con,
                    IngestConfig(
                        prod_csv=prod_csv,
                        frac_csv=frac_csv,
                        start_year=2024,
                        end_year=2024,
                        full_24m_end_year=2024,
                        min_lateral_m=500.0,
                        max_effective_month=23,
                    ),
                )

                # Solo 6 pozos retenidos (90001..90006); los otros 3 quedan fuera
                self.assertEqual(meta["n_selected"], 6)
                self.assertEqual(meta["n_multi_frac"], 1)
                self.assertEqual(meta["window_counts"]["no_cruza_adjiv"], 1)
                self.assertEqual(meta["window_counts"]["rama_menor_umbral"], 1)
                self.assertEqual(meta["clases_form"]["otro_tipo_predominante"], 1)

                # Verificar deduplicación por mayor rama en 90001 y limpieza del área
                w1 = con.execute("SELECT area, long_rama_m, etapas FROM wells_selected WHERE idpozo = 90001").fetchone()
                self.assertEqual(w1, ("AREA TEST", 1000.0, 20))

                # Verificar febrero bisiesto (mes_efectivo=1 -> 2024-02 -> 29 días) y fila faltante sin imputar 0
                feb_days = con.execute("SELECT DISTINCT dias_mes FROM well_panel WHERE mes_efectivo = 1").fetchall()
                self.assertEqual(feb_days, [(29,)])
                m2_90006 = con.execute("SELECT es_fila_faltante, prod_pet FROM well_panel WHERE idpozo = 90006 AND mes_efectivo = 2").fetchone()
                self.assertEqual(m2_90006, (True, None))

                # En mes_efectivo = 2 solo existen los 5 pozos 90001..90005 (100, 200, 300, 400, 500 bbl/d/1000m)
                curves = compute_type_curves(con, min_wells=5)
                row_m2 = next(r for r in curves if r["area"] == "AREA TEST" and r["mes_efectivo"] == 2)
                self.assertEqual(row_m2["n_pozos"], 5)
                self.assertAlmostEqual(row_m2["p10_bbld_1000m"], 460.0, places=2)  # percentil 90 (alto)
                self.assertAlmostEqual(row_m2["p50_bbld_1000m"], 300.0, places=2)  # mediana
                self.assertAlmostEqual(row_m2["p90_bbld_1000m"], 140.0, places=2)  # percentil 10 (bajo)
                self.assertGreater(row_m2["p10_bbld_1000m"], row_m2["p50_bbld_1000m"])
                self.assertGreater(row_m2["p50_bbld_1000m"], row_m2["p90_bbld_1000m"])

                # Acumulada 180d (M0..M5): 90006 queda excluido por faltarle mes 3
                w180 = compute_well_180d(con)
                self.assertEqual(w180["n_completos"], 5)
                self.assertEqual(w180["n_excluidos_faltante"], 1)

                # Pozo 90003: 300 bbl/d * (31+29+31+30+31+30 = 182 días) = 54.6 kbbl
                r_90003 = next(r for r in w180["rows"] if r["idpozo"] == 90003)
                self.assertEqual(r_90003["dias_180d_cal"], 182)
                self.assertAlmostEqual(r_90003["cum_180d_kbbl"], 300.0 * 182 / 1000.0, places=2)
                self.assertAlmostEqual(r_90003["cum_180d_kbbl_1000m"], 54.6, places=2)
                self.assertAlmostEqual(r_90003["cum_180d_bbl_etapa"], 300.0 * 182 / 20.0, places=1)
            finally:
                con.close()


if __name__ == "__main__":
    unittest.main()
