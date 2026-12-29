PYTHON ?= python3
PY := .venv/bin/python

.PHONY: setup run test firmware benchmark
setup:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m tickerlight

test:
	$(PY) -m unittest discover -s tests -v
	mkdir -p output
	$(CXX) -std=c++11 -Wall -Wextra -Werror tests/firmware.cpp -o output/test-firmware
	./output/test-firmware
	$(CXX) -std=c++17 -Wall -Wextra -Werror tests/edge.cpp -o output/test-edge
	./output/test-edge

firmware:
	$(PY) -m platformio run -d firmware

benchmark:
	$(PY) -m tickerlight.lab benchmark
