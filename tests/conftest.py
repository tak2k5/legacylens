import pytest
from fake import FIX

from legacylens.index import Index


@pytest.fixture(scope="session")
def idx():
    return Index.build(FIX)
