.PHONY: build check check-all ci lint lint-actions lint-docker lint-markdown lint-shell \
	manifest publish test test-all test-host test-unit

# Param DISTRO: which distribution to act on, such as debian
distro = $(or $(DISTRO),$(error DISTRO is missing, name one of $(DISTROS), such as DISTRO=debian))
# Param DISTROS: the set every *-all target walks
DISTROS ?= arch debian ubuntu fedora centos
# Param PLATFORMS: the platforms test-all walks
PLATFORMS ?= linux/amd64 linux/arm64
# Param IMAGE: image reference the test targets probe (default: the local build)
IMAGE ?= base-$(distro):local
# Param PLATFORM: platform the contract test runs under; empty means the host's
PLATFORM ?=
# Param REPO: the published repository that manifest looks at
repo = $(or $(REPO),$(error REPO is missing, such as REPO=ghcr.io/kevinveenbirkenbach/base-debian))

# Build DISTRO for the host's platform and load it into the local docker daemon.
build:
	@bash scripts/build/image.sh --distro $(distro) --load

# Build every declared platform of DISTRO without publishing; proves the build.
check:
	@bash scripts/build/image.sh --distro $(distro)

# Run `check` for every distribution.
check-all:
	@for distro in $(DISTROS); do bash scripts/build/image.sh --distro $$distro || exit 1; done

ci: lint test-unit test-all

lint: lint-shell lint-docker lint-actions lint-markdown

lint-actions:
	@if command -v actionlint >/dev/null; then actionlint; \
	else docker run --rm -v "$(CURDIR):/repo" -w /repo rhysd/actionlint:latest -color; fi

lint-docker:
	@if command -v hadolint >/dev/null; then hadolint Dockerfile; \
	else docker run --rm -i hadolint/hadolint:latest hadolint - < Dockerfile; fi

lint-markdown:
	@if command -v markdownlint-cli2 >/dev/null; then markdownlint-cli2; \
	else docker run --rm -v "$(CURDIR):/workdir" davidanson/markdownlint-cli2:latest; fi

lint-shell:
	@if command -v shellcheck >/dev/null; then \
		shellcheck -e SC1091 scripts/build/*.sh scripts/test/*.sh tests/stubs/*.sh tests/unit/scripts/*.sh \
			scripts/installation/*.sh scripts/installation/*/*.sh; \
	else \
		docker run --rm -v "$(CURDIR):/mnt" -w /mnt koalaman/shellcheck:stable \
			-e SC1091 scripts/build/*.sh scripts/test/*.sh tests/stubs/*.sh tests/unit/scripts/*.sh \
			scripts/installation/*.sh scripts/installation/*/*.sh; \
	fi

# Prove DISTRO's published tags carry the declared platforms and agree with each other.
manifest:
	@bash scripts/test/manifest.sh $(distro) $(repo)

# Publish every distribution: `latest` plus the major release, unless it rolls.
# Param OWNER: required; see scripts/build/publish.sh
publish:
	@bash scripts/build/publish.sh

# Prove IMAGE keeps the toolchain contract consumers build on.
test:
	@bash scripts/test/contract.sh $(IMAGE) $(PLATFORM)

test-all:
	@for distro in $(DISTROS); do \
		for platform in $(PLATFORMS); do \
			echo "=== $$distro $$platform ==="; \
			LOAD_TAG="base-$$distro:probe" bash scripts/build/image.sh \
				--distro $$distro --load --platform $$platform || exit 1; \
			bash scripts/test/contract.sh "base-$$distro:probe" $$platform || exit 1; \
		done; \
	done

test-host:
	@for distro in $(DISTROS); do \
		bash scripts/build/image.sh --distro $$distro --load || exit 1; \
		bash scripts/test/contract.sh base-$$distro:local || exit 1; \
	done

test-unit:
	@for script in tests/unit/scripts/*.sh; do bash $$script || exit 1; done
	@PYTHONPATH=scripts python3 -m unittest discover -s tests/unit -t .
