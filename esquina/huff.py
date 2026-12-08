"""Modelo de Huff con distancias truncadas, sobre matrices dispersas.

Cada punto de demanda i reparte su gasto D_i entre los negocios j a su alcance:

    P_ij = A_j f(d_ij) / Σ_k A_k f(d_ik),     f(d) = (max(d, d0) / 1 km) ** -β   si d ≤ dmax

``A_j`` es el atractivo (tamaño^α × peso). Más allá de ``dmax`` el negocio no existe para ese
hogar; si un hogar no tiene ningún negocio a su alcance, su gasto queda "sin atender" y un
negocio nuevo cercano se lo lleva completo.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import sparse
from scipy.spatial import cKDTree

D0 = 100.0  # m: a menos de esto la distancia ya no importa (misma cuadra)


def decaimiento(dist_m: np.ndarray, beta: float, d0: float = D0) -> np.ndarray:
    return (np.maximum(dist_m, d0) / 1000.0) ** (-beta)


def _pares(a: cKDTree, b: cKDTree, dmax: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r = a.sparse_distance_matrix(b, dmax, output_type="ndarray")
    return r["i"], r["j"], r["v"]


@dataclass
class Huff:
    demanda_xy: np.ndarray   # (n, 2) metros
    demanda: np.ndarray      # (n,)  pesos por mes
    tiendas_xy: np.ndarray   # (m, 2) metros
    atractivo: np.ndarray    # (m,)
    beta: float
    dmax: float
    d0: float = D0
    _arbol_demanda: cKDTree = field(init=False, repr=False)
    W: sparse.csr_matrix = field(init=False, repr=False)   # A_j f(d_ij)
    S: np.ndarray = field(init=False, repr=False)          # Σ_j W_ij

    def __post_init__(self) -> None:
        self.demanda_xy = np.asarray(self.demanda_xy, float).reshape(-1, 2)
        self.demanda = np.asarray(self.demanda, float)
        self.tiendas_xy = np.asarray(self.tiendas_xy, float).reshape(-1, 2)
        self.atractivo = np.asarray(self.atractivo, float)
        self._arbol_demanda = cKDTree(self.demanda_xy)
        n, m = len(self.demanda), len(self.atractivo)
        if m:
            i, j, d = _pares(self._arbol_demanda, cKDTree(self.tiendas_xy), self.dmax)
            w = self.atractivo[j] * decaimiento(d, self.beta, self.d0)
            self.W = sparse.csr_matrix((w, (i, j)), shape=(n, m))
        else:
            self.W = sparse.csr_matrix((n, 0))
        self.S = np.asarray(self.W.sum(axis=1)).ravel()

    # ------------------------------------------------------------------ existentes
    def ventas_existentes(self) -> np.ndarray:
        """Ventas de cada negocio actual (misma unidad que ``demanda``)."""
        r = np.divide(self.demanda, self.S, out=np.zeros_like(self.S), where=self.S > 0)
        return np.asarray(self.W.T @ r).ravel()

    def demanda_sin_atender(self) -> float:
        return float(self.demanda[self.S == 0].sum())

    # ------------------------------------------------------------------ uno nuevo
    def _w_nuevo(self, xy: np.ndarray, atractivo: np.ndarray) -> sparse.csr_matrix:
        """Matriz (n, k): atractivo del negocio nuevo k visto desde la demanda i."""
        xy = np.asarray(xy, float).reshape(-1, 2)
        k = len(xy)
        i, c, d = _pares(self._arbol_demanda, cKDTree(xy), self.dmax)
        w = np.broadcast_to(np.asarray(atractivo, float), (k,))[c] * decaimiento(d, self.beta, self.d0)
        return sparse.csr_matrix((w, (i, c)), shape=(len(self.demanda), k))

    def ventas_nuevo(self, xy: np.ndarray, atractivo: float | np.ndarray) -> np.ndarray:
        """Ventas de UN negocio nuevo en cada punto de ``xy`` (cada punto por separado)."""
        w = self._w_nuevo(xy, atractivo).tocoo()
        aporte = self.demanda[w.row] * w.data / (self.S[w.row] + w.data)
        return np.bincount(w.col, weights=aporte, minlength=w.shape[1])

    def impacto(self, xy: np.ndarray, atractivo: float) -> tuple[np.ndarray, np.ndarray]:
        """Para un solo punto: (ventas de cada negocio actual después de la apertura,
        ventas por punto de demanda que capta el negocio nuevo)."""
        w = np.asarray(self._w_nuevo(xy, atractivo).todense()).ravel()
        denom = self.S + w
        r = np.divide(self.demanda, denom, out=np.zeros_like(denom), where=denom > 0)
        despues = np.asarray(self.W.T @ r).ravel()
        captado = self.demanda * np.divide(w, denom, out=np.zeros_like(denom), where=denom > 0)
        return despues, captado
