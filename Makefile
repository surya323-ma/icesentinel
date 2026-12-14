.PHONY: install dev test lint run docker docker-run clean
install:
	pip install -r requirements-dev.txt
dev:
	uvicorn app.main:app --reload --port 8000
run:
	python -m app.cli serve --host 0.0.0.0 --port 8000
test:
	python -m pytest
lint:
	ruff check .
docker:
	docker build -t icesentinel .
docker-run:
	docker run --rm -p 8000:10000 -v icesentinel-data:/data icesentinel
demo:
	python -m app.cli analyze samples/sample_lake_michigan.mp4 -o output/demo --sample-every 2
clean:
	rm -rf data output .pytest_cache .ruff_cache
