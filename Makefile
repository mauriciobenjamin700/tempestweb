VENV := .venv
PY := $(VENV)/bin/python
export VIRTUAL_ENV := $(CURDIR)/$(VENV)

.PHONY: setup lint type test test-js check fmt audit docs-build docs-deploy publish worktree-add worktree-list worktree-rm

setup:  ## Create venv, install deps (Python + JS test tooling)
	uv venv
	uv pip install -e ".[dev,server,cli]"
	npm install

lint:  ## ruff lint + format check (app only; _core excluded)
	$(VENV)/bin/ruff check .
	$(VENV)/bin/ruff format --check .

fmt:  ## auto-format + autofix
	$(VENV)/bin/ruff format .
	$(VENV)/bin/ruff check --fix .

type:  ## mypy --strict on the app package
	$(VENV)/bin/mypy tempestweb

test:  ## pytest
	$(VENV)/bin/pytest -q

test-js:  ## pure-JS client tests via node:test + jsdom
	node --test "tests/client/**/*.test.js"

check: lint type test test-js  ## everything; the gate every phase must pass

# --- release (runs on this machine; nothing depends on GitHub Actions) --------
PIP_AUDIT_VERSION := 2.10.1
# CVE-2026-137940 (pillow 13.0.0, newest on PyPI on 2026-12-26, no fixed version):
# INT32_MIN / -1 in ImageMath raises SIGFPE. Neither tempestweb nor ort-vision-sdk
# mentions ImageMath (`grep -rn ImageMath`). Drop the ID when a fixed pillow ships.
AUDIT_IGNORE := CVE-2026-137940
AUDIT_ARGS ?=

# Audits the committed resolution (`--locked`) with every extra. `--strict`
# fails when a package cannot be audited, so a lookup failure never reads as
# "no advisories". An ID in AUDIT_IGNORE needs its reason written here.
audit: ## Fail on any known advisory in the locked resolution (pip-audit)
	@req=$$(mktemp) && \
		uv export --locked --quiet --all-extras --no-dev --no-hashes --no-emit-project \
			--format requirements-txt -o "$$req" && \
		uvx pip-audit@$(PIP_AUDIT_VERSION) -r "$$req" --disable-pip --no-deps --strict \
			--progress-spinner off $(foreach id,$(AUDIT_IGNORE),--ignore-vuln $(id)) $(AUDIT_ARGS); \
		status=$$?; rm -f "$$req"; exit $$status

# Run from a clean checkout of the pushed tag. The PyPI token is typed at the
# hidden prompt or piped on stdin, never exported: the script refuses to start
# with UV_PUBLISH_TOKEN in its environment. DRY_RUN=1 does everything except
# the upload and the GitHub Release, and needs no token.
publish: ## Check, build, upload to PyPI and create the GitHub Release. Usage: make publish VERSION=X.Y.Z [DRY_RUN=1]
	@test -n "$(VERSION)" || (echo 'Usage: make publish VERSION=X.Y.Z [DRY_RUN=1]'; exit 1)
	uv run --no-project python scripts/publish.py --version $(VERSION) $(if $(DRY_RUN),--dry-run)

docs-build: ## Build the bilingual docs site into ./site/ (strict)
	uv run --extra docs mkdocs build --strict

# Run from a clean checkout of origin/main. Builds once (strict, both locales)
# and pushes that directory to gh-pages, which Pages serves as "Deploy from a
# branch". DRY_RUN=1 skips the push.
docs-deploy: ## Build the docs (strict) and push the site to gh-pages. Usage: make docs-deploy [DRY_RUN=1]
	uv run --no-project python scripts/deploy_docs.py $(if $(DRY_RUN),--dry-run)

# --- worktree tooling (one worktree per agent/phase) -------------------------
# Usage: make worktree-add ID=w1 SLUG=dom-patcher BASE=main
worktree-add:  ## create ../tempestweb-<ID> on branch feat/<ID>-<SLUG> off BASE
	git worktree add -b feat/$(ID)-$(SLUG) ../tempestweb-$(ID) $(or $(BASE),HEAD)

worktree-list:  ## list active worktrees
	git worktree list

# Usage: make worktree-rm ID=w1
worktree-rm:  ## remove a worktree (after merging/abandoning)
	git worktree remove ../tempestweb-$(ID)
