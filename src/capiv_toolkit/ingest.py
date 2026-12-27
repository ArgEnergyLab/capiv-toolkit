"""Ingesta, limpieza y cruce de Cap. IV (Producción) + Adjunto IV (Fracturas) con DuckDB."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb


M3_TO_BBL = 6.2898


@dataclass(frozen=True)
class IngestConfig:
    """Parámetros reproducibles de ingesta y filtrado."""

    prod_csv: Path
    frac_csv: Path
    formacion: str = "vaca muerta"
    start_year: int = 2021
    end_year: int = 2025
    full_24m_end_year: int = 2024
    min_lateral_m: float = 500.0
    max_effective_month: int = 23
    require_positive_stages: bool = True


def _sql_path(path: Path) -> str:
    return path.as_posix().replace("'", "''")


def load_and_join_capiv(
    con: duckdb.DuckDBPyConnection,
    cfg: IngestConfig,
) -> dict[str, Any]:
    """Carga ambos CSV en DuckDB, cruza por idpozo y arma el panel mensual efectivo (0..N).

    Convención temporal:
    - mes_efectivo = 0: primer mes calendario con prod_pet > 0 (habitualmente parcial).
    - mes_efectivo = 1..24: meses calendario siguientes (sin rellenar filas faltantes con 0).
    """
    form_clean = cfg.formacion.strip().lower().replace("'", "''")

    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_prod AS
        SELECT
            CAST(idpozo AS BIGINT) AS idpozo,
            CAST(anio AS INTEGER) AS anio,
            CAST(mes AS INTEGER) AS mes,
            CAST(prod_pet AS DOUBLE) AS prod_pet,
            CAST(prod_gas AS DOUBLE) AS prod_gas,
            CAST(prod_agua AS DOUBLE) AS prod_agua,
            COALESCE(NULLIF(trim(tipopozo), ''), '(vacío)') AS tipopozo,
            lower(trim(formacion)) AS formacion,
            upper(trim(areapermisoconcesion)) AS area,
            trim(idempresa) AS idempresa,
            trim(empresa) AS empresa,
            trim(sigla) AS sigla
        FROM read_csv_auto(
            '{_sql_path(cfg.prod_csv)}',
            header=true,
            delim=',',
            quote='"',
            escape='"'
        )
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE raw_frac AS
        SELECT
            CAST(idpozo AS BIGINT) AS idpozo,
            CAST(longitud_rama_horizontal_m AS DOUBLE) AS long_m,
            CAST(cantidad_fracturas AS INTEGER) AS etapas,
            CAST(arena_bombeada_nacional_tn AS DOUBLE)
                + CAST(arena_bombeada_importada_tn AS DOUBLE) AS arena_tn,
            CAST(agua_inyectada_m3 AS DOUBLE) AS agua_iny_m3,
            CAST(fecha_inicio_fractura AS VARCHAR) AS fecha_inicio_fractura,
            CAST(fecha_data AS VARCHAR) AS fecha_data
        FROM read_csv_auto(
            '{_sql_path(cfg.frac_csv)}',
            header=true,
            delim=',',
            quote='"',
            escape='"'
        )
        """
    )

    # Deduplicar Adjunto IV por idpozo conservando los atributos de la fila de mayor longitud de rama
    # (evita sumar una re-fractura posterior a la terminación principal).
    con.execute(
        """
        CREATE OR REPLACE TABLE frac_dedup AS
        SELECT
            idpozo,
            COUNT(*) AS n_frac_rows,
            MAX(long_m) AS long_rama_m,
            arg_max(etapas, struct_pack(l := long_m, f := fecha_data)) AS etapas,
            arg_max(arena_tn, struct_pack(l := long_m, f := fecha_data)) AS arena_tn,
            arg_max(agua_iny_m3, struct_pack(l := long_m, f := fecha_data)) AS agua_iny_m3
        FROM raw_frac
        GROUP BY idpozo
        """
    )

    dataset_min_ym, dataset_max_ym, dataset_max_idx = con.execute(
        """
        SELECT
            min(printf('%04d-%02d', anio, mes)),
            max(printf('%04d-%02d', anio, mes)),
            max(anio * 12 + mes)
        FROM raw_prod
        """
    ).fetchone()

    con.execute(
        f"""
        CREATE OR REPLACE TABLE form_prod AS
        SELECT * FROM raw_prod WHERE formacion = '{form_clean}'
        """
    )

    con.execute(
        """
        CREATE OR REPLACE TABLE well_class AS
        WITH tp_counts AS (
            SELECT idpozo, tipopozo, COUNT(*) AS meses_pos_pet
            FROM form_prod
            WHERE prod_pet > 0
            GROUP BY idpozo, tipopozo
        ),
        ranked AS (
            SELECT
                idpozo,
                tipopozo,
                meses_pos_pet,
                MAX(meses_pos_pet) OVER (PARTITION BY idpozo) AS max_meses
            FROM tp_counts
        ),
        winners AS (
            SELECT
                idpozo,
                string_agg(tipopozo, ' / ' ORDER BY tipopozo) AS tipos_top,
                COUNT(*) AS n_ganadores,
                BOOL_OR(tipopozo = 'Petrolífero') AS incluye_pet
            FROM ranked
            WHERE meses_pos_pet = max_meses
            GROUP BY idpozo
        ),
        all_stats AS (
            SELECT
                idpozo,
                COUNT(*) FILTER (WHERE prod_pet > 0) AS meses_con_pet,
                MIN(anio * 12 + mes) FILTER (WHERE prod_pet > 0) AS inicio_idx,
                arg_max(area, anio * 12 + mes) AS area,
                arg_max(idempresa, anio * 12 + mes) AS idempresa,
                arg_max(empresa, anio * 12 + mes) AS empresa,
                arg_max(sigla, anio * 12 + mes) AS sigla
            FROM form_prod
            GROUP BY idpozo
        )
        SELECT
            a.idpozo,
            a.area,
            a.idempresa,
            a.empresa,
            a.sigla,
            a.meses_con_pet,
            a.inicio_idx,
            CAST((a.inicio_idx - 1) // 12 AS INTEGER) AS anio_inicio,
            CAST(((a.inicio_idx - 1) % 12) + 1 AS INTEGER) AS mes_inicio,
            CASE
                WHEN a.meses_con_pet = 0 THEN 'sin_prod_pet'
                WHEN w.n_ganadores = 1 AND w.tipos_top = 'Petrolífero' THEN 'petrolifero_predominante'
                WHEN w.n_ganadores > 1 AND w.incluye_pet THEN 'empate_con_petrolifero'
                ELSE 'otro_tipo_predominante'
            END AS clase_pozo
        FROM all_stats a
        LEFT JOIN winners w USING (idpozo)
        """
    )

    stages_cond = "AND COALESCE(etapas, 0) > 0" if cfg.require_positive_stages else ""

    con.execute(
        f"""
        CREATE OR REPLACE TABLE wells_window AS
        SELECT
            w.idpozo,
            w.area,
            w.idempresa,
            w.empresa,
            w.sigla,
            w.anio_inicio,
            w.mes_inicio,
            w.inicio_idx,
            (w.anio_inicio <= {cfg.full_24m_end_year}) AS has_full_24m,
            (f.idpozo IS NOT NULL) AS cruza_frac,
            COALESCE(f.n_frac_rows, 0) AS n_frac_rows,
            f.long_rama_m,
            f.etapas,
            f.arena_tn,
            f.agua_iny_m3,
            CASE
                WHEN f.idpozo IS NULL THEN 'no_cruza_adjiv'
                WHEN f.long_rama_m < {cfg.min_lateral_m} THEN 'rama_menor_umbral'
                WHEN { 'TRUE' if not cfg.require_positive_stages else 'COALESCE(f.etapas, 0) > 0' } THEN 'incluido'
                ELSE 'sin_etapas'
            END AS estado_filtro
        FROM well_class w
        LEFT JOIN frac_dedup f USING (idpozo)
        WHERE w.clase_pozo = 'petrolifero_predominante'
          AND w.anio_inicio BETWEEN {cfg.start_year} AND {cfg.end_year}
        """
    )

    con.execute(
        f"""
        CREATE OR REPLACE TABLE wells_selected AS
        SELECT *
        FROM wells_window
        WHERE cruza_frac
          AND long_rama_m >= {cfg.min_lateral_m}
          {stages_cond}
        """
    )

    # Panel calendario con mes_efectivo = 0..max_effective_month
    # - 2021-2024: grilla completa 0..24
    # - 2025: grilla 0..11 (primer año calendario completo; no se mezcla en M12..M24)
    con.execute(
        f"""
        CREATE OR REPLACE TABLE well_panel AS
        WITH grilla AS (
            SELECT
                w.idpozo,
                w.area,
                w.idempresa,
                w.anio_inicio,
                w.mes_inicio,
                w.has_full_24m,
                w.long_rama_m,
                w.etapas,
                w.arena_tn,
                w.agua_iny_m3,
                g.mes_efectivo,
                (w.inicio_idx + g.mes_efectivo) AS ym_idx,
                CAST(((w.inicio_idx + g.mes_efectivo) - 1) // 12 AS INTEGER) AS anio_cal,
                CAST((((w.inicio_idx + g.mes_efectivo) - 1) % 12) + 1 AS INTEGER) AS mes_cal
            FROM wells_selected w
            CROSS JOIN UNNEST(
                generate_series(
                    0,
                    CASE WHEN w.has_full_24m THEN {cfg.max_effective_month} ELSE 11 END
                )
            ) AS g(mes_efectivo)
            WHERE (w.inicio_idx + g.mes_efectivo) <= {dataset_max_idx}
        ),
        obs AS (
            SELECT
                idpozo,
                anio * 12 + mes AS ym_idx,
                prod_pet,
                prod_gas,
                prod_agua,
                day(last_day(make_date(anio, mes, 1))) AS dias_mes
            FROM form_prod
        )
        SELECT
            g.idpozo,
            g.area,
            g.idempresa,
            g.anio_inicio,
            g.mes_inicio,
            g.has_full_24m,
            g.long_rama_m,
            g.etapas,
            g.arena_tn,
            g.agua_iny_m3,
            g.mes_efectivo,
            g.anio_cal,
            g.mes_cal,
            day(last_day(make_date(g.anio_cal, g.mes_cal, 1))) AS dias_mes,
            o.prod_pet,
            o.prod_gas,
            o.prod_agua,
            (o.prod_pet IS NULL) AS es_fila_faltante,
            (o.prod_pet IS NOT NULL AND o.prod_pet = 0) AS es_cero_reportado,
            o.prod_pet / day(last_day(make_date(g.anio_cal, g.mes_cal, 1))) AS q_m3d,
            (o.prod_pet / day(last_day(make_date(g.anio_cal, g.mes_cal, 1)))) * {M3_TO_BBL} AS q_bbld,
            ((o.prod_pet / day(last_day(make_date(g.anio_cal, g.mes_cal, 1)))) * {M3_TO_BBL})
                / (g.long_rama_m / 1000.0) AS q_bbld_por_1000m,
            ((o.prod_pet / day(last_day(make_date(g.anio_cal, g.mes_cal, 1)))) * {M3_TO_BBL})
                / g.etapas AS q_bbld_por_etapa
        FROM grilla g
        LEFT JOIN obs o
          ON g.idpozo = o.idpozo AND g.ym_idx = o.ym_idx
        """
    )

    # Recopilar métricas del embudo y control de calidad
    total_pozos_csv, total_filas_csv = con.execute(
        "SELECT COUNT(DISTINCT idpozo), COUNT(*) FROM raw_prod"
    ).fetchone()
    pozos_form, filas_form = con.execute(
        "SELECT COUNT(DISTINCT idpozo), COUNT(*) FROM form_prod"
    ).fetchone()
    clases = dict(con.execute("SELECT clase_pozo, COUNT(*) FROM well_class GROUP BY 1").fetchall())
    window_counts = dict(con.execute("SELECT estado_filtro, COUNT(*) FROM wells_window GROUP BY 1").fetchall())
    n_selected, n_full_24m, n_2025, n_multi_frac = con.execute(
        """
        SELECT
            COUNT(*),
            COUNT(*) FILTER (WHERE has_full_24m),
            COUNT(*) FILTER (WHERE NOT has_full_24m),
            COUNT(*) FILTER (WHERE n_frac_rows > 1)
        FROM wells_selected
        """
    ).fetchone()

    multi_frac_wells = con.execute(
        """
        SELECT idpozo, anio_inicio, area, n_frac_rows, ROUND(long_rama_m, 1), etapas
        FROM wells_selected
        WHERE n_frac_rows > 1
        ORDER BY anio_inicio, idpozo
        """
    ).fetchall()

    missing_summary = con.execute(
        """
        SELECT
            COUNT(*) AS pozo_meses_esperados,
            COUNT(*) FILTER (WHERE es_fila_faltante) AS filas_faltantes,
            COUNT(DISTINCT idpozo) FILTER (WHERE es_fila_faltante) AS pozos_con_faltantes,
            COUNT(*) FILTER (WHERE es_cero_reportado) AS ceros_reportados
        FROM well_panel
        """
    ).fetchone()

    missing_by_cal = con.execute(
        """
        SELECT printf('%04d-%02d', anio_cal, mes_cal) AS periodo, COUNT(*)
        FROM well_panel
        WHERE es_fila_faltante
        GROUP BY anio_cal, mes_cal
        ORDER BY 2 DESC, 1
        """
    ).fetchall()

    return {
        "dataset_min_ym": dataset_min_ym,
        "dataset_max_ym": dataset_max_ym,
        "total_pozos_csv": total_pozos_csv,
        "total_filas_csv": total_filas_csv,
        "pozos_form": pozos_form,
        "filas_form": filas_form,
        "clases_form": clases,
        "window_counts": window_counts,
        "n_selected": n_selected,
        "n_full_24m": n_full_24m,
        "n_2025": n_2025,
        "n_multi_frac": n_multi_frac,
        "multi_frac_wells": multi_frac_wells,
        "missing_summary": missing_summary,
        "missing_by_cal": missing_by_cal,
    }
