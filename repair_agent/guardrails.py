from dataclasses import dataclass, field


@dataclass(frozen=True)
class Limits:
    """Hard ceilings for one repair run."""

    max_attempts: int = 3
    max_steps: int = 12
    timeout_seconds: int = 300


@dataclass
class Budget:
    """Counts the steps and patch attempts a run has spent."""

    limits: Limits
    steps: int = 0
    attempts: int = 0
    seen_patches: list[str] = field(default_factory=list)

    def spend_step(self) -> None:
        """Count one model step, refusing once the ceiling is reached."""
        if self.steps >= self.limits.max_steps:
            raise RuntimeError("the step limit is reached")
        self.steps += 1

    def spend_attempt(self) -> None:
        """Count one patch attempt, refusing once the ceiling is reached."""
        if self.attempts >= self.limits.max_attempts:
            raise RuntimeError("the attempt limit is reached")
        self.attempts += 1

    def remember_patch(self, signature: str) -> None:
        """Refuse a patch identical to one already tried."""
        if signature in self.seen_patches:
            raise RuntimeError("the same patch was proposed twice")
        self.seen_patches.append(signature)
