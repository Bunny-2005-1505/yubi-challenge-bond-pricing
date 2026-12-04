.PHONY: run run-local test
# One command: build container and run end-to-end on sample data (< 1 min)
run:
	docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine
run-local:
	PYTHONPATH=src python -m bondengine
test:
	PYTHONPATH=src python -m pytest -q
