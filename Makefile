.PHONY: install dev test lint demo sim run docker
install: ; pip install -e .
dev:     ; pip install -e ".[dev]"
test:    ; pytest -q
lint:    ; ruff check src tests
demo:    ; astra demo --hours 24
sim:     ; astra run --sim --speed 60
run:     ; astra run
docker:  ; docker compose up -d --build
