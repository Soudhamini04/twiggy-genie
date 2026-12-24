import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db import Base, get_db, make_engine
from app.main import create_app
from scripts.seed import seed


@pytest.fixture(scope="session")
def test_engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("db") / "test.db"
    engine = make_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as db:
        seed(db)
        seed(db)  # A second seed must update records, not duplicate them.
    yield engine
    engine.dispose()


@pytest.fixture
def db(test_engine):
    with sessionmaker(bind=test_engine, expire_on_commit=False)() as session:
        yield session


@pytest.fixture
def client(test_engine):
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    with TestClient(create_app(factory)) as test_client:
        yield test_client
