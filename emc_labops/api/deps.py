from __future__ import annotations

from fastapi import Request

from emc_labops.services import LabOps


def get_labops(request: Request) -> LabOps:
    return request.app.state.labops  # type: ignore[no-any-return]
