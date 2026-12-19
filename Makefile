.PHONY: test demo verify faults benchmark quality clean

PYTHON ?= python3

test:
	$(PYTHON) -m unittest discover -s tests -v

demo:
	$(PYTHON) -m execaudit.cli demo --output output/demo

verify:
	$(PYTHON) -m execaudit.cli verify output/demo

faults:
	$(PYTHON) -m execaudit.cli fault-check

benchmark:
	$(PYTHON) -m benchmarks.bench_throughput

quality:
	$(PYTHON) -m compileall -q execaudit tests benchmarks
	$(PYTHON) -m unittest discover -s tests -v
	$(PYTHON) -m execaudit.cli fault-check

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf build dist *.egg-info output
