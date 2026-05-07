"""Tests d'intégration pour la CLI NeuroTask."""

from __future__ import annotations

import pytest
from typer.testing import CliRunner

from neurotask.cli import app
from neurotask.database import configure_engine, init_db
from neurotask.engine import TaskEngine
from neurotask.models import Base, Priority

runner = CliRunner()


@pytest.fixture(autouse=True)
def _tmp_db(tmp_path):
    """Configure une base SQLite temporaire pour chaque test."""
    db_path = tmp_path / "test.db"
    configure_engine(f"sqlite:///{db_path}")
    init_db()
    yield
    Base.metadata.drop_all(bind=configure_engine(f"sqlite:///{db_path}"))


class TestInit:
    """Tests pour la commande ``init``."""

    def test_init_creates_database(self):
        """Vérifie que la base de données est créée avec succès."""
        result = runner.invoke(app, ["init"])
        assert result.exit_code == 0
        assert "Base de données initialisée" in result.output


class TestProjectCreate:
    """Tests pour la commande ``project create``."""

    def test_project_create(self):
        """Crée un projet et vérifie l'affichage du récapitulatif."""
        result = runner.invoke(
            app,
            [
                "project",
                "create",
                "Mon Projet",
                "--description",
                "Description test",
                "--color",
                "#FF5733",
            ],
        )
        assert result.exit_code == 0
        assert "Projet créé" in result.output
        assert "Mon Projet" in result.output


class TestTaskAdd:
    """Tests pour la commande ``task add``."""

    def test_task_add(self):
        """Ajoute une tâche et vérifie le panel de sortie."""
        result = runner.invoke(
            app,
            [
                "task",
                "add",
                "Acheter du lait",
                "--priority",
                "high",
                "--tag",
                "courses",
                "--tag",
                "urgent",
            ],
        )
        assert result.exit_code == 0
        assert "Tâche créée" in result.output
        assert "Acheter du lait" in result.output
        assert "high" in result.output
        assert "courses" in result.output
        assert "urgent" in result.output


class TestTaskList:
    """Tests pour la commande ``task list``."""

    def test_task_list(self):
        """Liste les tâches et vérifie le tableau de sortie."""
        engine = TaskEngine()
        engine.create_task(title="Tâche A", priority=Priority.HIGH)
        engine.create_task(title="Tâche B", priority=Priority.LOW)

        result = runner.invoke(app, ["task", "list"])
        assert result.exit_code == 0
        assert "Tâches" in result.output
        assert "Tâche A" in result.output
        assert "Tâche B" in result.output
        assert "high" in result.output
        assert "low" in result.output


class TestTaskDone:
    """Tests pour la commande ``task done``."""

    def test_task_done(self):
        """Marque une tâche comme terminée."""
        engine = TaskEngine()
        task = engine.create_task(title="Tâche à finir")

        result = runner.invoke(app, ["task", "done", str(task.id)])
        assert result.exit_code == 0
        assert "Tâche terminée" in result.output
        assert "Tâche à finir" in result.output


class TestTaskDelete:
    """Tests pour la commande ``task delete``."""

    def test_task_delete(self):
        """Supprime une tâche avec l'option ``--force``."""
        engine = TaskEngine()
        task = engine.create_task(title="Tâche à supprimer")

        result = runner.invoke(
            app,
            ["task", "delete", str(task.id), "--force"],
        )
        assert result.exit_code == 0
        assert "Tâche supprimée" in result.output
        assert str(task.id) in result.output


class TestAnalyze:
    """Tests pour la commande ``analyze``."""

    def test_analyze_optimal_order(self):
        """Affiche le tableau d'ordre optimal des tâches."""
        engine = TaskEngine()
        a = engine.create_task(title="Préparer", priority=Priority.LOW)
        b = engine.create_task(title="Construire", priority=Priority.HIGH)
        c = engine.create_task(title="Déployer", priority=Priority.MEDIUM)
        engine.add_dependency(b.id, a.id)
        engine.add_dependency(c.id, b.id)

        result = runner.invoke(app, ["analyze"])
        assert result.exit_code == 0
        assert "Ordre optimal" in result.output
        assert "Préparer" in result.output
        assert "Construire" in result.output
        assert "Déployer" in result.output
