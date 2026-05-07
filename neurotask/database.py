"""Couche d'accès aux données avec SQLAlchemy."""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from neurotask.models import Base

if TYPE_CHECKING:
    from collections.abc import Generator

    from sqlalchemy.engine import Engine

_APP_DIR = Path.home() / ".neurotask"
_DB_PATH = _APP_DIR / "neurotask.db"

_engine: Engine | None = None
_SessionLocal: sessionmaker | None = None


def configure_engine(url: str | None = None) -> Engine:
    """Configure l'engine SQLAlchemy.

    Par défaut crée une base SQLite dans ``~/.neurotask/``.
    Cette fonction peut être rappelée pour basculer sur une
    autre URL (utile en tests).

    Args:
        url: URL SQLAlchemy. Si ``None``, utilise le chemin par défaut.

    Returns:
        L'instance ``Engine`` configurée.
    """
    global _engine, _SessionLocal
    if url is None:
        os.makedirs(_APP_DIR, exist_ok=True)
        url = f"sqlite:///{_DB_PATH}"
    _engine = create_engine(url, echo=False, future=True)
    _SessionLocal = sessionmaker(
        bind=_engine,
        autoflush=False,
        autocommit=False,
        future=True,
        expire_on_commit=False,
    )
    return _engine


def get_engine() -> Engine:
    """Retourne l'engine configuré, l'initialisant si nécessaire."""
    if _engine is None:
        configure_engine()
    return _engine


def init_db() -> None:
    """Crée le répertoire d'application et toutes les tables manquantes."""
    engine = get_engine()
    Base.metadata.create_all(bind=engine)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Fournit un context manager de session SQLAlchemy.

    La session est automatiquement commitée à la sortie du bloc
    et rollbackée en cas d'exception.
    """
    if _SessionLocal is None:
        configure_engine()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


T = TypeVar("T", bound=Base)


def get_or_create(
    session: Session,
    model: type[T],
    defaults: dict | None = None,
    **kwargs: object,
) -> tuple[T, bool]:
    """Recherche ou crée une instance du modèle donné.

    Args:
        session: Session SQLAlchemy active.
        model: Classe du modèle ORM.
        defaults: Valeurs par défaut à appliquer à la création.
        **kwargs: Filtres de recherche (``where``).

    Returns:
        Tuple ``(instance, created)`` où ``created`` est ``True``
        si l'instance a été créée.
    """
    instance = session.query(model).filter_by(**kwargs).first()
    if instance:
        return instance, False
    params = {**kwargs, **(defaults or {})}
    instance = model(**params)
    session.add(instance)
    return instance, True
