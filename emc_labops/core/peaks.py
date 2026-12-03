"""Local-maximum peak picking with minimum spacing and threshold."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal


def spacing_ok(
    f: Decimal, kept: Sequence[Decimal], min_spacing_hz: Decimal, min_spacing_rel: Decimal
) -> bool:
    return all(abs(f - k) >= max(min_spacing_hz, min_spacing_rel * max(f, k)) for k in kept)


def find_peaks(
    freqs: Sequence[Decimal],
    values: Sequence[Decimal],
    *,
    threshold: Decimal | None = None,
    min_spacing_hz: Decimal = Decimal(0),
    min_spacing_rel: Decimal = Decimal(0),
    top_n: int | None = None,
) -> list[int]:
    """Indices of local maxima of ``values``, strongest first.

    * a point is a local maximum if it is >= both neighbours (end points: >= the
      single neighbour; a single-point series is a maximum);
    * ``threshold`` drops maxima below it;
    * greedy suppression: a weaker maximum closer than
      ``max(min_spacing_hz, min_spacing_rel * f)`` to a stronger kept one is dropped.
    """
    if len(freqs) != len(values):
        raise ValueError("freqs and values must have equal length")
    n = len(values)
    cand = []
    for i in range(n):
        v = values[i]
        if i > 0 and values[i - 1] > v:
            continue
        if i < n - 1 and values[i + 1] > v:
            continue
        if threshold is not None and v < threshold:
            continue
        cand.append(i)
    cand.sort(key=lambda i: (-values[i], freqs[i]))
    kept: list[int] = []
    kept_f: list[Decimal] = []
    for i in cand:
        if spacing_ok(freqs[i], kept_f, min_spacing_hz, min_spacing_rel):
            kept.append(i)
            kept_f.append(freqs[i])
            if top_n is not None and len(kept) >= top_n:
                break
    return kept
