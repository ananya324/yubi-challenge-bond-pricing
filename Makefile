PYTHON ?= python3

.PHONY: run test docker-run clean

# One command: prices the sample bonds + runs the throughput benchmark (~20-40 s).
run:
	PYTHONPATH=src PYTHONHASHSEED=0 $(PYTHON) -m bondengine

test:
	$(PYTHON) -m pytest -q

docker-run:
	docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine

clean:
	rm -rf output/*.csv .pytest_cache
