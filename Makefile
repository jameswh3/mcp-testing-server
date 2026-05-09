.PHONY: help setup run test build deploy clean

help:
	@echo "MCP Diagnostic Server - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make setup        - Create virtual environment and install dependencies"
	@echo ""
	@echo "Local Development:"
	@echo "  make run          - Run server locally"
	@echo "  make test         - Run test suite"
	@echo ""
	@echo "Docker:"
	@echo "  make build        - Build Docker image"
	@echo ""
	@echo "Azure Deployment:"
	@echo "  make deploy       - Deploy to Azure (requires Azure CLI)"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean        - Remove build artifacts and cache"

setup:
	python -m venv venv
	. venv/bin/activate && pip install -r requirements.txt
	cp .env.example .env
	@echo "Setup complete! Next: make run or make test"

run:
	. venv/bin/activate && python src/server.py

test:
	. venv/bin/activate && python test_client.py

build:
	docker build -t mcp-diagnostic-server:latest .

deploy:
	./deploy.sh

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache/
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info

.PHONY: help setup run test build deploy clean
