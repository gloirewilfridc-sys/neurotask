"""Intégration IA via Ollama."""

from __future__ import annotations

import dataclasses
import json
import os
import uuid
from typing import TYPE_CHECKING

import ollama

from neurotask import AIServiceUnavailableError, NeuroTaskError
from neurotask.database import get_session
from neurotask.engine import TaskEngine
from neurotask.models import Status, Task

if TYPE_CHECKING:
    from collections.abc import Sequence

_DEFAULT_MODEL = os.environ.get("NEUROTASK_MODEL", "llama3.2")


@dataclasses.dataclass
class TaskInsight:
    """Analyse IA pour une tâche unitaire."""

    task_id: uuid.UUID
    real_complexity: int
    justification: str
    implicit_dependencies: list[uuid.UUID]
    recommended_order: int


@dataclasses.dataclass
class AIAnalysis:
    """Résultat d'une analyse IA sur un ensemble de tâches."""

    insights: list[TaskInsight]
    overall_order: list[uuid.UUID]
    summary: str


class AIEngine:
    """Moteur d'analyse IA via Ollama."""

    def __init__(self, model: str | None = None) -> None:
        """Initialise le moteur IA.

        Args:
            model: Nom du modèle Ollama. Par défaut
                ``llama3.2`` ou ``NEUROTASK_MODEL``.
        """
        self.model = model or _DEFAULT_MODEL

    def _chat(self, system: str, user: str) -> str:
        """Envoie une requête chat à Ollama et retourne le contenu texte.

        Raises:
            AIServiceUnavailableError: Si Ollama n'est pas accessible.
        """
        try:
            response = ollama.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
        except (ConnectionError, ollama.ResponseError, ollama.RequestError) as exc:
            raise AIServiceUnavailableError(
                f"Le service IA (Ollama) n'est pas accessible : {exc}"
            ) from exc
        return response["message"]["content"]

    def analyze_tasks(self, tasks: Sequence[Task]) -> AIAnalysis:
        """Analyse un ensemble de tâches pour produire des insights.

        Demande à l'IA :

        * une complexité réelle (1–10) pour chaque tâche,
        * les dépendances implicites entre tâches,
        * un ordre d'exécution recommandé avec justifications.

        Args:
            tasks: Liste des tâches à analyser.

        Returns:
            Instance ``AIAnalysis`` structurée.

        Raises:
            AIServiceUnavailableError: Si Ollama n'est pas accessible.
            NeuroTaskError: Si la réponse de l'IA est invalide.
        """
        if not tasks:
            return AIAnalysis(insights=[], overall_order=[], summary="")

        system = (
            "Tu es un expert en gestion de projet logiciel. "
            "Tu dois analyser une liste de tâches et produire UNIQUEMENT "
            "un objet JSON strict avec ces champs :\n"
            "  insights : liste d'objets {task_id (string UUID), "
            "real_complexity (int 1-10), justification (string), "
            "implicit_dependencies (liste de string UUID), "
            "recommended_order (int)}\n"
            "  overall_order : liste de string UUID dans l'ordre recommandé\n"
            "  summary : string (synthèse générale)\n"
            "N'ajoute aucun texte en dehors du JSON."
        )

        user_lines = []
        for t in tasks:
            deps = [str(d.id) for d in t.depends_on]
            user_lines.append(
                f"- ID={t.id} | Title='{t.title}' | "
                f"Description='{t.description or ''}' | "
                f"Priority={t.priority.value} | "
                f"CurrentComplexity={t.complexity} | "
                f"ExplicitDeps={deps}"
            )
        user = "\n".join(user_lines)

        raw = self._chat(system, user)
        # Nettoie d'éventuels backticks markdown
        cleaned = raw.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise NeuroTaskError(
                f"Réponse IA invalide (JSON attendu) : {exc}"
            ) from exc

        insights = []
        for item in data.get("insights", []):
            dep_ids = [
                uuid.UUID(d) for d in item.get("implicit_dependencies", [])
            ]
            insights.append(
                TaskInsight(
                    task_id=uuid.UUID(item["task_id"]),
                    real_complexity=int(item["real_complexity"]),
                    justification=item["justification"],
                    implicit_dependencies=dep_ids,
                    recommended_order=int(item["recommended_order"]),
                )
            )

        overall_order = [
            uuid.UUID(u) for u in data.get("overall_order", [])
        ]

        return AIAnalysis(
            insights=insights,
            overall_order=overall_order,
            summary=data.get("summary", ""),
        )

    def estimate_complexity(self, task: Task) -> int:
        """Estime la complexité réelle d'une tâche (1–10).

        Args:
            task: Tâche à analyser.

        Returns:
            Score de complexité entre 1 et 10.

        Raises:
            AIServiceUnavailableError: Si Ollama n'est pas accessible.
            NeuroTaskError: Si la réponse est invalide.
        """
        system = (
            "Tu es un chef de projet technique. "
            "Réponds UNIQUEMENT par un entier entre 1 et 10 "
            "représentant la complexité de la tâche. "
            "1 = trivial, 10 = extrêmement complexe."
        )
        user = (
            f"Titre : {task.title}\n"
            f"Description : {task.description or 'Aucune'}\n"
            f"Priorité actuelle : {task.priority.value}"
        )

        raw = self._chat(system, user).strip()
        try:
            score = int(raw.split()[0])
        except (ValueError, IndexError) as exc:
            raise NeuroTaskError(
                f"Réponse IA inattendue pour la complexité : {raw}"
            ) from exc

        return max(1, min(10, score))

    def generate_report(self, project_id: uuid.UUID | None = None) -> str:
        """Génère un rapport de productivité complet en Markdown.

        Agrège les statistiques du projet (ou de toutes les tâches)
        et demande à l'IA de rédiger un rapport personnalisé.

        Args:
            project_id: Restreindre à un projet. ``None`` = global.

        Returns:
            Rapport au format Markdown.

        Raises:
            AIServiceUnavailableError: Si Ollama n'est pas accessible.
        """
        engine = TaskEngine()
        tasks = engine.list_tasks(project_id=project_id)

        total = len(tasks)
        done = sum(1 for t in tasks if t.status == Status.DONE)
        todo = sum(1 for t in tasks if t.status == Status.TODO)
        in_progress = sum(1 for t in tasks if t.status == Status.IN_PROGRESS)
        avg_complexity = (
            sum(t.complexity for t in tasks) / total if total else 0
        )
        high_priority = sum(
            1 for t in tasks if t.priority.value in ("high", "critical")
        )

        system = (
            "Tu es un coach de productivité pour équipes de développement. "
            "Rédige un rapport de productivité en Markdown (titres, listes, "
            "tableaux si besoin). Sois concis, pertinent et encourageant."
        )

        user = (
            f"Statistiques du projet :\n"
            f"- Tâches totales : {total}\n"
            f"- Terminées : {done}\n"
            f"- En cours : {in_progress}\n"
            f"- À faire : {todo}\n"
            f"- Complexité moyenne : {avg_complexity:.1f}/10\n"
            f"- Tâches haute/critique priorité : {high_priority}\n\n"
            f"Rédaige un rapport avec :\n"
            f"1. Résumé des accomplissements\n"
            f"2. Points de vigilance\n"
            f"3. Recommandations personnalisées\n"
            f"4. Prochaines étapes suggérées"
        )

        return self._chat(system, user)
