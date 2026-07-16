PYTHON ?= python3.13
BACKEND := backend
FRONTEND := frontend
VENV := $(BACKEND)/.venv

.PHONY: setup dev dev-backend dev-frontend test clean

setup:
	$(PYTHON) -m venv $(VENV)
	$(VENV)/bin/pip install --upgrade pip
	$(VENV)/bin/pip install -r $(BACKEND)/requirements.txt
	cd $(FRONTEND) && npm install

dev:
	@echo "Backend on http://127.0.0.1:8000, frontend on http://127.0.0.1:5173 (Ctrl+C stops both)"
	@trap 'kill 0' INT TERM EXIT; \
	( cd $(BACKEND) && .venv/bin/uvicorn app.main:app --reload --port 8000 ) & \
	( cd $(FRONTEND) && npm run dev ) & \
	wait

dev-backend:
	cd $(BACKEND) && .venv/bin/uvicorn app.main:app --reload --port 8000

dev-frontend:
	cd $(FRONTEND) && npm run dev

test:
	cd $(BACKEND) && .venv/bin/python -m pytest tests/ -v

clean:
	rm -rf $(BACKEND)/sessions
