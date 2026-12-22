from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Schema for the API health check endpoint."""

    status: str
    app_name: str
    version: str
    environment: str
    database: str
