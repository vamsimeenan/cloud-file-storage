.PHONY: install lint format test security run docker-build up down

install:
	pip install -r requirements-dev.txt

lint:
	flake8 app tests
	black --check app tests

format:
	black app tests

test:
	pytest

security:
	bandit -r app

run:
	python run.py

docker-build:
	docker build -t cloud-file-storage:latest .

up:
	docker compose up --build

down:
	docker compose down
