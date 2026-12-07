"""The GET /health answer, shared by the web service and the worker (PRD OPS-03)."""

from pydantic import BaseModel

from studio import __version__, messages


class Health(BaseModel):
    status: str
    service: str
    version: str


def health_payload(service: str) -> Health:
    return Health(status=messages.HEALTH_OK, service=service, version=__version__)
