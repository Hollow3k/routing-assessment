"""Turns checkpoint findings into a short list a driver can read."""

from dataclasses import dataclass

from .models import Checkpoint
from .risk import Finding


@dataclass
class Problem:
    worst: Finding
    start: Checkpoint
    end: Checkpoint


def group_problems(checkpoints, findings_by_checkpoint):
    """Joins neighbouring checkpoints that share a condition and level, worst first."""
    problems, active = [], {}
    for checkpoint, findings in zip(checkpoints, findings_by_checkpoint):
        current = {}
        for finding in findings:
            key = (finding.condition, finding.level)
            problem = active.get(key)
            if problem is None:
                problem = Problem(finding, checkpoint, checkpoint)
                problems.append(problem)
            else:
                problem.end = checkpoint
                if finding.value > problem.worst.value:
                    problem.worst = finding
            current[key] = problem
        active = current
    return sorted(problems, key=lambda p: (-p.worst.level, p.start.mile))
