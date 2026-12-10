"""Response type for the health check."""

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Body returned by the health check route."""

    status: Literal["ok"]
