"""Cálculo de curvas tipo P10/P50/P90 y acumulada a 180 días por área."""

from __future__ import annotations

import duckdb

from .ingest import M3_TO_BBL


def compute_type_curves(
    con: duckdb.DuckDBPyConnection,
    min_wells: int = 20,
) -> list[dict]:
    """Calcula curvas tipo P10 / P50 / P90 por área y benchmark global sobre pozos con ventana 24m.

    Convención petrolera explícita:
    - P10: caso alto (percentil 90 — el 10% de los pozos supera este valor).
    - P50: caso medio / mediana (percentil 50).
    - P90: caso bajo (percentil 10 — el 90% de los pozos supera este valor).
    """
    con.execute(
        f"""
        CREATE OR REPLACE TABLE curvas_tipo_por_area AS
        WITH base AS (
            SELECT
                area,
                mes_efectivo,
                q_bbld,
                q_bbld_por_1000m,
                q_bbld_por_etapa
            FROM well_panel
            WHERE has_full_24m
            UNION ALL
            SELECT
                'VACA MUERTA (TODAS)' AS area,
                mes_efectivo,
                q_bbld,
                q_bbld_por_1000m,
                q_bbld_por_etapa
            FROM well_panel
            WHERE has_full_24m
        ),
        agg AS (
            SELECT
                area,
                mes_efectivo,
                COUNT(q_bbld) AS n_pozos,
                ROUND(AVG(q_bbld), 2) AS prom_bbld,
                ROUND(QUANTILE_CONT(q_bbld, 0.90), 2) AS p10_bbld,
                ROUND(QUANTILE_CONT(q_bbld, 0.50), 2) AS p50_bbld,
                ROUND(QUANTILE_CONT(q_bbld, 0.10), 2) AS p90_bbld,
                ROUND(AVG(q_bbld_por_1000m), 2) AS prom_bbld_1000m,
                ROUND(QUANTILE_CONT(q_bbld_por_1000m, 0.90), 2) AS p10_bbld_1000m,
                ROUND(QUANTILE_CONT(q_bbld_por_1000m, 0.50), 2) AS p50_bbld_1000m,
                ROUND(QUANTILE_CONT(q_bbld_por_1000m, 0.10), 2) AS p90_bbld_1000m,
                ROUND(AVG(q_bbld_por_etapa), 3) AS prom_bbld_etapa,
                ROUND(QUANTILE_CONT(q_bbld_por_etapa, 0.90), 3) AS p10_bbld_etapa,
                ROUND(QUANTILE_CONT(q_bbld_por_etapa, 0.50), 3) AS p50_bbld_etapa,
                ROUND(QUANTILE_CONT(q_bbld_por_etapa, 0.10), 3) AS p90_bbld_etapa
            FROM base
            GROUP BY area, mes_efectivo
        )
        SELECT *
        FROM agg
        WHERE area IN (
            SELECT area
            FROM agg
            WHERE mes_efectivo = 1 AND n_pozos >= {min_wells}
        )
        ORDER BY
            CASE WHEN area = 'VACA MUERTA (TODAS)' THEN 0 ELSE 1 END,
            area,
            mes_efectivo
        """
    )

    cols = [d[0] for d in con.execute("SELECT * FROM curvas_tipo_por_area LIMIT 0").description]
    rows = con.execute("SELECT * FROM curvas_tipo_por_area").fetchall()
    return [dict(zip(cols, r)) for r in rows]


def compute_well_180d(con: duckdb.DuckDBPyConnection) -> dict:
    """Calcula acumulada en los primeros 6 meses calendario (mes_efectivo 0..5) por pozo.

    Exige las 6 filas calendario observadas (no imputa 0 ni interpola meses faltantes).
    """
    con.execute(
        f"""
        CREATE OR REPLACE TABLE pozos_180d_rama AS
        WITH seis_meses AS (
            SELECT
                idpozo,
                area,
                idempresa,
                anio_inicio,
                has_full_24m,
                long_rama_m,
                etapas,
                arena_tn,
                agua_iny_m3,
                COUNT(prod_pet) AS meses_obs,
                SUM(prod_pet) AS cum_180d_m3,
                SUM(dias_mes) AS dias_180d_cal
            FROM well_panel
            WHERE mes_efectivo BETWEEN 0 AND 5
            GROUP BY 1, 2, 3, 4, 5, 6, 7, 8, 9
        )
        SELECT
            idpozo,
            area,
            idempresa,
            anio_inicio,
            has_full_24m,
            ROUND(long_rama_m, 1) AS long_rama_m,
            etapas,
            ROUND(long_rama_m / etapas, 1) AS m_por_etapa,
            ROUND(arena_tn, 1) AS arena_tn,
            ROUND(agua_iny_m3, 1) AS agua_iny_m3,
            dias_180d_cal,
            ROUND(cum_180d_m3, 2) AS cum_180d_m3,
            ROUND(cum_180d_m3 * {M3_TO_BBL} / 1000.0, 3) AS cum_180d_kbbl,
            ROUND((cum_180d_m3 * {M3_TO_BBL} / 1000.0) / (long_rama_m / 1000.0), 3) AS cum_180d_kbbl_1000m,
            ROUND((cum_180d_m3 * {M3_TO_BBL}) / etapas, 1) AS cum_180d_bbl_etapa
        FROM seis_meses
        WHERE meses_obs = 6
        ORDER BY anio_inicio, area, idpozo
        """
    )

    n_completos, n_excluidos = con.execute(
        """
        WITH tot AS (SELECT COUNT(*) AS n FROM wells_selected),
             ok AS (SELECT COUNT(*) AS n FROM pozos_180d_rama)
        SELECT ok.n, tot.n - ok.n FROM tot, ok
        """
    ).fetchone()

    cols = [d[0] for d in con.execute("SELECT * FROM pozos_180d_rama LIMIT 0").description]
    rows = con.execute("SELECT * FROM pozos_180d_rama").fetchall()
    return {
        "n_completos": n_completos,
        "n_excluidos_faltante": n_excluidos,
        "rows": [dict(zip(cols, r)) for r in rows],
    }


def compute_area_ranking_180d(
    con: duckdb.DuckDBPyConnection,
    min_wells: int = 20,
) -> list[dict]:
    """Ranking de áreas con al menos min_wells pozos con 180d completos (2021–2025)."""
    con.execute(
        f"""
        CREATE OR REPLACE TABLE ranking_areas_180d AS
        SELECT
            area,
            COUNT(*) AS n_pozos_180d,
            COUNT(*) FILTER (WHERE has_full_24m) AS n_pozos_24m,
            ROUND(MEDIAN(long_rama_m), 0) AS med_rama_m,
            ROUND(MEDIAN(etapas), 0) AS med_etapas,
            ROUND(MEDIAN(m_por_etapa), 1) AS med_m_por_etapa,
            ROUND(MEDIAN(cum_180d_kbbl), 2) AS med_cum180_kbbl,
            ROUND(MEDIAN(cum_180d_kbbl_1000m), 2) AS med_cum180_kbbl_1000m,
            ROUND(AVG(cum_180d_kbbl_1000m), 2) AS prom_cum180_kbbl_1000m,
            ROUND(MEDIAN(cum_180d_bbl_etapa), 0) AS med_cum180_bbl_etapa,
            ROUND(AVG(cum_180d_bbl_etapa), 0) AS prom_cum180_bbl_etapa
        FROM pozos_180d_rama
        GROUP BY area
        HAVING COUNT(*) >= {min_wells}
        ORDER BY med_cum180_kbbl_1000m DESC
        """
    )

    cols = [d[0] for d in con.execute("SELECT * FROM ranking_areas_180d LIMIT 0").description]
    rows = con.execute("SELECT * FROM ranking_areas_180d").fetchall()
    return [dict(zip(cols, r)) for r in rows]
