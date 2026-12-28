PYTHON ?= python3
.PHONY: all check
all:
	$(PYTHON) render.py

check:
	cd .. && shasum -a 256 -c paper/sources.sha256
	$(PYTHON) check.py
