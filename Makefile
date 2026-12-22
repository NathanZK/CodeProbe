.PHONY: setup run test

setup:
	uv sync
	npm ci --omit=dev

run:
	uv run codeprobe serve

test:
	uv run pytest -q
