"""Basic test to verify pytest setup."""
import pytest


@pytest.mark.unit
def test_pytest_working():
    """Verify pytest is working correctly."""
    assert True


@pytest.mark.unit
def test_imports():
    """Verify core dependencies can be imported."""
    import fastapi
    import pydantic
    import hypothesis
    import psycopg2
    import httpx
    
    assert fastapi is not None
    assert pydantic is not None
    assert hypothesis is not None
    assert psycopg2 is not None
    assert httpx is not None
