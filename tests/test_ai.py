"""Tests unitaires pour le moteur IA."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import pytest

from neurotask import AIServiceUnavailableError, NeuroTaskError
from neurotask.ai import AIAnalysis, AIEngine, TaskInsight
from neurotask.models import Priority, Status, Task


class FakeTask:
    """Mock minimal compatible avec les signatures AIEngine."""

    def __init__(
        self,
        title: str,
        description: str | None = None,
        priority: Priority = Priority.MEDIUM,
        complexity: int = 5,
    ):
        self.id = uuid.uuid4()
        self.title = title
        self.description = description
        self.priority = priority
        self.complexity = complexity
        self.depends_on = []
        self.status = Status.TODO


@pytest.fixture
def ai_engine():
    """Instance AIEngine avec modèle factice."""
    return AIEngine(model="dummy")


class TestAnalyzeTasks:
    """Tests pour AIEngine.analyze_tasks."""

    def test_empty_tasks(self, ai_engine):
        """Aucune tâche → résultat vide."""
        result = ai_engine.analyze_tasks([])
        assert result == AIAnalysis(insights=[], overall_order=[], summary="")

    @patch("neurotask.ai.ollama.chat")
    def test_analyze_returns_structured_data(self, mock_chat, ai_engine):
        """Parse correctement la réponse JSON structurée."""
        task = FakeTask(title="Coder l'API", description="REST CRUD")
        fake_response = {
            "message": {
                "content": json.dumps({
                    "insights": [
                        {
                            "task_id": str(task.id),
                            "real_complexity": 7,
                            "justification": "Nécessite auth + tests",
                            "implicit_dependencies": [],
                            "recommended_order": 1,
                        },
                    ],
                    "overall_order": [str(task.id)],
                    "summary": "Une tâche bien définie.",
                }),
            },
        }
        mock_chat.return_value = fake_response

        result = ai_engine.analyze_tasks([task])
        assert len(result.insights) == 1
        assert result.insights[0].real_complexity == 7
        assert result.overall_order == [task.id]
        assert result.summary == "Une tâche bien définie."

    @patch("neurotask.ai.ollama.chat")
    def test_analyze_invalid_json_raises(self, mock_chat, ai_engine):
        """Lève NeuroTaskError si la réponse n'est pas du JSON."""
        task = FakeTask(title="T")
        mock_chat.return_value = {"message": {"content": "pas du json"}}
        with pytest.raises(NeuroTaskError):
            ai_engine.analyze_tasks([task])

    @patch("neurotask.ai.ollama.chat", side_effect=ConnectionError("refused"))
    def test_analyze_ollama_down(self, _mock, ai_engine):
        """Lève AIServiceUnavailableError si Ollama est indisponible."""
        task = FakeTask(title="T")
        with pytest.raises(AIServiceUnavailableError):
            ai_engine.analyze_tasks([task])


class TestEstimateComplexity:
    """Tests pour AIEngine.estimate_complexity."""

    @patch("neurotask.ai.ollama.chat")
    def test_estimate_returns_int(self, mock_chat, ai_engine):
        """Retourne l'entier extrait de la réponse."""
        task = FakeTask(title="Simple fix")
        mock_chat.return_value = {"message": {"content": "3"}}
        score = ai_engine.estimate_complexity(task)
        assert score == 3

    @patch("neurotask.ai.ollama.chat")
    def test_estimate_clamps_out_of_range(self, mock_chat, ai_engine):
        """Borne le score entre 1 et 10."""
        task = FakeTask(title="Big refactor")
        mock_chat.return_value = {"message": {"content": "15"}}
        score = ai_engine.estimate_complexity(task)
        assert score == 10

    @patch("neurotask.ai.ollama.chat")
    def test_estimate_invalid_response(self, mock_chat, ai_engine):
        """Lève NeuroTaskError sur réponse non numérique."""
        task = FakeTask(title="T")
        mock_chat.return_value = {"message": {"content": "inconnu"}}
        with pytest.raises(NeuroTaskError):
            ai_engine.estimate_complexity(task)

    @patch("neurotask.ai.ollama.chat", side_effect=ConnectionError("refused"))
    def test_estimate_ollama_down(self, _mock, ai_engine):
        """Lève AIServiceUnavailableError si Ollama est down."""
        task = FakeTask(title="T")
        with pytest.raises(AIServiceUnavailableError):
            ai_engine.estimate_complexity(task)


class TestGenerateReport:
    """Tests pour AIEngine.generate_report."""

    @patch("neurotask.ai.ollama.chat")
    def test_generate_returns_markdown(self, mock_chat, ai_engine):
        """Le rapport est retourné tel quel."""
        mock_chat.return_value = {
            "message": {"content": "# Rapport\n\n- Point 1\n- Point 2"},
        }
        report = ai_engine.generate_report()
        assert report.startswith("# Rapport")

    @patch("neurotask.ai.ollama.chat", side_effect=ConnectionError("refused"))
    def test_generate_ollama_down(self, _mock, ai_engine):
        """Lève AIServiceUnavailableError si Ollama est down."""
        with pytest.raises(AIServiceUnavailableError):
            ai_engine.generate_report()
