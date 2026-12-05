import pytest

# Import the in_memory_db fixture function from the repository's conftest module
from tests.conftest import in_memory_db


# Wrap the fixture to behave like a pytest fixture in this module
@pytest.fixture
def db():
    # The in_memory_db fixture is a generator yielding a Session
    gen = in_memory_db()
    session = next(gen)
    try:
        yield session
    finally:
        try:
            next(gen)
        except StopIteration:
            pass

def test_a(db):
    # Assuming a model named Project exists in src/iso_assistant/db/models.py
    from src.iso_assistant.db.models import Project
    p = Project(name="A")
    db.add(p)
    db.commit()

def test_b(db):
    from src.iso_assistant.db.models import Project
    count = db.query(Project).count()
    assert count == 0, f"Expected 0 rows, found {count}"
