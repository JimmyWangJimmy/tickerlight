PYTHON ?= python3
PY := .venv/bin/python

.PHONY: setup run test firmware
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

firmware:
	$(PY) -m platformio run -d firmware
