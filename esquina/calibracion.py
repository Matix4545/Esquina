"""Reconstrucción de los hogares de cada manzana (microsimulación espacial por calibración).

Problema: el Censo por manzana sólo publica totales (cuántas viviendas tienen internet,
auto, computadora…, escolaridad promedio), no hogares individuales. La regla AMAI y el
gasto de la ENIGH se definen por hogar. Una manzana no "es" C+: es una mezcla.

Solución: para cada manzana se buscan pesos sobre una alberca de hogares reales de la
ENIGH (hogares urbanos del noroeste) que

  1. se parezcan lo más posible a los pesos de muestreo originales (divergencia KL), y
  2. reproduzcan los totales del Censo de esa manzana: Σ p_h · (num_hk − t_k · den_hk) = 0.

Con esos pesos, el NSE, el ingreso y el gasto de la manzana son promedios ponderados de los
hogares de la alberca. Es el método de "calibración por entropía" (raking), con una
penalización cuadrática para que manzanas extremas o inconsistentes no den pesos absurdos:

  min_p  KL(p || q) + (τ/2)·‖ Aᵀp / s ‖²

Su dual (convexo, se resuelve por Newton para miles de manzanas a la vez) es

  min_λ  log Σ_h q_h exp(−a_h·λ) + ‖λ‖²/(2τ),    con p_h ∝ q_h exp(−a_h·λ).
"""

from __future__ import annotations

import numpy as np
from scipy.special import logsumexp


class Calibrador:
    def __init__(self, num: np.ndarray, den: np.ndarray, pesos: np.ndarray):
        """num, den: (N, K) numerador y denominador de cada variable por hogar de la alberca.
        Para proporciones o promedios por hogar el denominador es 1."""
        self.num = np.asarray(num, dtype=float)
        self.den = np.asarray(den, dtype=float)
        q = np.asarray(pesos, dtype=float)
        self.logq = np.log(q / q.sum())
        qn = q / q.sum()
        media = (qn @ self.num) / (qn @ self.den)
        a0 = self.num - media * self.den
        self.escala = np.sqrt(qn @ (a0 ** 2)) + 1e-9  # desviación típica de cada restricción

    def _a(self, T: np.ndarray):
        """Matrices de restricción estandarizadas: A_b = (num − T_b·den) / s."""
        return self.num / self.escala, self.den / self.escala

    def resolver(self, T: np.ndarray, tau: np.ndarray, max_iter: int = 40, tol: float = 1e-7,
                 excluir: np.ndarray | None = None):
        """Devuelve p (N, B): pesos de la alberca para cada manzana (cada columna suma 1).

        excluir (N, B) opcional: hogares que no pueden usarse para esa manzana (validación)."""
        T = np.atleast_2d(np.asarray(T, dtype=float))
        B, K = T.shape
        tau = np.broadcast_to(np.asarray(tau, dtype=float), (B,)).copy()
        n_, d_ = self._a(T)
        lam = np.zeros((B, K))
        logq = np.repeat(self.logq[:, None], B, axis=1)
        if excluir is not None:
            logq = np.where(excluir, -np.inf, logq)

        def puntajes(L):
            # S[h, b] = a_hb · λ_b
            return n_ @ L.T - d_ @ (T * L).T

        def objetivo(L):
            z = logq - puntajes(L)
            return logsumexp(z, axis=0) + (L ** 2).sum(1) / (2 * tau), z

        F, z = objetivo(lam)
        for _ in range(max_iter):
            p = np.exp(z - logsumexp(z, axis=0))                        # (N, B)
            En = p.T @ n_                                               # (B, K)
            Ed = p.T @ d_
            EA = En - T * Ed
            grad = -EA + lam / tau[:, None]
            if np.abs(grad).max() < tol:
                break
            Mnn = np.einsum("nb,nk,nl->bkl", p, n_, n_, optimize=True)
            Mnd = np.einsum("nb,nk,nl->bkl", p, n_, d_, optimize=True)
            Mdd = np.einsum("nb,nk,nl->bkl", p, d_, d_, optimize=True)
            Tk = T[:, :, None]
            Tl = T[:, None, :]
            EAA = Mnn - Mnd * Tl - np.transpose(Mnd, (0, 2, 1)) * Tk + Mdd * Tk * Tl
            H = EAA - EA[:, :, None] * EA[:, None, :] + np.eye(K)[None] / tau[:, None, None]
            paso = -np.linalg.solve(H, grad[:, :, None])[:, :, 0]
            t = np.ones(B)
            for _ in range(12):  # búsqueda lineal por manzana
                F_nuevo, z_nuevo = objetivo(lam + t[:, None] * paso)
                malo = F_nuevo > F + 1e-12
                if not malo.any():
                    break
                t[malo] *= 0.5
            lam = lam + t[:, None] * paso
            F, z = objetivo(lam)
        p = np.exp(z - logsumexp(z, axis=0))
        return p

    def estimar(self, T: np.ndarray, tau: np.ndarray, salidas: np.ndarray, lote: int = 400) -> np.ndarray:
        """Promedios ponderados de `salidas` (N, M) para cada manzana (B, K) → (B, M)."""
        T = np.atleast_2d(np.asarray(T, dtype=float))
        tau = np.broadcast_to(np.asarray(tau, dtype=float), (len(T),))
        res = np.empty((len(T), salidas.shape[1]))
        for i in range(0, len(T), lote):
            p = self.resolver(T[i:i + lote], tau[i:i + lote])
            res[i:i + lote] = p.T @ salidas
        return res

    def ajuste(self, T: np.ndarray, p: np.ndarray) -> np.ndarray:
        """Valor que logra cada variable con los pesos p, para revisar el ajuste."""
        return (p.T @ self.num) / (p.T @ self.den)
