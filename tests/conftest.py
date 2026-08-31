import pathlib
import pytest

FIXTURES = pathlib.Path(__file__).resolve().parent.parent / "app" / "samples"


def load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8", errors="replace")


@pytest.fixture
def rich_profile() -> str:
    """A well-populated real profile (captured live)."""
    return load("satyanadella.html")


@pytest.fixture
def no_education_profile() -> str:
    """A real profile whose alumniOf array is present but empty."""
    return load("jeffweiner08.html")


@pytest.fixture
def gates_profile() -> str:
    return load("williamhgates.html")
