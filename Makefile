.PHONY: run fast test deck
run:      ## full pipeline (downloads ~310 MB Criteo once)
	python scripts/run_pipeline.py
fast:     ## skip the 14M-row Criteo step
	python scripts/run_pipeline.py --skip-criteo
test:
	pytest -q
deck:     ## needs node and pptxgenjs
	python scripts/deck_data.py && node scripts/build_deck.js
