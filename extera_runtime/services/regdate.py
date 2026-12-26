"""Telegram user registration date estimator based on UID milestone interpolation."""

from __future__ import annotations

import datetime as dt
from typing import Any

# Public Telegram user ID milestone anchors (user_id, YYYY-MM)
_MILESTONES: list[tuple[int, str]] = [
    (100_000, "2013-08"),
    (1_000_000, "2013-11"),
    (10_000_000, "2014-01"),
    (50_000_000, "2014-05"),
    (100_000_000, "2015-03"),
    (150_000_000, "2015-08"),
    (200_000_000, "2016-01"),
    (250_000_000, "2016-06"),
    (300_000_000, "2016-11"),
    (350_000_000, "2017-03"),
    (400_000_000, "2017-07"),
    (450_000_000, "2017-11"),
    (500_000_000, "2018-02"),
    (600_000_000, "2018-06"),
    (700_000_000, "2018-10"),
    (800_000_000, "2019-03"),
    (900_000_000, "2019-07"),
    (1_000_000_000, "2019-11"),
    (1_200_000_000, "2020-04"),
    (1_400_000_000, "2020-09"),
    (1_600_000_000, "2021-02"),
    (1_800_000_000, "2021-06"),
    (2_000_000_000, "2021-10"),
    (5_000_000_000, "2022-01"),
    (5_500_000_000, "2022-08"),
    (6_000_000_000, "2023-02"),
    (6_500_000_000, "2023-09"),
    (7_000_000_000, "2024-03"),
    (7_500_000_000, "2024-10"),
    (8_000_000_000, "2025-05"),
    (8_500_000_000, "2026-01"),
    (9_000_000_000, "2026-09"),
]


def _ym_to_ord(ym: str) -> float:
    y, m = ym.split("-")
    return dt.date(int(y), int(m), 1).toordinal()


def estimate_regdate(user_id: int) -> dict[str, Any]:
    """Estimate Telegram account registration date from numeric user_id."""
    uid = abs(int(user_id))
    # Strip Bot API channel prefix if passed
    if uid >= 1_000_000_000_000 and str(uid).startswith("100"):
        return {"date_label": "Канал / Группа", "precision": "unknown", "dc_hint": 2}

    if uid <= 0:
        return {"date_label": "—", "precision": "unknown", "dc_hint": 2}

    dc_hint = ((uid // 10_000_000) % 5) + 1

    if uid <= _MILESTONES[0][0]:
        return {"date_label": f"<{_MILESTONES[0][1]}", "precision": "approx", "dc_hint": dc_hint}
    if uid >= _MILESTONES[-1][0]:
        return {"date_label": f">{_MILESTONES[-1][1]}", "precision": "approx", "dc_hint": dc_hint}

    for i in range(len(_MILESTONES) - 1):
        id_a, ym_a = _MILESTONES[i]
        id_b, ym_b = _MILESTONES[i + 1]
        if id_a <= uid <= id_b:
            frac = (uid - id_a) / max(1, id_b - id_a)
            ord_a = _ym_to_ord(ym_a)
            ord_b = _ym_to_ord(ym_b)
            est_date = dt.date.fromordinal(int(round(ord_a + frac * (ord_b - ord_a))))
            precision = "exact" if frac in (0.0, 1.0) else "approx"
            return {
                "date_label": f"~{est_date.strftime('%Y-%m')}",
                "precision": precision,
                "dc_hint": dc_hint,
            }

    return {"date_label": "—", "precision": "unknown", "dc_hint": dc_hint}
