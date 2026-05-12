"""
Base class for database models.

Usage:
    from dbkit import Model
    from sqlmodel import Field
    from typing import Optional

    class User(Model, table=True):
        id: Optional[int] = Field(default=None, primary_key=True)
        email: str
        name: str
"""

from sqlmodel import SQLModel

# Re-export SQLModel as Model so users import from one place.
# They can also use Field, Relationship, etc. from sqlmodel directly.
Model = SQLModel

__all__ = ["Model"]
