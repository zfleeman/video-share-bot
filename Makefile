IMAGE    := video-share-bot
PLATFORM := linux/amd64

# Tag images with the commit. "-dirty" marks builds that include uncommitted changes.
GIT_SHA := $(shell git rev-parse --short HEAD)$(shell git diff --quiet HEAD -- . || echo -dirty)

.PHONY: build lint test

build:
	docker build --platform $(PLATFORM) --build-arg GIT_SHA=$(GIT_SHA) -t $(IMAGE):$(GIT_SHA) .

lint:
	uv run ruff format --check . && uv run ruff check .

test:
	uv run pytest
