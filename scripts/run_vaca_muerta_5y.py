"""Pipeline CLI de CapIV-Toolkit: Vaca Muerta (últimos 5 años, 2021–2025).

Arg Energy Lab — Ventana M0–M23 (24 meses exactos), revisión de casos atípicos (conservados),
sensibilidad de Arps/EUR (b <= 1.0 vs. b <= 1.5, 12m vs. 24m), 4 gráficos 1600×900 px y reporte técnico.
"""

from __future__ import annotations

import csv
from pathlib import Path
import sys

import duckdb
import numpy as np


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from capiv_toolkit import (  # noqa: E402
    ArpsFitResult,
    IngestConfig,
    compute_area_ranking_180d,
    compute_type_curves,
    compute_well_180d,
    fit_arps_sensitivity,
    load_and_join_capiv,
)
from capiv_toolkit.plots import (  # noqa: E402
    plot_area_ranking_dual,
    plot_arps_and_eur,
    plot_scatter_rama_vs_180d,
    plot_type_curves_top_areas,
)


DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"

PROD_CSV = DATA_DIR / "produccion_de_pozos_de_gas_y_petroleo_no_convencional_213.csv"
FRAC_CSV = DATA_DIR / "datos_de_fractura_de_pozos_de_hidrocarburos_adjunto_iv_actualizacion_diaria_208.csv"

FECHA_DESCARGA = "2026-12-26"
MIN_WELLS_AREA = 20
D_MIN_ANNUAL = 0.07
HORIZON_MONTHS = 360


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def audit_special_wells(con: duckdb.DuckDBPyConnection) -> dict:
    """Audita el pozo 164941 y los pozos con < 10 kbbl en 180 días (sin borrarlos)."""
    frac_164941_cols = [d[0] for d in con.execute("SELECT * FROM raw_frac LIMIT 0").description]
    frac_164941 = [
        dict(zip(frac_164941_cols, r))
        for r in con.execute("SELECT * FROM raw_frac WHERE idpozo = 164941").fetchall()
    ]
    prod_164941 = con.execute(
        """
        SELECT anio, mes, ROUND(prod_pet, 2), ROUND(prod_gas, 2), area, idempresa, sigla
        FROM raw_prod
        WHERE idpozo = 164941
        ORDER BY anio, mes
        LIMIT 12
        """
    ).fetchall()
    w164941_180d = con.execute(
        """
        SELECT idpozo, sigla, area, long_rama_m, etapas, cum_180d_kbbl, cum_180d_kbbl_1000m
        FROM pozos_180d_rama
        JOIN wells_selected USING (idpozo, area, long_rama_m, etapas)
        WHERE idpozo = 164941
        """
    ).fetchone()

    pad_mate_164942 = con.execute(
        """
        SELECT idpozo, long_rama_m, etapas, cum_180d_kbbl, cum_180d_kbbl_1000m
        FROM pozos_180d_rama
        WHERE idpozo = 164942
        """
    ).fetchone()

    low_10_kbbl = con.execute(
        """
        SELECT
            p.idpozo,
            w.sigla,
            p.anio_inicio,
            p.area,
            p.idempresa,
            p.long_rama_m,
            p.etapas,
            p.cum_180d_kbbl,
            (SELECT COUNT(*) FROM well_panel wp WHERE wp.idpozo = p.idpozo AND wp.mes_efectivo BETWEEN 0 AND 5 AND wp.prod_pet = 0) AS zeros_180d,
            (SELECT COUNT(*) FROM raw_prod rp WHERE rp.idpozo = p.idpozo AND rp.prod_pet = 0) AS zeros_hist,
            (SELECT string_agg(DISTINCT tipopozo, ' | ') FROM raw_prod rp WHERE rp.idpozo = p.idpozo) AS tipos
        FROM pozos_180d_rama p
        JOIN wells_selected w USING (idpozo)
        WHERE p.cum_180d_kbbl < 10.0
        ORDER BY p.cum_180d_kbbl ASC
        """
    ).fetchall()

    # Sensibilidad del scatter rama vs. acumulada M0-M5 con y sin idpozo = 164941 (sin borrar)
    def _ols(rows_sub: list[dict]) -> tuple[int, float, float]:
        xs = np.array([r["long_rama_m"] for r in rows_sub], dtype=float)
        ys = np.array([r["cum_180d_kbbl"] for r in rows_sub], dtype=float)
        slope, _inter = np.polyfit(xs, ys, 1)
        r_corr = float(np.corrcoef(xs, ys)[0, 1])
        return len(rows_sub), r_corr, float(slope * 1000.0)

    p180_rows = [
        dict(zip(["idpozo", "long_rama_m", "cum_180d_kbbl"], r))
        for r in con.execute("SELECT idpozo, long_rama_m, cum_180d_kbbl FROM pozos_180d_rama").fetchall()
    ]
    scatter_con_164941 = _ols(p180_rows)
    scatter_sin_164941 = _ols([r for r in p180_rows if r["idpozo"] != 164941])

    return {
        "frac_164941": frac_164941,
        "prod_164941": prod_164941,
        "w164941_180d": w164941_180d,
        "pad_mate_164942": pad_mate_164942,
        "low_10_kbbl": low_10_kbbl,
        "scatter_con_164941": scatter_con_164941,
        "scatter_sin_164941": scatter_sin_164941,
    }


def write_technical_report(
    out_path: Path,
    ingest_meta: dict,
    wells_180d: dict,
    ranking_180d: list[dict],
    arps_summary: list[dict],
    scatter_stats: dict,
    special_audit: dict,
) -> None:
    cl = ingest_meta["clases_form"]
    wc = ingest_meta["window_counts"]
    ms = ingest_meta["missing_summary"]

    lines: list[str] = [
        "# Reporte técnico — CapIV-Toolkit (Vaca Muerta, cohortes 2021–2025)",
        "",
        "**Fuentes oficiales:** Secretaría de Energía (`datos.energia.gob.ar`, Cap. IV No Convencional + Adjunto IV Fracturas)  ",
        f"**Fecha de descarga:** {FECHA_DESCARGA}  ",
        f"**Rango temporal del CSV:** `{ingest_meta['dataset_min_ym']}` a `{ingest_meta['dataset_max_ym']}`  ",
        "**Ventana de 24 meses exactos:** **`M0–M23`** (`M0` = primer mes calendario con `prod_pet > 0`).",
        "",
        "---",
        "",
        "## 1. Embudo de selección y control de calidad",
        "",
        "| Paso | Pozos | Notas |",
        "| :--- | ---: | :--- |",
        f"| Total CSV Producción No Convencional | {ingest_meta['total_pozos_csv']:,} | {ingest_meta['total_filas_csv']:,} filas mensuales |",
        f"| Formación `'vaca muerta'` | {ingest_meta['pozos_form']:,} | {ingest_meta['filas_form']:,} filas |",
        f"| Descartados: sin `prod_pet > 0` | -{cl.get('sin_prod_pet', 0):,} | Nunca produjeron petróleo |",
        f"| Descartados: otro `tipopozo` predominante | -{cl.get('otro_tipo_predominante', 0):,} | Mayoría no `'Petrolífero'` |",
        f"| Descartados: empate exacto con `'Petrolífero'` | -{cl.get('empate_con_petrolifero', 0):,} | Ambigüedad |",
        f"| Ventana 2021–2025: no cruzan Adjunto IV | -{wc.get('no_cruza_adjiv', 0):,} | Ausentes en Adjunto IV |",
        f"| Ventana 2021–2025: rama `< 500 m` | -{wc.get('rama_menor_umbral', 0):,} | Verticales o ramas cortas |",
        f"| Ventana 2021–2025: sin etapas `> 0` | -{wc.get('sin_etapas', 0):,} | `cantidad_fracturas <= 0` |",
        f"| **Retenidos 2021–2025 (total)** | **{ingest_meta['n_selected']:,}** | **{ingest_meta['n_full_24m']:,}** con ventana `M0–M23` (`2021–2024`) + **{ingest_meta['n_2025']:,}** de `2025` (`M0–M11`) |",
        f"| Pozos con 180d completos (`M0–M5` observados) | **{wells_180d['n_completos']:,}** | Excluidos por falta de ≥1 fila: {wells_180d['n_excluidos_faltante']} |",
        "",
        f"- **Pozos con más de 1 fila en Adjunto IV (deduplicados por mayor longitud de rama):** **{ingest_meta['n_multi_frac']}**.",
        f"- **Filas calendario faltantes en el panel `M0–M23` / `M0–M11`:** **{ms[1]}** (en **{ms[2]}** pozos de **{ms[0]:,}** pozo-meses = **{100.0 * ms[1] / ms[0]:.2f}%**). No se rellenan con `0` ni se interpolan.",
        f"- **Ceros reportados (`prod_pet = 0`):** **{ms[3]:,}** filas (incluidas como `0`).",
        f"- **Meses calendario con faltantes en los archivos descargados:** "
        + (", ".join(f"`{per}` ({cnt})" for per, cnt in ingest_meta["missing_by_cal"]) if ingest_meta["missing_by_cal"] else "ninguno")
        + ".",
        "",
        "### Pozos retenidos con 2 filas en Adjunto IV",
        "",
        "| `idpozo` | Cohorte | Área | Filas | Rama usada (`m`) | Etapas usadas |",
        "| :--- | ---: | :--- | ---: | ---: | ---: |",
    ]
    for ip, ai, ar, nf, lm, et in ingest_meta["multi_frac_wells"]:
        lines.append(f"| `{ip}` | {ai} | {ar} | {nf} | {lm:,.1f} | {et} |")

    # Sección 2: Casos atípicos documentados (164941 y < 10 kbbl en 180 días, conservados)
    f41 = special_audit["frac_164941"]
    w41 = special_audit["w164941_180d"]
    p42 = special_audit["pad_mate_164942"]
    lines.extend(
        [
            "",
            "---",
            "",
            "## 2. Casos atípicos documentados *(conservados en el dataset)*",
            "",
            "### A) Pozo `164941` (`VIS.Nq.BPO-2801(h)`, Bajada del Palo Oeste)",
            "",
            f"- **Filas en Adjunto IV:** **{len(f41)}** (sin duplicados).",
        ]
    )
    for row in f41:
        arena_m = row["arena_tn"] / row["long_m"] if row["long_m"] else 0.0
        lines.append(
            f"  - `long_m = {row['long_m']:,.1f} m`, `etapas = {row['etapas']}`, `arena = {row['arena_tn']:,.1f} tn` "
            f"(**{arena_m:.2f} tn/m**), `agua_iny = {row['agua_iny_m3']:,.1f} m³`, "
            f"`fecha_inicio_fractura = {row['fecha_inicio_fractura']}`, `fecha_data = {str(row['fecha_data'])[:10]}`."
        )
    if w41:
        lines.append(
            f"- **Producción acumulada `M0–M5` (Cap. IV):** **{w41[5]:.1f} kbbl** "
            f"(→ **{w41[6]:.1f} kbbl / 1.000 m** con la rama declarada de `{w41[3]:,.0f} m`)."
        )
    if p42:
        lines.append(
            f"- **Referencia de comparación en el mismo yacimiento (`idpozo = 164942`):** rama `{p42[1]:,.0f} m`, "
            f"`{p42[2]}` etapas, `M0–M5 = {p42[3]:.1f} kbbl` (**{p42[4]:.1f} kbbl / 1.000 m**). "
            "La diferencia en el indicador normalizado proviene del valor de rama reportado para `164941` (`1.116 m` vs. `3.220 m` con un acumulado absoluto similar). "
            "No se supone la causa y el pozo se conserva en el dataset."
        )

    lines.extend(
        [
            "",
            "Primeros meses de `164941` en Cap. IV:",
            "",
            "| Año-Mes | `prod_pet` (`m³`) | `prod_gas` (`km³`) | Área | Empresa |",
            "| :--- | ---: | ---: | :--- | :--- |",
        ]
    )
    for y, m, pp, pg, ar, emp, _sig in special_audit["prod_164941"][:8]:
        lines.append(f"| `{y}-{m:02d}` | {pp:,.2f} | {pg:,.2f} | {ar} | `{emp}` |")

    lines.extend(
        [
            "",
            "### B) Pozos con menos de `10 kbbl` acumulados en `M0–M5` *(conservados)*",
            "",
            "| `idpozo` | Sigla | Cohorte | Área | Emp. | Rama (`m`) | Etapas | `M0–M5` (`kbbl`) | Ceros en `M0–M5` | Ceros totales |",
            "| :--- | :--- | ---: | :--- | :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for ip, sig, ai, ar, emp, lm, et, kb, z6, zt, _tp in special_audit["low_10_kbbl"]:
        lines.append(
            f"| `{ip}` | `{sig}` | {ai} | {ar} | `{emp}` | {lm:,.0f} | {et} | **{kb:.2f}** | {z6} | {zt} |"
        )
    lines.append("")
    lines.append("*(Todos los pozos anteriores se conservan en los cálculos.)*")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Ranking de áreas — primeros 6 meses (`M0–M5`, `2021–2025`, `n ≥ 20`)",
            "",
            "| Área | `n` (180d) | `n` (24m) | Med. rama (`m`) | Med. etapas | `m`/etapa | Med. 180d (`kbbl`) | Med. `kbbl / 1.000 m` | Med. `bbl / etapa` |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in ranking_180d:
        lines.append(
            f"| {r['area']} | {r['n_pozos_180d']} | {r['n_pozos_24m']} | {r['med_rama_m']:,.0f} | "
            f"{r['med_etapas']:,.0f} | {r['med_m_por_etapa']:.1f} | {r['med_cum180_kbbl']:.1f} | "
            f"**{r['med_cum180_kbbl_1000m']:.2f}** | **{r['med_cum180_bbl_etapa']:,.0f}** |"
        )

    sc_con = special_audit["scatter_con_164941"]
    sc_sin = special_audit["scatter_sin_164941"]
    lines.extend(
        [
            "",
            f"*Relación longitud de rama vs. acumulada `M0–M5` (`n = {scatter_stats['n_wells']:,}` pozos):* "
            f"correlación Pearson **`r = {scatter_stats['r_corr']:.2f}`**, pendiente lineal **`+{scatter_stats['slope_kbbl_per_1000m']:.1f} kbbl`** por cada **`+1.000 m`** de rama.",
            "",
            "#### Sensibilidad del Gráfico 2 (con y sin `idpozo = 164941`, sin modificar el gráfico principal)",
            "",
            "| Muestra | `n` pozos | Correlación `r` | Pendiente (`kbbl / +1.000 m`) |",
            "| :--- | ---: | ---: | ---: |",
            f"| **Con `164941` (principal)** | {sc_con[0]:,} | **{sc_con[1]:.3f}** | **+{sc_con[2]:.1f}** |",
            f"| Sin `164941` (sensibilidad) | {sc_sin[0]:,} | {sc_sin[1]:.3f} | +{sc_sin[2]:.1f} |",
            f"| Diferencia (`sin − con`) | {sc_sin[0]-sc_con[0]:+d} | {sc_sin[1]-sc_con[1]:+.3f} | {sc_sin[2]-sc_con[2]:+.1f} |",
            "",
            "---",
            "",
            "## 4. Sensibilidad de EUR (Arps) — `M0–M23` vs. `M0–M11` y `b ≤ 1,0` vs. `b ≤ 1,5`",
            "",
            f"*Modelos evaluados sobre la curva P50 por `1.000 m` de rama (`D_min = {D_MIN_ANNUAL*100:.0f}%/año` nominal, horizonte `360` meses). Tabla ordenada por **`n` (cantidad de pozos)**, no por EUR, porque el resultado cambia fuertemente según `b` y la ventana de ajuste.*",
            "",
            "| Área | `n` (`M0–M23`) | Acum. `M0–M23` (`kbbl/km`) | `b` (`24m, b≤1`) | `R²` (`24m, b≤1`) | `EUR 24m b≤1` | `EUR 12m b≤1` | `EUR 24m b≤1,5` | `EUR 12m b≤1,5` | `Exp 24m` | Rango Hip. (`kbbl/km`) | `% EUR` en `M0–M23` (`24m, b≤1`) |",
            "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :--- | ---: |",
        ]
    )
    for r in arps_summary:
        lines.append(
            f"| {r['area']} | {r['n_pozos_24m']} | {r['cum_24m_kbbl_1000m']:.1f} | "
            f"{r['b_24m_b1']:.2f} | {r['r2_24m_b1']:.3f} | "
            f"**{r['eur_24m_b1_kbbl_1000m']:.1f}** | {r['eur_12m_b1_kbbl_1000m']:.1f} | "
            f"{r['eur_24m_b15_kbbl_1000m']:.1f} | {r['eur_12m_b15_kbbl_1000m']:.1f} | "
            f"{r['eur_24m_exp_kbbl_1000m']:.1f} | **{r['eur_min_hyp_kbbl_1000m']:.0f}–{r['eur_max_hyp_kbbl_1000m']:.0f}** | "
            f"{r['pct_eur_24m_b1']:.1f}% |"
        )

    lines.extend(
        [
            "",
            "*Convención petrolera en curvas tipo:* `P10` = percentil 90 (caso alto), `P50` = mediana, `P90` = percentil 10 (caso bajo).  ",
            "*Aviso:* Los rangos de EUR son ejercicios paramétricos orientativos y **no** constituyen certificación de reservas ni un ranking definitivo.",
        ]
    )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    for p in (PROD_CSV, FRAC_CSV):
        if not p.exists():
            print(f"ERROR: Falta '{p.relative_to(PROJECT_ROOT)}' en data/.", file=sys.stderr)
            return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    cfg = IngestConfig(prod_csv=PROD_CSV, frac_csv=FRAC_CSV, max_effective_month=23)

    con = duckdb.connect()
    try:
        ingest_meta = load_and_join_capiv(con, cfg)
        type_curves = compute_type_curves(con, min_wells=MIN_WELLS_AREA)
        wells_180d = compute_well_180d(con)
        ranking_180d = compute_area_ranking_180d(con, min_wells=MIN_WELLS_AREA)
        special_audit = audit_special_wells(con)
    finally:
        con.close()

    by_area: dict[str, list[dict]] = {}
    for row in type_curves:
        by_area.setdefault(row["area"], []).append(row)

    fits_24m_b1: dict[str, ArpsFitResult] = {}
    arps_summary: list[dict] = []
    for area, rows in by_area.items():
        rows_sorted = sorted(rows, key=lambda r: r["mes_efectivo"])
        months = np.array([r["mes_efectivo"] for r in rows_sorted], dtype=float)
        rates = np.array([r["p50_bbld_1000m"] for r in rows_sorted], dtype=float)
        n_24m = int(max(r["n_pozos"] for r in rows_sorted))

        sens = fit_arps_sensitivity(months, rates, horizon_months=HORIZON_MONTHS, d_min_annual=D_MIN_ANNUAL)
        f_ref = sens.fit_24m_b1
        fits_24m_b1[area] = f_ref
        arps_summary.append(
            {
                "area": area,
                "n_pozos_24m": n_24m,
                "t_peak_month": f_ref.t_peak_month,
                "cum_24m_kbbl_1000m": round(f_ref.cum_24m_kbbl, 2),
                "b_24m_b1": round(f_ref.b_hyp, 3),
                "di_annual_nom_24m_b1": round(f_ref.di_annual_nominal_hyp, 4),
                "r2_24m_b1": round(f_ref.r2_hyp, 4),
                "eur_24m_b1_kbbl_1000m": round(f_ref.eur_hyp_kbbl, 1),
                "eur_12m_b1_kbbl_1000m": round(sens.fit_12m_b1.eur_hyp_kbbl, 1),
                "eur_24m_b15_kbbl_1000m": round(sens.fit_24m_b15.eur_hyp_kbbl, 1),
                "eur_12m_b15_kbbl_1000m": round(sens.fit_12m_b15.eur_hyp_kbbl, 1),
                "eur_24m_exp_kbbl_1000m": round(sens.eur_24m_exp_kbbl, 1),
                "eur_min_hyp_kbbl_1000m": round(sens.eur_min_hyp_kbbl, 1),
                "eur_max_hyp_kbbl_1000m": round(sens.eur_max_hyp_kbbl, 1),
                "pct_eur_24m_b1": round(f_ref.pct_eur_in_24m_hyp, 1),
            }
        )

    # Ordenar por cantidad de pozos (n), NO por EUR
    arps_summary.sort(
        key=lambda r: (0 if r["area"] == "VACA MUERTA (TODAS)" else 1, -r["n_pozos_24m"], r["area"])
    )

    area_counts_24m = [(r["area"], r["n_pozos_24m"]) for r in arps_summary if r["area"] != "VACA MUERTA (TODAS)"]
    top_5_areas = [a for a, _ in area_counts_24m[:5]]

    # Gráfico 4 incluye explícitamente Bajada del Palo Oeste junto a Loma Campana y La Amarga Chica
    fit_areas_plot = ["LOMA CAMPANA", "LA AMARGA CHICA", "BAJADA DEL PALO OESTE"]

    # Exportar CSVs
    write_csv(OUTPUT_DIR / "curvas_tipo_por_area.csv", type_curves)
    write_csv(OUTPUT_DIR / "pozos_180d_rama.csv", wells_180d["rows"])
    write_csv(OUTPUT_DIR / "resumen_areas_arps_eur.csv", arps_summary)

    # Generar 4 gráficos 1600×900 px
    plot_type_curves_top_areas(
        type_curves, top_5_areas, OUTPUT_DIR / "01_curvas_tipo_top_areas_1000m.png", FECHA_DESCARGA
    )
    scatter_stats = plot_scatter_rama_vs_180d(
        wells_180d["rows"], OUTPUT_DIR / "02_scatter_rama_vs_acum180d.png", FECHA_DESCARGA
    )
    plot_area_ranking_dual(
        ranking_180d, OUTPUT_DIR / "03_ranking_areas_1000m_y_etapa.png", FECHA_DESCARGA
    )
    plot_arps_and_eur(
        type_curves,
        arps_summary,
        fits_24m_b1,
        fit_areas_plot,
        OUTPUT_DIR / "04_arps_ajuste_y_eur_areas.png",
        FECHA_DESCARGA,
    )

    write_technical_report(
        OUTPUT_DIR / "reporte_tecnico.md",
        ingest_meta,
        wells_180d,
        ranking_180d,
        arps_summary,
        scatter_stats,
        special_audit,
    )

    print("=== CAPIV-TOOLKIT — VACA MUERTA 5 AÑOS (M0–M23 + SENSIBILIDAD ARPS) ===")
    print(f"Pozos retenidos 2021-2025: {ingest_meta['n_selected']} (M0-M23: {ingest_meta['n_full_24m']} | 2025: {ingest_meta['n_2025']})")
    print(f"Pozos 180d completos: {wells_180d['n_completos']} | Pozos < 10 kbbl documentados (conservados): {len(special_audit['low_10_kbbl'])}")
    sc_con = special_audit["scatter_con_164941"]
    sc_sin = special_audit["scatter_sin_164941"]
    print(f"Scatter con 164941: n={sc_con[0]}, r={sc_con[1]:.3f}, slope=+{sc_con[2]:.1f} kbbl / +1.000 m")
    print(f"Scatter sin 164941: n={sc_sin[0]}, r={sc_sin[1]:.3f}, slope=+{sc_sin[2]:.1f} kbbl / +1.000 m")
    print("Arps sensitivity (ordenado por n):")
    for r in arps_summary:
        print(
            f"  {r['area']:25s} | n={r['n_pozos_24m']:3d} | b={r['b_24m_b1']:.2f} | "
            f"R2={r['r2_24m_b1']:.3f} | 24m_b1={r['eur_24m_b1_kbbl_1000m']:5.1f} | "
            f"rango={r['eur_min_hyp_kbbl_1000m']:.0f}-{r['eur_max_hyp_kbbl_1000m']:.0f} | "
            f"exp={r['eur_24m_exp_kbbl_1000m']:5.1f} | %M0-M23={r['pct_eur_24m_b1']:4.1f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
