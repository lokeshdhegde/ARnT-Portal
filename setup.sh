#!/usr/bin/env bash
# ARTPortal - macOS setup. Run once on a new Mac (and again after pulling dependency changes).
# Installs Homebrew tools, MongoDB, the Python env and the web portal's npm packages, and creates .env
# in the project root. Afterwards start the app with ./run.sh.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$ROOT_DIR/apps/api/.venv"   # apps/api/venv is the Windows venv
MONGO_VERSION="8.0.4"
MONGO_DIR="$ROOT_DIR/.tools/mongodb-$MONGO_VERSION"

echo "===================================================================="
echo " ARTPortal - macOS Setup"
echo "===================================================================="

echo "[1/5] Homebrew..."
if ! command -v brew >/dev/null 2>&1; then
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
fi
eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null || /usr/local/bin/brew shellenv)"

echo "[2/5] uv, Node.js, Tesseract OCR..."
for formula in uv node tesseract; do
    brew list --formula "$formula" >/dev/null 2>&1 || brew install "$formula"
done

echo "[3/5] MongoDB..."
if command -v mongod >/dev/null 2>&1; then
    echo "    Using installed mongod: $(command -v mongod)"
elif [ -x "$MONGO_DIR/bin/mongod" ]; then
    echo "    Already in .tools/"
else
    # Official build into the project (no Homebrew tap needed)
    echo "    Downloading MongoDB $MONGO_VERSION into .tools/ (~80 MB)..."
    mkdir -p "$MONGO_DIR"
    curl -fSL "https://fastdl.mongodb.org/osx/mongodb-macos-$(uname -m)-$MONGO_VERSION.tgz" \
        | tar xz -C "$MONGO_DIR" --strip-components 1
fi

echo "[4/5] Python environment (apps/api/.venv)..."
[ -x "$VENV_DIR/bin/python" ] || uv venv --python 3.12 "$VENV_DIR"
uv pip install --python "$VENV_DIR/bin/python" -r "$ROOT_DIR/apps/api/pyproject.toml"

# npm ci (clean, lockfile-exact) rather than npm install: a node_modules tree copied from
# Windows has non-executable .bin shims and only win32 native binaries, which npm install keeps.
echo "Installing local Infosys signature verifier..."
npm ci --prefix "$ROOT_DIR/apps/api/qr-verifier"

echo "[5/5] Web portal packages..."
cd "$ROOT_DIR/apps/web"
npm ci

if [ ! -f "$ROOT_DIR/.env" ]; then
    cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
    echo "Created .env from .env.example (defaults work for local runs)."
fi

if [ "$(uname -m)" = "arm64" ]; then
    echo "Installing local semantic certificate reader..."
    "$VENV_DIR/bin/python" "$ROOT_DIR/scripts/setup_semantic_model.py"
fi

echo
echo "===================================================================="
echo " Setup complete. Start the app with: ./run.sh"
echo "===================================================================="
