"""NeuroTask — CLI intelligent de gestion de tâches avec analyse IA intégrée."""

__version__ = "0.1.0"


class NeuroTaskError(Exception):
    """Exception de base pour NeuroTask."""


class TaskNotFoundError(NeuroTaskError):
    """Levée lorsqu'une tâche n'est pas trouvée en base."""


class ProjectNotFoundError(NeuroTaskError):
    """Levée lorsqu'un projet n'est pas trouvé en base."""


class CircularDependencyError(NeuroTaskError):
    """Levée lorsqu'un cycle de dépendances est détecté."""


class InvalidDependencyError(NeuroTaskError):
    """Levée lorsqu'une dépendance est invalide (auto-dépendance ou inexistante)."""


class AIServiceUnavailableError(NeuroTaskError):
    """Levée lorsque le service IA (Ollama) n'est pas accessible."""
