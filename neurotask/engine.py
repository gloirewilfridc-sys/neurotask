"""Moteur métier et orchestration des opérations."""

from __future__ import annotations

import datetime
import uuid
from collections import deque
from typing import TYPE_CHECKING

from neurotask import (
    CircularDependencyError,
    InvalidDependencyError,
    ProjectNotFoundError,
    TaskNotFoundError,
)
from sqlalchemy.orm import selectinload

from neurotask.database import get_or_create, get_session
from neurotask.models import Priority, Project, Status, Tag, Task

if TYPE_CHECKING:
    from collections.abc import Sequence


class TaskEngine:
    """Orchestre les opérations CRUD sur les tâches et leurs dépendances."""

    def create_task(
        self,
        title: str,
        description: str | None = None,
        project_id: uuid.UUID | None = None,
        priority: Priority = Priority.MEDIUM,
        due_date: datetime.datetime | None = None,
        tags: list[str] | None = None,
    ) -> Task:
        """Crée une nouvelle tâche avec les paramètres donnés.

        Args:
            title: Titre de la tâche.
            description: Description optionnelle.
            project_id: Identifiant du projet parent.
            priority: Niveau de priorité.
            due_date: Date d'échéance.
            tags: Liste de noms de tags à associer.

        Returns:
            L'instance ``Task`` créée.

        Raises:
            ProjectNotFoundError: Si ``project_id`` est fourni mais
                ne correspond à aucun projet.
        """
        with get_session() as session:
            if project_id is not None:
                project = session.query(Project).filter_by(
                    id=project_id,
                ).first()
                if project is None:
                    raise ProjectNotFoundError(
                        f"Project {project_id} not found",
                    )

            task = Task(
                title=title,
                description=description,
                project_id=project_id,
                priority=priority,
                due_date=due_date,
            )

            if tags:
                for tag_name in tags:
                    tag, _ = get_or_create(
                        session,
                        Tag,
                        defaults={"color": None},
                        name=tag_name,
                    )
                    task.tags.append(tag)

            session.add(task)
            session.flush()
            session.refresh(task)
            # Force le chargement des relations avant de détacher
            _ = list(task.tags)
            if task.project is not None:
                _ = task.project.name  # type: ignore[union-attr]
            return task

    def list_tasks(
        self,
        project_id: uuid.UUID | None = None,
        status: Status | None = None,
        priority: Priority | None = None,
    ) -> list[Task]:
        """Liste les tâches selon les filtres optionnels.

        Args:
            project_id: Filtrer par projet.
            status: Filtrer par statut.
            priority: Filtrer par priorité.

        Returns:
            Liste des tâches correspondantes.
        """
        with get_session() as session:
            query = session.query(Task).options(
                selectinload(Task.project),
                selectinload(Task.tags),
                selectinload(Task.depends_on),
            )
            if project_id is not None:
                query = query.filter(Task.project_id == project_id)
            if status is not None:
                query = query.filter(Task.status == status)
            if priority is not None:
                query = query.filter(Task.priority == priority)
            return list(query.order_by(Task.created_at.desc()).all())

    def complete_task(self, task_id: uuid.UUID) -> Task:
        """Marque une tâche comme terminée.

        Args:
            task_id: Identifiant de la tâche.

        Returns:
            L'instance ``Task`` mise à jour.

        Raises:
            TaskNotFoundError: Si la tâche n'existe pas.
        """
        with get_session() as session:
            task = session.query(Task).filter_by(id=task_id).first()
            if task is None:
                raise TaskNotFoundError(f"Task {task_id} not found")
            task.status = Status.DONE
            session.flush()
            session.refresh(task)
            return task

    def delete_task(self, task_id: uuid.UUID) -> bool:
        """Supprime une tâche par son identifiant.

        Args:
            task_id: Identifiant de la tâche.

        Returns:
            ``True`` si la suppression a eu lieu.

        Raises:
            TaskNotFoundError: Si la tâche n'existe pas.
        """
        with get_session() as session:
            task = session.query(Task).filter_by(id=task_id).first()
            if task is None:
                raise TaskNotFoundError(f"Task {task_id} not found")
            session.delete(task)
            return True

    def add_dependency(
        self,
        task_id: uuid.UUID,
        depends_on_id: uuid.UUID,
    ) -> bool:
        """Ajoute une dépendance entre deux tâches.

        Args:
            task_id: Tâche dépendante (doit attendre ``depends_on_id``).
            depends_on_id: Tâche prérequis.

        Returns:
            ``True`` si la dépendance a été ajoutée.

        Raises:
            TaskNotFoundError: Si l'une des tâches n'existe pas.
            InvalidDependencyError: Si ``task_id == depends_on_id``.
            CircularDependencyError: Si l'ajout crée un cycle.
        """
        if task_id == depends_on_id:
            raise InvalidDependencyError(
                "A task cannot depend on itself",
            )

        with get_session() as session:
            task = session.query(Task).filter_by(id=task_id).first()
            prerequisite = session.query(Task).filter_by(
                id=depends_on_id,
            ).first()

            if task is None:
                raise TaskNotFoundError(f"Task {task_id} not found")
            if prerequisite is None:
                raise TaskNotFoundError(
                    f"Prerequisite task {depends_on_id} not found",
                )

            task.depends_on.append(prerequisite)
            session.flush()

            if not self._is_acyclic(session, task):
                session.rollback()
                raise CircularDependencyError(
                    f"Adding dependency {depends_on_id} → {task_id} creates a cycle",
                )

            return True

    @staticmethod
    def _is_acyclic(session, start_task: Task) -> bool:
        """Vérifie que le graphe des tâches reste acyclique depuis ``start_task``."""
        visited: set[uuid.UUID] = set()
        stack: set[uuid.UUID] = set()

        def dfs(task: Task) -> bool:
            if task.id in stack:
                return False
            if task.id in visited:
                return True
            visited.add(task.id)
            stack.add(task.id)
            for dep in task.depends_on:
                if not dfs(dep):
                    return False
            stack.remove(task.id)
            return True

        return dfs(start_task)

    def get_optimal_order(
        self,
        project_id: uuid.UUID | None = None,
    ) -> list[Task]:
        """Retourne un ordre d'exécution optimal (tri topologique).

        Les tâches sans prérequis sont traitées en premier. En cas
        d'égalité, la priorité et la date d'échéance départagent.

        Args:
            project_id: Restreindre aux tâches d'un projet.

        Returns:
            Liste ordonnée des tâches.

        Raises:
            CircularDependencyError: Si un cycle est détecté.
        """
        with get_session() as session:
            query = session.query(Task).options(
                selectinload(Task.depends_on),
            )
            if project_id is not None:
                query = query.filter(Task.project_id == project_id)
            tasks = list(query.all())

            if not tasks:
                return []

            task_ids = {t.id for t in tasks}
            in_degree: dict[uuid.UUID, int] = {t.id: 0 for t in tasks}
            adj: dict[uuid.UUID, list[uuid.UUID]] = {
                t.id: [] for t in tasks
            }

            for t in tasks:
                for dep in t.depends_on:
                    if dep.id in task_ids:
                        adj[dep.id].append(t.id)
                        in_degree[t.id] += 1

            ready = deque(
                sorted(
                    (
                        tid
                        for tid, deg in in_degree.items()
                        if deg == 0
                    ),
                    key=lambda tid: self._task_sort_key(
                        next(t for t in tasks if t.id == tid),
                    ),
                ),
            )

            order: list[Task] = []
            while ready:
                tid = ready.popleft()
                task = next(t for t in tasks if t.id == tid)
                order.append(task)

                for dependent_id in adj[tid]:
                    in_degree[dependent_id] -= 1
                    if in_degree[dependent_id] == 0:
                        ready.append(dependent_id)

                if ready:
                    ready = deque(
                        sorted(ready, key=lambda t_id: self._task_sort_key(
                            next(t for t in tasks if t.id == t_id),
                        )),
                    )

            if len(order) != len(tasks):
                raise CircularDependencyError(
                    "Cycle detected in task dependencies",
                )

            return order

    @staticmethod
    def _task_sort_key(task: Task) -> tuple:
        """Clé de tri pour départager les tâches prêtes.

        Ordre : priorité décroissante, complexité croissante,
        date d'échéance croissante, date de création croissante.
        """
        priority_order = {
            Priority.LOW: 1,
            Priority.MEDIUM: 2,
            Priority.HIGH: 3,
            Priority.CRITICAL: 4,
        }
        due = task.due_date or datetime.datetime.max.replace(
            tzinfo=datetime.timezone.utc,
        )
        return (
            -priority_order[task.priority],
            task.complexity,
            due,
            task.created_at,
        )
