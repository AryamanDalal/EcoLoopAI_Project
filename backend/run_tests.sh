#!/bin/bash
# Runs the backend test suite. If no virtualenv is active it activates ./.venv,
# creating it and installing requirements-dev.txt on the first run. Works from
# any directory; CI runs the equivalent `TESTING=true python -m pytest tests/`.

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1

echo -e "${BLUE}🧪 Running Backend Tests...${NC}\n"

if [[ -z "$VIRTUAL_ENV" ]]; then
    echo -e "${YELLOW}Virtual environment not detected${NC}"
    echo -e "${YELLOW}Attempting to activate .venv...${NC}\n"

    if [ -d ".venv" ]; then
        source .venv/bin/activate
        echo -e "${GREEN}Virtual environment activated${NC}\n"
    else
        echo -e "${YELLOW}No .venv found. Creating one and installing requirements-dev.txt"
        echo -e "(first run only; torch and transformers take several minutes)...${NC}\n"
        python3 -m venv .venv || { echo -e "${RED}Failed to create .venv${NC}"; exit 1; }
        source .venv/bin/activate
        pip install -r requirements-dev.txt || { echo -e "${RED}pip install failed${NC}"; exit 1; }
    fi
fi

# Makes settings load .env.test instead of .env (see app/core/settings.py).
export TESTING=true

echo -e "${BLUE}Running tests...${NC}\n"

# Warnings are left visible on purpose so local runs match CI output.
pytest tests/ \
    -v \
    --tb=short \
    --color=yes \
    -p no:cacheprovider

TEST_EXIT_CODE=$?

echo ""
if [ $TEST_EXIT_CODE -eq 0 ]; then
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${GREEN} All tests passed successfully!${NC}"
    echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
else
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${RED} Tests failed!${NC}"
    echo -e "${RED}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
fi

exit $TEST_EXIT_CODE
