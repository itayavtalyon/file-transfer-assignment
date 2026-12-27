set shell := ["bash", "-euo", "pipefail", "-c"]

install:
    uv sync

lint:
    uv run ruff check src tests

typecheck:
    uv run mypy

test:
    uv run pytest -m "not real_transfer" --cov=lib --cov=source --cov=target --cov-report=term-missing

test-real:
    uv run pytest tests/test_real_transfer.py -v
