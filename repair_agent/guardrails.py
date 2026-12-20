from dataclasses import dataclass, field

from repair_agent.workspace import is_test_file


@dataclass(frozen=True)
class Limits:
    """Hard ceilings for one repair run."""

    max_attempts: int = 3
    max_steps: int = 12
    timeout_seconds: int = 300


@dataclass
class Budget:
    """Counts what one run has spent."""

    limits: Limits
    steps: int = 0
    attempts: int = 0
    seen: list[str] = field(default_factory=list)

    def spend_step(self) -> None:
        """Count one model step, refusing past the ceiling."""
        if self.steps >= self.limits.max_steps:
            raise RuntimeError("the step limit is reached")
        self.steps += 1

    def spend_attempt(self) -> None:
        """Count one patch attempt, refusing past the ceiling."""
        if self.attempts >= self.limits.max_attempts:
            raise RuntimeError("the attempt limit is reached")
        self.attempts += 1

    def remember_patch(self, signature: str) -> None:
        """Refuse a patch identical to one already tried."""
        if signature in self.seen:
            raise RuntimeError("the same patch was proposed twice")
        self.seen.append(signature)


def check_write(relative: str) -> None:
    """Refuse a path the agent may not write."""
    if is_test_file(relative):
        raise ValueError(f"{relative} is a test file and the agent does not edit tests")
    if not relative.endswith(".py"):
        raise ValueError("the agent only edits Python files")
