from repair_agent.runner import TestResult

PASS = "PASS"
CLOSER = "CLOSER"
WORSE = "WORSE"


def verdict(best: TestResult, current: TestResult) -> str:
    """Return PASS, CLOSER or WORSE for one attempt against the best run so far."""
    if current.ok:
        return PASS
    if current.broken and not best.broken:
        return WORSE
    if current.badness > best.badness:
        return WORSE
    if current.badness < best.badness:
        return CLOSER
    if current.passed > best.passed:
        return CLOSER
    # An attempt that changes nothing is reverted, so it counts as worse.
    return WORSE


def explain(state: str) -> str:
    """Return one plain line describing a verdict."""
    if state == PASS:
        return "everything passes"
    if state == CLOSER:
        return "fewer failures than before, so the patch stays"
    return "no improvement or new breakage, so the patch is reverted"
