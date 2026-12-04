# Shortcuts for lab 02. Type "make" to see the list.
#
#   make up           start broker, web and simulator
#   make subscribe    listen to what goes through the broker   (terminal 1)
#   make publish      send telemetry every 5 seconds           (terminal 2)
#
# Change the id or the filter without editing code:
#   make publish ID=sensor-cesar
#   make subscribe TOPIC=fablab/planta1/sensor-cesar/telemetria
#
# Logs for a single service (without service you see all of them):
#   make logs service=simulador
#
# On Windows without make, use the "docker compose ..." command of each recipe.

ID    ?= mi-sensor
TOPIC ?= fablab/\#
service ?=

COMPOSE := docker compose

.DEFAULT_GOAL := help
.PHONY: help up down logs ps publish subscribe

help: ## Show this help
	@grep -E '^[a-z]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*## "}{printf "  make %-10s %s\n", $$1, $$2}'

up: ## Start the lab in the background
	$(COMPOSE) up -d --build
	@echo "UI: http://localhost:8000"

down: ## Stop and remove the containers
	$(COMPOSE) down

logs: ## Follow the logs; service=broker|web|simulador for just one
	$(COMPOSE) logs -f $(service)

ps: ## Show which services are running
	$(COMPOSE) ps

publish: ## Publish telemetry every 5 s (ID=mi-sensor)
	$(COMPOSE) run --rm -e DISPOSITIVO_ID='$(ID)' cliente python publicar.py

subscribe: ## Print whatever reaches the broker (TOPIC=fablab/#)
	$(COMPOSE) run --rm -e TOPIC='$(TOPIC)' cliente python suscribir.py
