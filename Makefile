.PHONY: install test serve serve-local ask web
install:
	pip install -r requirements.txt
test:            ## runs fully offline with a fake model: no API key needed
	pytest -q
serve:           ## live Wikipedia + Claude on :8003 (needs `ant auth login` or ANTHROPIC_API_KEY)
	uvicorn lerno.api:app --app-dir src --port 8003
serve-local:     ## same, but answers only from the files in sample_corpus/
	LERNO_SOURCE=sample_corpus uvicorn lerno.api:app --app-dir src --port 8003
ask:             ## make ask Q="why does a large learning rate diverge?"
	python scripts/ask.py "$(Q)"
web:             ## the website on :7860 (sources, fact checker and code scanner work without a key)
	uvicorn web.server:app --port 7860
