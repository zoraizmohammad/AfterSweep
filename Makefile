COMPOSE := docker compose -f docker-compose.yml -f docker-compose.dev.yml
START := $(COMPOSE) up --build --wait --wait-timeout 90

.PHONY: build up seed test test-ui stop clean

build:
	$(COMPOSE) build

up:
	$(START)

seed:
	$(START) backend
	$(COMPOSE) exec -T backend python manage.py seed_sweep

test:
	bash dev/test.sh

test-ui:
	bash dev/test-ui.sh

stop:
	$(COMPOSE) stop

# Keep the working database volume.
clean:
	$(COMPOSE) down --remove-orphans --rmi local
