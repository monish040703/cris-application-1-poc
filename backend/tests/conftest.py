"""Explicit test configuration: never load developer credentials or connect by default."""

import importlib

import pytest
from fastapi.testclient import TestClient

from app.config import Settings

TEST_URL = "postgresql+psycopg://test@127.0.0.1:1/cris_isolated_test"


@pytest.fixture
def settings():
    return Settings(_env_file=None, app_env="test", database_url=TEST_URL)


@pytest.fixture
def main_module(monkeypatch):
    # main exports an app; intercept loading before its first import as well.
    monkeypatch.setattr(
        "app.config.load_settings",
        lambda: Settings(
            _env_file=None,
            app_env="test",
            database_url=TEST_URL,
        ),
    )
    return importlib.import_module("app.main")


@pytest.fixture
def application(main_module, settings):
    return main_module.create_app(settings)


@pytest.fixture
def client(application):
    with TestClient(application) as value:
        yield value
