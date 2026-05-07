"""Tests unitaires pour le moteur métier."""

from __future__ import annotations

import uuid

import pytest

from neurotask import (
    CircularDependencyError,
    InvalidDependencyError,
    ProjectNotFoundError,
    TaskNotFoundError,
)
from neurotask.database import configure_engine, get_session, init_db
from neurotask.engine import TaskEngine
from neurotask.models import Base, Priority, Project, Status, Tag, Task


@pytest.fixture(autouse=True)
def _in_memory_db():
    """Bascule sur une base SQLite in-memory avant chaque test."""
    configure_engine("sqlite:///:memory:")
    init_db()
    yield
    Base.metadata.drop_all(bind=configure_engine("sqlite:///:memory:"))


@pytest.fixture
def task_engine():
    """Instance fraîche de ``TaskEngine``."""
    return TaskEngine()


class TestCreateTask:
    """Tests pour TaskEngine.create_task."""

    def test_create_simple_task(self, task_engine):
        """Création minimale d'une tâche."""
        task = task_engine.create_task(title="Acheter du lait")
        assert task.title == "Acheter du lait"
        assert task.status == Status.TODO
        assert task.priority == Priority.MEDIUM

    def test_create_task_with_project(self, task_engine):
        """Création d'une tâche liée à un projet existant."""
        project = Project(name="Courses")
        with get_session() as session:
            session.add(project)
            session.flush()
            session.refresh(project)

        task = task_engine.create_task(
            title="Faire les courses",
            project_id=project.id,
        )
        assert task.project_id == project.id

    def test_create_task_with_unknown_project(self, task_engine):
        """Échec si le projet n'existe pas."""
        fake_id = uuid.uuid4()
        with pytest.raises(ProjectNotFoundError):
            task_engine.create_task(title="T", project_id=fake_id)

    def test_create_task_with_tags(self, task_engine):
        """Les tags sont créés à la volée."""
        task = task_engine.create_task(
            title="Coder",
            tags=["python", "cli"],
        )
        tag_names = {t.name for t in task.tags}
        assert tag_names == {"python", "cli"}


class TestListTasks:
    """Tests pour TaskEngine.list_tasks."""

    def test_list_no_filter(self, task_engine):
        """Liste toutes les tâches par défaut."""
        task_engine.create_task(title="A")
        task_engine.create_task(title="B")
        tasks = task_engine.list_tasks()
        assert len(tasks) == 2

    def test_list_filter_by_project(self, task_engine):
        """Filtre par identifiant de projet."""
        project = Project(name="P1")
        with get_session() as session:
            session.add(project)
            session.flush()
            session.refresh(project)

        task_engine.create_task(title="In", project_id=project.id)
        task_engine.create_task(title="Out")
        tasks = task_engine.list_tasks(project_id=project.id)
        assert len(tasks) == 1
        assert tasks[0].title == "In"

    def test_list_filter_by_status(self, task_engine):
        """Filtre par statut."""
        t1 = task_engine.create_task(title="Done")
        task_engine.complete_task(t1.id)
        task_engine.create_task(title="Todo")
        tasks = task_engine.list_tasks(status=Status.DONE)
        assert len(tasks) == 1
        assert tasks[0].title == "Done"

    def test_list_filter_by_priority(self, task_engine):
        """Filtre par priorité."""
        task_engine.create_task(title="Low", priority=Priority.LOW)
        task_engine.create_task(title="High", priority=Priority.HIGH)
        tasks = task_engine.list_tasks(priority=Priority.HIGH)
        assert len(tasks) == 1
        assert tasks[0].title == "High"


class TestCompleteTask:
    """Tests pour TaskEngine.complete_task."""

    def test_complete_existing_task(self, task_engine):
        """Marquer une tâche existante comme terminée."""
        task = task_engine.create_task(title="Finish me")
        updated = task_engine.complete_task(task.id)
        assert updated.status == Status.DONE

    def test_complete_unknown_task(self, task_engine):
        """Échec si la tâche n'existe pas."""
        with pytest.raises(TaskNotFoundError):
            task_engine.complete_task(uuid.uuid4())


class TestDeleteTask:
    """Tests pour TaskEngine.delete_task."""

    def test_delete_existing_task(self, task_engine):
        """Suppression d'une tâche existante."""
        task = task_engine.create_task(title="Remove me")
        assert task_engine.delete_task(task.id) is True
        assert task_engine.list_tasks() == []

    def test_delete_unknown_task(self, task_engine):
        """Échec si la tâche n'existe pas."""
        with pytest.raises(TaskNotFoundError):
            task_engine.delete_task(uuid.uuid4())


class TestAddDependency:
    """Tests pour TaskEngine.add_dependency."""

    def test_add_valid_dependency(self, task_engine):
        """Ajout d'une dépendance simple."""
        a = task_engine.create_task(title="A")
        b = task_engine.create_task(title="B")
        assert task_engine.add_dependency(b.id, a.id) is True

    def test_add_self_dependency(self, task_engine):
        """Auto-dépendance interdite."""
        a = task_engine.create_task(title="A")
        with pytest.raises(InvalidDependencyError):
            task_engine.add_dependency(a.id, a.id)

    def test_add_dependency_unknown_task(self, task_engine):
        """Échec si une tâche n'existe pas."""
        a = task_engine.create_task(title="A")
        with pytest.raises(TaskNotFoundError):
            task_engine.add_dependency(a.id, uuid.uuid4())

    def test_add_dependency_creates_cycle(self, task_engine):
        """Détection d'un cycle."""
        a = task_engine.create_task(title="A")
        b = task_engine.create_task(title="B")
        c = task_engine.create_task(title="C")
        task_engine.add_dependency(b.id, a.id)
        task_engine.add_dependency(c.id, b.id)
        with pytest.raises(CircularDependencyError):
            task_engine.add_dependency(a.id, c.id)


class TestGetOptimalOrder:
    """Tests pour TaskEngine.get_optimal_order."""

    def test_empty_project(self, task_engine):
        """Projet vide renvoie une liste vide."""
        assert task_engine.get_optimal_order() == []

    def test_simple_order(self, task_engine):
        """Ordre correct sans dépendances."""
        task_engine.create_task(title="A", priority=Priority.LOW)
        task_engine.create_task(title="B", priority=Priority.HIGH)
        order = task_engine.get_optimal_order()
        titles = [t.title for t in order]
        assert titles == ["B", "A"]

    def test_order_with_dependencies(self, task_engine):
        """Les prérequis précèdent les tâches dépendantes."""
        a = task_engine.create_task(title="A")
        b = task_engine.create_task(title="B")
        c = task_engine.create_task(title="C")
        task_engine.add_dependency(b.id, a.id)
        task_engine.add_dependency(c.id, b.id)
        order = task_engine.get_optimal_order()
        titles = [t.title for t in order]
        assert titles.index("A") < titles.index("B")
        assert titles.index("B") < titles.index("C")

    def test_order_cycle_detection(self, task_engine):
        """Lève une exception si un cycle existe."""
        a = task_engine.create_task(title="A")
        b = task_engine.create_task(title="B")
        c = task_engine.create_task(title="C")
        task_engine.add_dependency(b.id, a.id)
        task_engine.add_dependency(c.id, b.id)
        # Injecte manuellement le cycle en base
        with get_session() as session:
            task_a = session.query(Task).filter_by(id=a.id).first()
            task_c = session.query(Task).filter_by(id=c.id).first()
            task_a.depends_on.append(task_c)
        with pytest.raises(CircularDependencyError):
            task_engine.get_optimal_order()

    def test_order_restricted_to_project(self, task_engine):
        """Le tri topologique peut être restreint à un projet."""
        p = Project(name="P")
        with get_session() as session:
            session.add(p)
            session.flush()
            session.refresh(p)

        task_engine.create_task(title="In", project_id=p.id)
        task_engine.create_task(title="Out")
        order = task_engine.get_optimal_order(project_id=p.id)
        assert len(order) == 1
        assert order[0].title == "In"
