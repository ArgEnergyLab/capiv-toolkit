"""Ajustador de declinación de Arps (Exponencial, Hiperbólica e Hiperbólica Modificada) con SciPy."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import curve_fit


DAYS_PER_MONTH = 30.4375  # 365.25 / 12


@dataclass(frozen=True)
class ArpsFitResult:
    """Resultados del ajuste de declinación y estimación de EUR."""

    t_peak_month: int
    qi_peak: float
    # Hiperbólica Modificada (principal)
    qi_hyp: float
    di_monthly_hyp: float
    di_annual_nominal_hyp: float
    b_hyp: float
    d_min_annual_nominal: float
    t_switch_months: float
    r2_hyp: float
    rmse_hyp: float
    eur_hyp_kbbl: float
    # Exponencial (referencia conservadora)
    qi_exp: float
    di_monthly_exp: float
    di_annual_nominal_exp: float
    r2_exp: float
    rmse_exp: float
    eur_exp_kbbl: float
    # Acumulados de control (M0..M23 = 24 meses exactos)
    cum_24m_kbbl: float
    pct_eur_in_24m_hyp: float
    horizon_months: int
    b_max_used: float


@dataclass(frozen=True)
class ArpsSensitivityResult:
    """Rango de sensibilidad de EUR (M0–M23 vs. M0–M11, b <= 1.0 vs. b <= 1.5, Exp.)."""

    fit_24m_b1: ArpsFitResult
    fit_12m_b1: ArpsFitResult
    fit_24m_b15: ArpsFitResult
    fit_12m_b15: ArpsFitResult
    eur_min_hyp_kbbl: float
    eur_max_hyp_kbbl: float
    eur_24m_exp_kbbl: float


def arps_exponential(t: np.ndarray | float, qi: float, di: float) -> np.ndarray:
    """Declinación exponencial de Arps: q(t) = qi * exp(-di * t)."""
    t_arr = np.asarray(t, dtype=float)
    return qi * np.exp(-di * t_arr)


def arps_hyperbolic(t: np.ndarray | float, qi: float, di: float, b: float) -> np.ndarray:
    """Declinación hiperbólica de Arps: q(t) = qi / (1 + b * di * t)^(1/b)."""
    t_arr = np.asarray(t, dtype=float)
    if b < 1e-6:
        return arps_exponential(t_arr, qi, di)
    return qi * np.power(1.0 + b * di * t_arr, -1.0 / b)


def arps_modified_hyperbolic(
    t: np.ndarray | float,
    qi: float,
    di: float,
    b: float,
    d_min_monthly: float,
) -> np.ndarray:
    """Hiperbólica modificada: transiciona a exponencial cuando D(t) alcanza d_min_monthly."""
    t_arr = np.asarray(t, dtype=float)
    if b < 1e-6 or di <= d_min_monthly:
        rate_d = min(di, d_min_monthly) if b < 1e-6 else di
        return arps_exponential(t_arr, qi, rate_d)

    t_switch = (di / d_min_monthly - 1.0) / (b * di)
    q_switch = qi * np.power(1.0 + b * di * t_switch, -1.0 / b)

    q_hyp = qi * np.power(1.0 + b * di * np.maximum(t_arr, 0.0), -1.0 / b)
    q_exp = q_switch * np.exp(-d_min_monthly * np.maximum(t_arr - t_switch, 0.0))
    return np.where(t_arr <= t_switch, q_hyp, q_exp)


def _r2_and_rmse(y_true: np.ndarray, y_pred: np.ndarray) -> tuple[float, float]:
    residuals = y_true - y_pred
    rmse = float(np.sqrt(np.mean(residuals ** 2)))
    ss_res = float(np.sum(residuals ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    return r2, rmse


def fit_arps_type_curve(
    months: np.ndarray,
    rates: np.ndarray,
    horizon_months: int = 360,
    d_min_annual: float = 0.07,
    q_econ: float = 0.0,
    peak_search_max_month: int = 6,
    b_max: float = 1.0,
) -> ArpsFitResult:
    """Ajusta Arps (Hiperbólica Modificada y Exponencial) sobre la fase de declinación.

    Si `rates` está en `bbl/d / 1.000 m`, los valores EUR resultantes quedan en `kbbl / 1.000 m`.
    La ventana de 24 meses exactos corresponde a `M0–M23`.
    """
    m = np.asarray(months, dtype=float)
    q = np.asarray(rates, dtype=float)
    order = np.argsort(m)
    m, q = m[order], q[order]

    # Detectar mes de pico dentro de los primeros peak_search_max_month meses
    early_mask = m <= peak_search_max_month
    early_indices = np.where(early_mask)[0]
    if len(early_indices) == 0:
        raise ValueError("No hay observaciones dentro de la ventana inicial para detectar el pico.")
    peak_idx = int(early_indices[int(np.argmax(q[early_indices]))])
    t_peak = int(round(m[peak_idx]))
    q_peak = float(q[peak_idx])

    # Fase de declinación: t >= t_peak
    t_dec = m[peak_idx:] - float(t_peak)
    q_dec = q[peak_idx:]
    if len(t_dec) < 4:
        raise ValueError("Se requieren al menos 4 puntos en declinación para ajustar Arps.")

    d_min_monthly = d_min_annual / 12.0

    # Ajuste Exponencial
    popt_exp, _ = curve_fit(
        arps_exponential,
        t_dec,
        q_dec,
        p0=[q_peak, 0.06],
        bounds=([0.05 * q_peak, 1e-4], [3.0 * q_peak, 2.0]),
        maxfev=20000,
    )
    qi_exp, di_exp = float(popt_exp[0]), float(popt_exp[1])
    pred_exp = arps_exponential(t_dec, qi_exp, di_exp)
    r2_exp, rmse_exp = _r2_and_rmse(q_dec, pred_exp)

    # Ajuste Hiperbólica acotado por b_max (luego se transiciona a exponencial con d_min)
    b_init = min(0.80, b_max * 0.80)
    popt_hyp, _ = curve_fit(
        arps_hyperbolic,
        t_dec,
        q_dec,
        p0=[q_peak, 0.12, b_init],
        bounds=([0.05 * q_peak, 1e-4, 0.01], [3.0 * q_peak, 2.0, b_max]),
        maxfev=30000,
    )
    qi_hyp, di_hyp, b_hyp = float(popt_hyp[0]), float(popt_hyp[1]), float(popt_hyp[2])
    pred_hyp = arps_modified_hyperbolic(t_dec, qi_hyp, di_hyp, b_hyp, d_min_monthly)
    r2_hyp, rmse_hyp = _r2_and_rmse(q_dec, pred_hyp)

    if di_hyp > d_min_monthly:
        t_switch = float((di_hyp / d_min_monthly - 1.0) / (b_hyp * di_hyp))
    else:
        t_switch = 0.0

    # Acumulado observado desde Mes 0 hasta el pico inclusive (en kbbl)
    cum_pre_peak_kbbl = float(np.sum(q[: peak_idx + 1]) * DAYS_PER_MONTH / 1000.0)

    # Proyección mensual post-pico hasta horizon_months (Mes t_peak+1 .. horizon_months-1)
    n_proj = max(0, horizon_months - 1 - t_peak)
    dt_proj = np.arange(1, n_proj + 1, dtype=float)
    q_proj_hyp = arps_modified_hyperbolic(dt_proj, qi_hyp, di_hyp, b_hyp, d_min_monthly)
    q_proj_exp = arps_exponential(dt_proj, qi_exp, di_exp)

    if q_econ > 0.0:
        q_proj_hyp = np.where(q_proj_hyp >= q_econ, q_proj_hyp, 0.0)
        q_proj_exp = np.where(q_proj_exp >= q_econ, q_proj_exp, 0.0)

    eur_hyp_kbbl = cum_pre_peak_kbbl + float(np.sum(q_proj_hyp) * DAYS_PER_MONTH / 1000.0)
    eur_exp_kbbl = cum_pre_peak_kbbl + float(np.sum(q_proj_exp) * DAYS_PER_MONTH / 1000.0)

    mask_24 = m <= 23
    cum_24m_kbbl = float(np.sum(q[mask_24]) * DAYS_PER_MONTH / 1000.0)
    pct_24m = (100.0 * cum_24m_kbbl / eur_hyp_kbbl) if eur_hyp_kbbl > 0 else 0.0

    return ArpsFitResult(
        t_peak_month=t_peak,
        qi_peak=q_peak,
        qi_hyp=qi_hyp,
        di_monthly_hyp=di_hyp,
        di_annual_nominal_hyp=di_hyp * 12.0,
        b_hyp=b_hyp,
        d_min_annual_nominal=d_min_annual,
        t_switch_months=t_switch,
        r2_hyp=r2_hyp,
        rmse_hyp=rmse_hyp,
        eur_hyp_kbbl=eur_hyp_kbbl,
        qi_exp=qi_exp,
        di_monthly_exp=di_exp,
        di_annual_nominal_exp=di_exp * 12.0,
        r2_exp=r2_exp,
        rmse_exp=rmse_exp,
        eur_exp_kbbl=eur_exp_kbbl,
        cum_24m_kbbl=cum_24m_kbbl,
        pct_eur_in_24m_hyp=pct_24m,
        horizon_months=horizon_months,
        b_max_used=b_max,
    )


def fit_arps_sensitivity(
    months: np.ndarray,
    rates: np.ndarray,
    horizon_months: int = 360,
    d_min_annual: float = 0.07,
) -> ArpsSensitivityResult:
    """Evalúa sensibilidad de EUR variando ventana (M0–M23 vs. M0–M11) y tope de b (1.0 vs. 1.5)."""
    m = np.asarray(months, dtype=float)
    q = np.asarray(rates, dtype=float)

    mask_24 = m <= 23
    mask_12 = m <= 11

    fit_24m_b1 = fit_arps_type_curve(m[mask_24], q[mask_24], horizon_months=horizon_months, d_min_annual=d_min_annual, b_max=1.0)
    fit_12m_b1 = fit_arps_type_curve(m[mask_12], q[mask_12], horizon_months=horizon_months, d_min_annual=d_min_annual, b_max=1.0)
    fit_24m_b15 = fit_arps_type_curve(m[mask_24], q[mask_24], horizon_months=horizon_months, d_min_annual=d_min_annual, b_max=1.5)
    fit_12m_b15 = fit_arps_type_curve(m[mask_12], q[mask_12], horizon_months=horizon_months, d_min_annual=d_min_annual, b_max=1.5)

    hyp_eurs = [
        fit_24m_b1.eur_hyp_kbbl,
        fit_12m_b1.eur_hyp_kbbl,
        fit_24m_b15.eur_hyp_kbbl,
        fit_12m_b15.eur_hyp_kbbl,
    ]
    return ArpsSensitivityResult(
        fit_24m_b1=fit_24m_b1,
        fit_12m_b1=fit_12m_b1,
        fit_24m_b15=fit_24m_b15,
        fit_12m_b15=fit_12m_b15,
        eur_min_hyp_kbbl=float(min(hyp_eurs)),
        eur_max_hyp_kbbl=float(max(hyp_eurs)),
        eur_24m_exp_kbbl=fit_24m_b1.eur_exp_kbbl,
    )
