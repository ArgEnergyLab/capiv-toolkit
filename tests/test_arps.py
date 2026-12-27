"""Tests unitarios del módulo de declinación de Arps y cálculo de EUR (ventana M0–M23)."""

from __future__ import annotations

import unittest

import numpy as np

from capiv_toolkit.arps import (
    DAYS_PER_MONTH,
    arps_exponential,
    arps_hyperbolic,
    arps_modified_hyperbolic,
    fit_arps_sensitivity,
    fit_arps_type_curve,
)


class TestArpsModels(unittest.TestCase):
    def test_exponential_recovery_and_eur(self) -> None:
        months = np.arange(0, 24, dtype=float)  # M0..M23 = 24 meses exactos
        rates = np.zeros_like(months)
        rates[0], rates[1] = 100.0, 280.0
        qi_true, di_true = 400.0, 0.08
        rates[2:] = arps_exponential(months[2:] - 2.0, qi_true, di_true)

        res = fit_arps_type_curve(months, rates, horizon_months=360, d_min_annual=0.07, b_max=1.0)
        self.assertEqual(res.t_peak_month, 2)
        self.assertAlmostEqual(res.qi_exp, qi_true, places=3)
        self.assertAlmostEqual(res.di_monthly_exp, di_true, places=4)
        self.assertGreater(res.r2_exp, 0.9999)

        expected_post = np.sum(arps_exponential(np.arange(1, 358, dtype=float), qi_true, di_true)) * DAYS_PER_MONTH / 1000.0
        expected_pre = np.sum(rates[:3]) * DAYS_PER_MONTH / 1000.0
        self.assertAlmostEqual(res.eur_exp_kbbl, expected_pre + expected_post, places=3)

    def test_hyperbolic_recovery_and_b_bound(self) -> None:
        months = np.arange(0, 24, dtype=float)  # M0..M23
        rates = np.zeros_like(months)
        rates[0], rates[1] = 90.0, 310.0
        qi_true, di_true, b_true = 420.0, 0.14, 0.95
        rates[2:] = arps_hyperbolic(months[2:] - 2.0, qi_true, di_true, b_true)

        res = fit_arps_type_curve(months, rates, horizon_months=360, d_min_annual=0.07, b_max=1.0)
        self.assertEqual(res.t_peak_month, 2)
        self.assertAlmostEqual(res.qi_hyp, qi_true, delta=0.5)
        self.assertAlmostEqual(res.di_monthly_hyp, di_true, delta=0.005)
        self.assertAlmostEqual(res.b_hyp, b_true, delta=0.02)
        self.assertLessEqual(res.b_hyp, 1.0)
        self.assertGreater(res.r2_hyp, 0.9999)
        self.assertGreater(res.eur_hyp_kbbl, res.eur_exp_kbbl)
        self.assertTrue(0.0 < res.pct_eur_in_24m_hyp < 100.0)

    def test_sensitivity_respects_b_bounds_and_range(self) -> None:
        months = np.arange(0, 24, dtype=float)
        rates = np.zeros_like(months)
        rates[0], rates[1] = 80.0, 350.0
        # Datos sintéticos con b = 1.3 para verificar recorte en b <= 1.0
        rates[2:] = arps_hyperbolic(months[2:] - 2.0, 460.0, 0.22, 1.30)

        sens = fit_arps_sensitivity(months, rates, horizon_months=360, d_min_annual=0.07)
        self.assertLessEqual(sens.fit_24m_b1.b_hyp, 1.0 + 1e-9)
        self.assertLessEqual(sens.fit_12m_b1.b_hyp, 1.0 + 1e-9)
        self.assertLessEqual(sens.fit_24m_b15.b_hyp, 1.5 + 1e-9)
        self.assertLessEqual(sens.eur_min_hyp_kbbl, sens.eur_max_hyp_kbbl)
        self.assertGreater(sens.fit_24m_b15.eur_hyp_kbbl, sens.fit_24m_b1.eur_hyp_kbbl)

    def test_modified_hyperbolic_continuity_and_monotonicity(self) -> None:
        qi, di, b, d_min = 400.0, 0.15, 1.0, 0.07 / 12.0
        t_switch = (di / d_min - 1.0) / (b * di)
        t_grid = np.linspace(0.0, 360.0, 1000)
        q_grid = arps_modified_hyperbolic(t_grid, qi, di, b, d_min)

        self.assertTrue(np.all(np.diff(q_grid) <= 1e-10))
        q_left = arps_modified_hyperbolic(t_switch - 1e-4, qi, di, b, d_min)
        q_right = arps_modified_hyperbolic(t_switch + 1e-4, qi, di, b, d_min)
        self.assertAlmostEqual(float(q_left), float(q_right), delta=0.05)


if __name__ == "__main__":
    unittest.main()
