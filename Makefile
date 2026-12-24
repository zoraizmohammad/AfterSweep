COMPOSE := docker compose -f docker-compose.yml -f docker-compose.dev.yml

.PHONY: build up test stop clean

build:
	$(COMPOSE) build

up:
	$(COMPOSE) up --build --wait --wait-timeout 90

test:
	bash dev/test.sh

stop:
	$(COMPOSE) stop

# Keep the working database volume.
clean:
	$(COMPOSE) down --remove-orphans --rmi local
