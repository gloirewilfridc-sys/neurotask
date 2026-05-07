"""Modèles de données pour les tâches."""

from __future__ import annotations

import datetime
import enum
import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base déclarative pour tous les modèles SQLAlchemy."""


class Status(str, enum.Enum):
    """Statut d'exécution d'une tâche."""

    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"


class Priority(str, enum.Enum):
    """Niveau de priorité d'une tâche."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


task_tag_association = Table(
    "task_tag_association",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id"), primary_key=True),
)

task_dependency_association = Table(
    "task_dependency_association",
    Base.metadata,
    Column(
        "dependent_task_id",
        ForeignKey("tasks.id"),
        primary_key=True,
    ),
    Column(
        "prerequisite_task_id",
        ForeignKey("tasks.id"),
        primary_key=True,
    ),
)


class Project(Base):
    """Projet regroupant plusieurs tâches."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="project",
    )


class Tag(Base):
    """Étiquette pour catégoriser les tâches."""

    __tablename__ = "tags"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    color: Mapped[str | None] = mapped_column(String(7), nullable=True)

    tasks: Mapped[list["Task"]] = relationship(
        secondary=task_tag_association,
        back_populates="tags",
    )


class Task(Base):
    """Tâche unitaire avec métadonnées, statut et relations."""

    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint(
            "complexity >= 1 AND complexity <= 10",
            name="ck_task_complexity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid.uuid4,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[Status] = mapped_column(
        Enum(Status, name="task_status"),
        nullable=False,
        default=Status.TODO,
    )
    priority: Mapped[Priority] = mapped_column(
        Enum(Priority, name="task_priority"),
        nullable=False,
        default=Priority.MEDIUM,
    )
    complexity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=5,
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )
    updated_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )
    due_date: Mapped[datetime.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("projects.id"),
    )
    project: Mapped["Project | None"] = relationship(
        back_populates="tasks",
    )

    tags: Mapped[list["Tag"]] = relationship(
        secondary=task_tag_association,
        back_populates="tasks",
    )

    depends_on: Mapped[list["Task"]] = relationship(
        secondary=task_dependency_association,
        primaryjoin="Task.id == task_dependency_association.c.dependent_task_id",
        secondaryjoin=(
            "Task.id == task_dependency_association.c.prerequisite_task_id"
        ),
        back_populates="prerequisites_for",
    )
    prerequisites_for: Mapped[list["Task"]] = relationship(
        secondary=task_dependency_association,
        primaryjoin=(
            "Task.id == task_dependency_association.c.prerequisite_task_id"
        ),
        secondaryjoin="Task.id == task_dependency_association.c.dependent_task_id",
        back_populates="depends_on",
    )
