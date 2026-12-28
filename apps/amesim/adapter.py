"""Public interface between the generic bridge and the Amesim workflow."""
from apps.amesim.cli import main
from apps.amesim.runtime import Pilot

__all__ = ["doctor", "main"]


def doctor(home):
    return Pilot(home).doctor()
