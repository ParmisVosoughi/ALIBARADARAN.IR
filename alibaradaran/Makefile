PYTHON ?= python
COMPOSE ?= docker compose

.PHONY: setup run migrate seed test test-fast lint format check regression docker-up docker-down backup restore clean

setup:
	$(PYTHON) -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip && pip install -r requirements-dev.txt

run:
	$(PYTHON) manage.py runserver

migrate:
	$(PYTHON) manage.py migrate

seed:
	$(PYTHON) manage.py seed_demo --with-completed

test:
	pytest -q

test-fast:
	pytest -q -c /dev/null tests/test_scoring.py tests/test_watcher.py tests/test_frontend_contract.py tests/test_static_security.py

lint:
	ruff check .
	bandit -q -r platform_core api webui config -x platform_core/migrations

format:
	ruff format .

check:
	$(PYTHON) manage.py check
	$(PYTHON) manage.py check_migration_drift
	$(PYTHON) manage.py check_frontend_freeze
	$(PYTHON) manage.py makemigrations --check --dry-run

regression:
	$(PYTHON) scripts/capture_django_regression.py
	$(PYTHON) scripts/compare_frontend_regression.py

docker-up:
	$(COMPOSE) up --build

docker-down:
	$(COMPOSE) down

backup:
	$(PYTHON) scripts/backup.py

restore:
	@test -n "$(FILE)" || (echo "Usage: make restore FILE=backups/<file>.dump.enc" && exit 1)
	$(PYTHON) scripts/restore.py "$(FILE)" --confirm

clean:
	rm -rf .pytest_cache .ruff_cache htmlcov staticfiles tests/frontend_regression/current
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
