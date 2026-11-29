"""Schutz vor Selbsttäuschung: Probabilistic / Deflated Sharpe Ratio (Bailey & López de Prado).
Wer viele Varianten testet und die beste nimmt, überschätzt ihren Vorteil – der Deflated Sharpe Ratio rechnet das heraus."""
import math
from statistics import NormalDist

import numpy as np

_N = NormalDist()
EULER = 0.5772156649015329


def sharpe(returns) -> float:
    r = np.asarray(returns, dtype=float)
    return float(r.mean() / r.std(ddof=1)) if len(r) > 2 and r.std(ddof=1) > 0 else 0.0


def psr(returns, sr_benchmark: float = 0.0) -> float:
    """Wahrscheinlichkeit, dass der wahre Sharpe-Wert über `sr_benchmark` liegt (berücksichtigt Schiefe/Wölbung)."""
    r = np.asarray(returns, dtype=float)
    n = len(r)
    if n < 10 or r.std(ddof=1) == 0:
        return 0.5
    sr = sharpe(r)
    z = (r - r.mean()) / r.std(ddof=1)
    skew, kurt = float((z ** 3).mean()), float((z ** 4).mean())
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    return _N.cdf((sr - sr_benchmark) * math.sqrt(n - 1) / denom)


def expected_max_sharpe(n_trials: int, sr_variance: float) -> float:
    """Erwartetes Maximum an Sharpe-Werten bei reinem Zufall nach `n_trials` Versuchen."""
    if n_trials <= 1 or sr_variance <= 0:
        return 0.0
    sd = math.sqrt(sr_variance)
    return sd * ((1 - EULER) * _N.inv_cdf(1 - 1 / n_trials) + EULER * _N.inv_cdf(1 - 1 / (n_trials * math.e)))


def dsr(returns, n_trials: int, sr_variance: float) -> float:
    """Deflated Sharpe Ratio: Wahrscheinlichkeit, dass der Vorteil trotz `n_trials` Versuchen echt ist."""
    return psr(returns, expected_max_sharpe(n_trials, sr_variance))
