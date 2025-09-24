"""
Base models and mixins for database entities.
Provides common functionality for all models.
"""

from datetime import datetime
from typing import Any, Dict
import uuid

from sqlalchemy import Column, DateTime, String, Boolean, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.declarative import declarative_base, declared_attr
from sqlalchemy.sql import func
from sqlalchemy.orm import Session


Base = declarative_base()


class TimestampMixin:
    """
    Mixin for adding timestamp fields to models.
    Automatically manages created_at and updated_at.
    """

    @declared_attr
    def created_at(cls):
        return Column(
            DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
            comment="Record creation timestamp"
        )

    @declared_attr
    def updated_at(cls):
        return Column(
            DateTime(timezone=True),
            nullable=False,
            server_default=func.now(),
            onupdate=func.now(),
            comment="Record last update timestamp"
        )


class AuditMixin:
    """
    Mixin for adding audit fields to models.
    Tracks who created/modified records.
    """

    @declared_attr
    def created_by(cls):
        return Column(
            String(255),
            nullable=True,
            comment="User who created the record"
        )

    @declared_attr
    def updated_by(cls):
        return Column(
            String(255),
            nullable=True,
            comment="User who last updated the record"
        )

    @declared_attr
    def created_by_ip(cls):
        return Column(
            String(45),
            nullable=True,
            comment="IP address of record creator"
        )

    @declared_attr
    def updated_by_ip(cls):
        return Column(
            String(45),
            nullable=True,
            comment="IP address of last updater"
        )


class SoftDeleteMixin:
    """
    Mixin for soft delete functionality.
    Records are marked as deleted instead of being physically removed.
    """

    @declared_attr
    def is_deleted(cls):
        return Column(
            Boolean,
            default=False,
            nullable=False,
            index=True,
            comment="Soft delete flag"
        )

    @declared_attr
    def deleted_at(cls):
        return Column(
            DateTime(timezone=True),
            nullable=True,
            comment="Soft delete timestamp"
        )

    @declared_attr
    def deleted_by(cls):
        return Column(
            String(255),
            nullable=True,
            comment="User who deleted the record"
        )

    def soft_delete(self, deleted_by: str = None):
        """Mark record as deleted."""
        self.is_deleted = True
        self.deleted_at = datetime.utcnow()
        self.deleted_by = deleted_by

    def restore(self):
        """Restore soft-deleted record."""
        self.is_deleted = False
        self.deleted_at = None
        self.deleted_by = None


class UUIDMixin:
    """
    Mixin for UUID primary key.
    """

    @declared_attr
    def id(cls):
        return Column(
            UUID(as_uuid=True),
            primary_key=True,
            default=uuid.uuid4,
            nullable=False,
            comment="Unique identifier"
        )


class VersionMixin:
    """
    Mixin for optimistic locking via version field.
    Prevents concurrent updates.
    """

    @declared_attr
    def version(cls):
        return Column(
            Integer,
            default=1,
            nullable=False,
            comment="Version number for optimistic locking"
        )

    def increment_version(self):
        """Increment version number."""
        self.version += 1


class NoteMixin:
    """
    Mixin for adding notes/comments to records.
    """

    @declared_attr
    def notes(cls):
        return Column(
            Text,
            nullable=True,
            comment="Additional notes or comments"
        )

    @declared_attr
    def internal_notes(cls):
        return Column(
            Text,
            nullable=True,
            comment="Internal notes (not visible to customers)"
        )


class MetadataMixin:
    """
    Mixin for storing arbitrary metadata as JSON.
    """

    @declared_attr
    def metadata(cls):
        from sqlalchemy.dialects.postgresql import JSONB
        return Column(
            JSONB,
            default={},
            nullable=False,
            comment="Additional metadata"
        )

    def get_metadata(self, key: str, default: Any = None) -> Any:
        """Get metadata value by key."""
        return self.metadata.get(key, default) if self.metadata else default

    def set_metadata(self, key: str, value: Any):
        """Set metadata value."""
        if not self.metadata:
            self.metadata = {}
        self.metadata[key] = value

    def update_metadata(self, data: Dict[str, Any]):
        """Update multiple metadata fields."""
        if not self.metadata:
            self.metadata = {}
        self.metadata.update(data)


class BaseModel(Base, UUIDMixin, TimestampMixin):
    """
    Abstract base model with common fields.
    All models should inherit from this.
    """
    __abstract__ = True


class AuditedModel(BaseModel, AuditMixin):
    """
    Abstract model with audit fields.
    Use for models that need audit trail.
    """
    __abstract__ = True


class SoftDeleteModel(AuditedModel, SoftDeleteMixin):
    """
    Abstract model with soft delete capability.
    Use for models that should not be physically deleted.
    """
    __abstract__ = True


class FullFeaturedModel(
    BaseModel,
    AuditMixin,
    SoftDeleteMixin,
    VersionMixin,
    NoteMixin,
    MetadataMixin
):
    """
    Abstract model with all mixins.
    Use for complex entities that need all features.
    """
    __abstract__ = True
