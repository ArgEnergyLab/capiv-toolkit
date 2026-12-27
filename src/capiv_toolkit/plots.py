"""Visualizaciones oscuras 1600×900 px estilo Arg Energy Lab."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
import numpy as np

from .arps import ArpsFitResult, arps_exponential, arps_modified_hyperbolic


BG_COLOR = "#0E1B2A"
CARD_COLOR = "#132336"
TEXT_PRIMARY = "#FFFFFF"
TEXT_SECONDARY = "#CBD5E1"
TEXT_MUTED = "#94A3B8"
GRID_COLOR = "#94A3B8"
SIGNATURE_TEXT = "@ArgEnergyLab on X.com"

AREA_PALETTE = [
    "#22C55E",  # verde
    "#38BDF8",  # celeste
    "#F59E0B",  # ámbar
    "#FB7185",  # coral
    "#A78BFA",  # violeta claro
]


def _setup_rc() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "figure.facecolor": BG_COLOR,
            "axes.facecolor": BG_COLOR,
        }
    )


def _fmt_es(value: float, _pos: int) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def _add_footer(fig: plt.Figure, left_text: str, right_x: float) -> None:
    fig.text(
        0.055,
        0.042,
        left_text,
        color=TEXT_MUTED,
        fontsize=11.0,
        ha="left",
        va="bottom",
    )
    fig.text(
        right_x,
        0.042,
        SIGNATURE_TEXT,
        color=TEXT_SECONDARY,
        alpha=0.85,
        fontsize=11.0,
        ha="right",
        va="bottom",
    )


def _short_area_name(name: str) -> str:
    replacements = {
        "BAJADA DEL PALO OESTE": "Bajada del Palo O.",
        "COIRON AMARGO SUR OESTE": "Coirón Amargo SO",
        "AGUADA DEL CHAÑAR": "Aguada del Chañar",
        "LINDERO ATRAVESADO": "Lindero Atravesado",
        "LA AMARGA CHICA": "La Amarga Chica",
        "LOMA CAMPANA": "Loma Campana",
        "BANDURRIA SUR": "Bandurria Sur",
        "CRUZ DE LORENA": "Cruz de Lorena",
        "MATA MORA NORTE": "Mata Mora Norte",
        "SIERRAS BLANCAS": "Sierras Blancas",
        "EL TRAPIAL ESTE": "El Trapial Este",
        "BAJADA DEL PALO ESTE": "Bajada del Palo E.",
        "LA ANGOSTURA SUR I": "La Angostura Sur I",
        "RINCON DE ARANDA": "Rincón de Aranda",
        "COIRON AMARGO SUR ESTE": "Coirón Amargo SE",
    }
    return replacements.get(name, name.title())


def _separate_labels(targets: list[tuple[str, float]], min_sep: float, y_min: float, y_max: float) -> dict[str, float]:
    ordered = sorted(targets, key=lambda x: x[1])
    ys = [y for _, y in ordered]
    for i in range(1, len(ys)):
        if ys[i] - ys[i - 1] < min_sep:
            ys[i] = ys[i - 1] + min_sep
    if ys[-1] > y_max:
        ys[-1] = y_max
        for i in range(len(ys) - 2, -1, -1):
            if ys[i + 1] - ys[i] < min_sep:
                ys[i] = ys[i + 1] - min_sep
    if ys[0] < y_min:
        ys[0] = y_min
        for i in range(1, len(ys)):
            if ys[i] - ys[i - 1] < min_sep:
                ys[i] = ys[i - 1] + min_sep
    return {k: y for (k, _), y in zip(ordered, ys)}


def plot_type_curves_top_areas(
    type_curves: list[dict],
    top_areas: list[str],
    out_path: Path,
    fecha_descarga: str,
) -> None:
    """Gráfico 1: Curvas tipo P50 (/1.000 m) top 5 áreas + banda P10–P90 de Vaca Muerta."""
    _setup_rc()
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)

    # Agrupar por área
    by_area: dict[str, list[dict]] = {}
    for row in type_curves:
        by_area.setdefault(row["area"], []).append(row)

    # Banda P10–P90 del benchmark Vaca Muerta (convención petrolera: P10=alto, P90=bajo)
    vm_rows = sorted(by_area["VACA MUERTA (TODAS)"], key=lambda r: r["mes_efectivo"])
    vm_m = np.array([r["mes_efectivo"] for r in vm_rows], dtype=float)
    vm_p10 = np.array([r["p10_bbld_1000m"] for r in vm_rows], dtype=float)
    vm_p50 = np.array([r["p50_bbld_1000m"] for r in vm_rows], dtype=float)
    vm_p90 = np.array([r["p90_bbld_1000m"] for r in vm_rows], dtype=float)

    ax.fill_between(
        vm_m,
        vm_p90,
        vm_p10,
        color="#64748B",
        alpha=0.18,
        label="Banda P10–P90 Vaca Muerta",
        zorder=1,
    )
    ax.plot(
        vm_m,
        vm_p50,
        color="#E2E8F0",
        linestyle="--",
        linewidth=2.1,
        alpha=0.75,
        zorder=2,
    )

    end_targets: list[tuple[str, float]] = []
    meta_by_area: dict[str, tuple[str, float, int]] = {}
    for idx, area in enumerate(top_areas):
        rows = sorted(by_area[area], key=lambda r: r["mes_efectivo"])
        m = np.array([r["mes_efectivo"] for r in rows], dtype=float)
        p50 = np.array([r["p50_bbld_1000m"] for r in rows], dtype=float)
        n_min = min(r["n_pozos"] for r in rows)
        n_max = max(r["n_pozos"] for r in rows)
        color = AREA_PALETTE[idx % len(AREA_PALETTE)]

        ax.plot(m, p50, color=color, linewidth=3.4, solid_capstyle="round", zorder=4 + idx)
        ax.scatter([m[-1]], [p50[-1]], color=color, s=58, edgecolors=BG_COLOR, linewidths=1.1, zorder=10)
        end_targets.append((area, float(p50[-1])))
        n_txt = f"n={n_max}" if n_min == n_max else f"n={n_min}–{n_max}"
        meta_by_area[area] = (color, float(p50[-1]), n_max)
        _ = n_txt

    # Agregar también etiqueta discreta para banda P10/P90
    ymax = max(float(np.max(vm_p10)) * 1.08, 620.0)
    ax.set_xlim(-0.3, 29.8)
    ax.set_ylim(0, ymax)
    ax.set_xticks([0, 3, 6, 9, 12, 15, 18, 21, 23])
    ax.yaxis.set_major_formatter(FuncFormatter(_fmt_es))

    ax.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=14, length=0, pad=10)
    ax.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=14, length=0, pad=10)
    ax.grid(axis="y", color=GRID_COLOR, alpha=0.18, linewidth=1.0, zorder=0)
    for sp in ax.spines.values():
        sp.set_visible(False)

    ax.set_xlabel("Mes de producción efectiva (M0–M23; M0 = primer mes parcial con prod_pet > 0)", color=TEXT_SECONDARY, fontsize=14.2, labelpad=11)
    ax.set_ylabel("Barriles/día por cada 1.000 m de rama", color=TEXT_SECONDARY, fontsize=14.5, labelpad=12)

    # Anotaciones P10 y P90 de la banda global en zona despejada (sin cruzarse con etiquetas de áreas)
    p10_idx = min(14, len(vm_p10) - 1)
    ax.text(14.0, float(vm_p10[p10_idx]) + 18.0, "VM P10 (percentil 90, caso alto)", color="#94A3B8", fontsize=11.5, va="bottom", ha="center", alpha=0.92)
    ax.text(23.50, float(vm_p90[-1]), "VM P90 (bajo)", color="#94A3B8", fontsize=11.2, va="center", ha="left", alpha=0.92)

    # Etiquetas directas separadas para las 5 áreas con más pozos (por encima de P90, sin pisar nada)
    y_lbls = _separate_labels(
        end_targets,
        min_sep=ymax * 0.068,
        y_min=float(vm_p90[-1]) + ymax * 0.075,
        y_max=ymax * 0.56,
    )
    for area in top_areas:
        color, y_end, n_max = meta_by_area[area]
        y_l = y_lbls[area]
        if abs(y_l - y_end) > 6.0:
            ax.plot([23.16, 23.42], [y_end, y_l], color=color, alpha=0.65, linewidth=1.2, zorder=3)
        ax.text(
            23.50,
            y_l,
            f"{_short_area_name(area)} (n={n_max})",
            color=color,
            fontsize=13.2,
            fontweight="bold",
            va="center",
            ha="left",
            zorder=11,
        )

    fig.text(0.055, 0.918, "Vaca Muerta: curvas tipo P50 por cada 1.000 m de rama", color=TEXT_PRIMARY, fontsize=25.5, fontweight="bold", ha="left", va="top")
    fig.text(
        0.055,
        0.854,
        "5 áreas con más pozos con ventana completa M0–M23 (cohortes 2021–2024, rama ≥ 500 m)  •  Banda gris: P10–P90 Vaca Muerta",
        color=TEXT_SECONDARY,
        fontsize=14.6,
        ha="left",
        va="top",
    )
    _add_footer(
        fig,
        f"Fuente: Secretaría de Energía (datos.energia.gob.ar, Cap. IV + Adj. IV)  •  Descarga: {fecha_descarga}  •  "
        "Convención petrolera: P10=alto, P90=bajo",
        right_x=0.968,
    )
    fig.subplots_adjust(left=0.082, right=0.968, top=0.785, bottom=0.155)
    fig.savefig(out_path, dpi=100, facecolor=BG_COLOR)
    plt.close(fig)


def plot_scatter_rama_vs_180d(
    well_180d_rows: list[dict],
    out_path: Path,
    fecha_descarga: str,
) -> dict[str, float]:
    """Gráfico 2: Scatter longitud de rama vs. petróleo acumulado 180 días (kbbl)."""
    _setup_rc()
    fig, ax = plt.subplots(figsize=(16, 9), dpi=100)

    x = np.array([r["long_rama_m"] for r in well_180d_rows], dtype=float)
    y = np.array([r["cum_180d_kbbl"] for r in well_180d_rows], dtype=float)
    yrs = np.array([r["anio_inicio"] for r in well_180d_rows], dtype=int)

    year_colors = {
        2021: "#38BDF8",
        2022: "#818CF8",
        2023: "#22C55E",
        2024: "#F59E0B",
        2025: "#FB7185",
    }
    for yr in sorted(year_colors):
        mask = yrs == yr
        if np.any(mask):
            ax.scatter(
                x[mask],
                y[mask],
                s=34,
                alpha=0.50,
                color=year_colors[yr],
                edgecolors="none",
                label=f"{yr} (n={int(np.sum(mask))})",
                zorder=2,
            )

    # Regresión lineal OLS
    slope, intercept = np.polyfit(x, y, 1)
    r_corr = float(np.corrcoef(x, y)[0, 1])
    x_line = np.linspace(float(np.min(x)), float(np.max(x)), 100)
    ax.plot(x_line, slope * x_line + intercept, color="#FFFFFF", linewidth=2.6, linestyle="--", alpha=0.92, zorder=4, label=f"Tendencia (+{slope*1000:.0f} kbbl / +1.000 m)")

    # Medianas por tramo de longitud
    bins = [(1500, 2000), (2000, 2500), (2500, 3000), (3000, 3500), (3500, 5500)]
    bx, by = [], []
    for lo, hi in bins:
        msk = (x >= lo) & (x < hi)
        if np.sum(msk) >= 15:
            bx.append(float(np.median(x[msk])))
            by.append(float(np.median(y[msk])))
    if bx:
        ax.plot(bx, by, color="#FDE047", linewidth=2.5, marker="D", markersize=9, markeredgecolor=BG_COLOR, markeredgewidth=1.0, zorder=5, label="Mediana por tramo")

    ax.set_xlim(min(350.0, float(np.min(x)) * 0.85), float(np.max(x)) * 1.04)
    ax.set_ylim(-12.0, float(np.max(y)) * 1.08)
    ax.xaxis.set_major_formatter(FuncFormatter(_fmt_es))
    ax.yaxis.set_major_formatter(FuncFormatter(_fmt_es))

    ax.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=14, length=0, pad=10)
    ax.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=14, length=0, pad=10)
    ax.grid(axis="y", color=GRID_COLOR, alpha=0.18, linewidth=1.0, zorder=0)
    for sp in ax.spines.values():
        sp.set_visible(False)

    ax.set_xlabel("Longitud de rama horizontal (m)", color=TEXT_SECONDARY, fontsize=14.5, labelpad=11)
    ax.set_ylabel("Petróleo acumulado primeros 6 meses (kbbl)", color=TEXT_SECONDARY, fontsize=14.5, labelpad=12)

    leg = ax.legend(loc="upper right", fontsize=11.4, frameon=True, facecolor=CARD_COLOR, edgecolor="#334155", labelcolor=TEXT_PRIMARY, borderpad=0.7)
    leg.get_frame().set_alpha(0.92)

    # Tarjeta compacta con estadísticos clave
    ax.text(
        0.985,
        0.06,
        f"n = {len(x):,} pozos  •  r = {r_corr:.2f}\nPendiente: +{slope * 1000:.1f} kbbl por +1.000 m",
        transform=ax.transAxes,
        color=TEXT_PRIMARY,
        fontsize=12.8,
        fontweight="bold",
        ha="right",
        va="bottom",
        bbox=dict(boxstyle="round,pad=0.55", facecolor=CARD_COLOR, edgecolor="#334155", alpha=0.92),
    )

    fig.text(0.055, 0.918, "Más rama horizontal = más petróleo en los primeros 6 meses", color=TEXT_PRIMARY, fontsize=25.5, fontweight="bold", ha="left", va="top")
    fig.text(
        0.055,
        0.854,
        "Vaca Muerta, pozos petrolíferos horizontales 2021–2025 (6 meses calendario completos, rama ≥ 500 m)",
        color=TEXT_SECONDARY,
        fontsize=15.0,
        ha="left",
        va="top",
    )
    _add_footer(
        fig,
        f"Fuente: Secretaría de Energía (datos.energia.gob.ar, Cap. IV + Adj. IV)  •  Descarga: {fecha_descarga}  •  "
        "kbbl = miles de barriles",
        right_x=0.962,
    )
    fig.subplots_adjust(left=0.082, right=0.962, top=0.785, bottom=0.155)
    fig.savefig(out_path, dpi=100, facecolor=BG_COLOR)
    plt.close(fig)

    return {"r_corr": r_corr, "slope_kbbl_per_1000m": float(slope * 1000.0), "intercept_kbbl": float(intercept), "n_wells": len(x)}


def plot_area_ranking_dual(
    ranking_rows: list[dict],
    out_path: Path,
    fecha_descarga: str,
) -> None:
    """Gráfico 3: Ranking doble de áreas (acum. 180d por 1.000 m vs. por etapa de fractura)."""
    _setup_rc()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 9), dpi=100, gridspec_kw={"wspace": 0.42})

    # Panel izquierdo: ordenado por kbbl / 1.000 m
    r_len = sorted(ranking_rows, key=lambda r: r["med_cum180_kbbl_1000m"])
    names_1 = [f"{_short_area_name(r['area'])} ({r['n_pozos_180d']})" for r in r_len]
    vals_1 = [r["med_cum180_kbbl_1000m"] for r in r_len]
    bars_1 = ax1.barh(names_1, vals_1, color="#38BDF8", height=0.66, alpha=0.92, zorder=3)
    if bars_1:
        bars_1[-1].set_color("#22C55E")
    vmax_1 = max(vals_1) * 1.22
    ax1.set_xlim(0, vmax_1)
    for b, v in zip(bars_1, vals_1):
        ax1.text(v + vmax_1 * 0.018, b.get_y() + b.get_height() / 2, f"{v:.1f}", color=TEXT_PRIMARY, fontsize=11.0, fontweight="bold", va="center", ha="left")
    ax1.set_title("Por cada 1.000 m de rama (kbbl)", color=TEXT_PRIMARY, fontsize=15.0, fontweight="bold", loc="left", pad=12)

    # Panel derecho: ordenado por bbl / etapa
    r_st = sorted(ranking_rows, key=lambda r: r["med_cum180_bbl_etapa"])
    names_2 = [f"{_short_area_name(r['area'])} ({r['n_pozos_180d']})" for r in r_st]
    vals_2 = [r["med_cum180_bbl_etapa"] for r in r_st]
    bars_2 = ax2.barh(names_2, vals_2, color="#F59E0B", height=0.66, alpha=0.92, zorder=3)
    if bars_2:
        bars_2[-1].set_color("#22C55E")
    vmax_2 = max(vals_2) * 1.22
    ax2.set_xlim(0, vmax_2)
    for b, v in zip(bars_2, vals_2):
        ax2.text(v + vmax_2 * 0.018, b.get_y() + b.get_height() / 2, f"{int(round(v)):,}".replace(",", "."), color=TEXT_PRIMARY, fontsize=11.0, fontweight="bold", va="center", ha="left")
    ax2.set_title("Por etapa de fractura (bbl)", color=TEXT_PRIMARY, fontsize=15.0, fontweight="bold", loc="left", pad=12)

    for ax in (ax1, ax2):
        ax.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=11.0, length=0, pad=8)
        ax.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=11.5, length=0, pad=8)
        ax.grid(axis="x", color=GRID_COLOR, alpha=0.18, linewidth=0.9, zorder=0)
        for sp in ax.spines.values():
            sp.set_visible(False)

    fig.text(0.055, 0.922, "Ranking de áreas en Vaca Muerta (primeros 6 meses)", color=TEXT_PRIMARY, fontsize=25.5, fontweight="bold", ha="left", va="top")
    fig.text(
        0.055,
        0.858,
        "Mediana acumulada (Mes 0–5), cohortes 2021–2025, rama ≥ 500 m  •  Entre paréntesis: pozos (n ≥ 20 por área)",
        color=TEXT_SECONDARY,
        fontsize=14.6,
        ha="left",
        va="top",
    )
    _add_footer(
        fig,
        f"Fuente: Secretaría de Energía (datos.energia.gob.ar, Cap. IV + Adj. IV)  •  Descarga: {fecha_descarga}  •  "
        "Solo pozos con los 6 meses observados",
        right_x=0.965,
    )
    fig.subplots_adjust(left=0.195, right=0.965, top=0.775, bottom=0.125)
    fig.savefig(out_path, dpi=100, facecolor=BG_COLOR)
    plt.close(fig)


def plot_arps_and_eur(
    type_curves: list[dict],
    arps_summary: list[dict],
    fits_by_area: dict[str, ArpsFitResult],
    fit_areas: list[str],
    out_path: Path,
    fecha_descarga: str,
) -> None:
    """Gráfico 4: Ajuste Arps (b ≤ 1,0, M0–M23 → M60) y rango de sensibilidad EUR ordenado por n."""
    _setup_rc()
    fig, (ax_fit, ax_eur) = plt.subplots(
        1, 2, figsize=(16, 9), dpi=100, gridspec_kw={"width_ratios": [1.08, 1.08], "wspace": 0.48}
    )

    by_area: dict[str, list[dict]] = {}
    for row in type_curves:
        by_area.setdefault(row["area"], []).append(row)

    # Panel izquierdo: ajuste Arps M0–M23 -> M60 (b <= 1.0, D_min = 7%/año) incluyendo Bajada del Palo Oeste
    max_q_seen = 0.0
    for idx, area in enumerate(fit_areas):
        rows = sorted(by_area[area], key=lambda r: r["mes_efectivo"])
        m = np.array([r["mes_efectivo"] for r in rows], dtype=float)
        q = np.array([r["p50_bbld_1000m"] for r in rows], dtype=float)
        max_q_seen = max(max_q_seen, float(np.max(q)))
        fit = fits_by_area[area]
        color = AREA_PALETTE[idx % len(AREA_PALETTE)]

        ax_fit.scatter(m, q, color=color, s=34, alpha=0.9, zorder=5)
        t_proj = np.linspace(fit.t_peak_month, 60.0, 180)
        dt = t_proj - float(fit.t_peak_month)
        q_hyp = arps_modified_hyperbolic(dt, fit.qi_hyp, fit.di_monthly_hyp, fit.b_hyp, fit.d_min_annual_nominal / 12.0)
        q_exp = arps_exponential(dt, fit.qi_exp, fit.di_monthly_exp)

        ax_fit.plot(
            t_proj,
            q_hyp,
            color=color,
            linewidth=2.7,
            label=f"{_short_area_name(area)} — b={fit.b_hyp:.2f}, R²={fit.r2_hyp:.3f}",
            zorder=4,
        )
        ax_fit.plot(t_proj, q_exp, color=color, linewidth=1.4, linestyle=":", alpha=0.72, zorder=3)

    ax_fit.plot([], [], color="#CBD5E1", linewidth=1.4, linestyle=":", label="Ajuste exponencial (ref.)")
    ax_fit.set_xlim(-0.5, 61.0)
    ymax_fit = max(max_q_seen * 1.12, 580.0)
    ax_fit.set_ylim(0, ymax_fit)
    ax_fit.axvline(23, color="#64748B", linewidth=1.2, linestyle="--", alpha=0.65)
    ax_fit.text(24.4, ymax_fit * 0.56, "Proyección →", color="#94A3B8", fontsize=10.6, va="center", ha="left")
    ax_fit.set_xticks([0, 12, 23, 36, 48, 60])
    ax_fit.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=12.2, length=0, pad=8)
    ax_fit.tick_params(axis="y", colors=TEXT_SECONDARY, labelsize=12.2, length=0, pad=8)
    ax_fit.grid(axis="y", color=GRID_COLOR, alpha=0.18, linewidth=0.9, zorder=0)
    for sp in ax_fit.spines.values():
        sp.set_visible(False)
    ax_fit.set_xlabel("Mes de producción efectiva", color=TEXT_SECONDARY, fontsize=13.2, labelpad=10)
    ax_fit.set_ylabel("P50 (bbl/d por 1.000 m de rama)", color=TEXT_SECONDARY, fontsize=13.2, labelpad=10)
    ax_fit.set_title("Ajuste Arps b ≤ 1,0 (M0–M23 → M60)", color=TEXT_PRIMARY, fontsize=14.6, fontweight="bold", loc="left", pad=12)
    leg = ax_fit.legend(loc="upper right", fontsize=9.8, frameon=True, facecolor=CARD_COLOR, edgecolor="#334155", labelcolor=TEXT_PRIMARY, borderpad=0.6)
    leg.get_frame().set_alpha(0.92)

    # Panel derecho: rango de sensibilidad EUR 30a ordenado por cantidad de pozos (n), NO por EUR
    ordered = sorted(
        [r for r in arps_summary if r["area"] != "VACA MUERTA (TODAS)"],
        key=lambda r: (r["n_pozos_24m"], r["area"]),
    )
    y_pos = np.arange(len(ordered))
    names = [f"{_short_area_name(r['area'])} (n={r['n_pozos_24m']})" for r in ordered]
    e_min = np.array([r["eur_min_hyp_kbbl_1000m"] for r in ordered], dtype=float)
    e_max = np.array([r["eur_max_hyp_kbbl_1000m"] for r in ordered], dtype=float)
    e_ref = np.array([r["eur_24m_b1_kbbl_1000m"] for r in ordered], dtype=float)
    e_exp = np.array([r["eur_24m_exp_kbbl_1000m"] for r in ordered], dtype=float)

    # Barra de rango [min, max] entre los 4 ajustes hiperbólicos
    ax_eur.hlines(y_pos, e_min, e_max, color="#38BDF8", linewidth=7.5, alpha=0.45, zorder=2, label="Rango 12m/24m, b≤1,0/1,5")
    ax_eur.scatter(e_exp, y_pos, color="#94A3B8", marker="|", s=140, linewidths=2.6, zorder=4, label="Exp. 24m")
    ax_eur.scatter(e_ref, y_pos, color="#22C55E", s=78, edgecolors=BG_COLOR, linewidths=1.0, zorder=5, label="24m, b≤1,0")

    vmax = float(np.max(e_max)) * 1.32
    ax_eur.set_xlim(0, vmax)
    for yp, lo, hi in zip(y_pos, e_min, e_max):
        ax_eur.text(hi + vmax * 0.02, yp, f"{lo:.0f}–{hi:.0f}", color=TEXT_PRIMARY, fontsize=10.5, fontweight="bold", va="center", ha="left")

    ax_eur.set_yticks(y_pos)
    ax_eur.set_yticklabels(names, color=TEXT_SECONDARY, fontsize=10.6)
    ax_eur.tick_params(axis="y", length=0, pad=8)
    ax_eur.tick_params(axis="x", colors=TEXT_SECONDARY, labelsize=12.0, length=0, pad=8)
    ax_eur.grid(axis="x", color=GRID_COLOR, alpha=0.18, linewidth=0.9, zorder=0)
    for sp in ax_eur.spines.values():
        sp.set_visible(False)
    ax_eur.set_xlabel("kbbl por cada 1.000 m de rama", color=TEXT_SECONDARY, fontsize=13.0, labelpad=10)
    ax_eur.set_title("Rango EUR 30a por área (ordenado por n)", color=TEXT_PRIMARY, fontsize=14.6, fontweight="bold", loc="left", pad=12)
    leg_r = ax_eur.legend(loc="lower right", fontsize=9.2, frameon=True, facecolor=CARD_COLOR, edgecolor="#334155", labelcolor=TEXT_PRIMARY, borderpad=0.55)
    leg_r.get_frame().set_alpha(0.92)

    fig.text(0.055, 0.922, "Sensibilidad de EUR (Arps): varía fuerte según b y ventana", color=TEXT_PRIMARY, fontsize=25.0, fontweight="bold", ha="left", va="top")
    fig.text(
        0.055,
        0.858,
        "Ajustes M0–M23 vs. M0–M11, b ≤ 1,0 vs. b ≤ 1,5 (D_min = 7%/año)  •  Rangos orientativos, no ranking definitivo",
        color=TEXT_SECONDARY,
        fontsize=14.4,
        ha="left",
        va="top",
    )
    _add_footer(
        fig,
        f"Fuente: Secretaría de Energía (datos.energia.gob.ar, Cap. IV + Adj. IV)  •  Descarga: {fecha_descarga}  •  "
        "No es certificación de reservas",
        right_x=0.968,
    )
    fig.subplots_adjust(left=0.070, right=0.968, top=0.775, bottom=0.145)
    fig.savefig(out_path, dpi=100, facecolor=BG_COLOR)
    plt.close(fig)
