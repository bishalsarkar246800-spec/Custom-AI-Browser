#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
APP_NAME="Retro Browser.app"
APP_DIR="$PROJECT_DIR/$APP_NAME"
CONTENTS_DIR="$APP_DIR/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"

echo "=== Building $APP_NAME ==="

# Ensure icons exist
if [ ! -f "$PROJECT_DIR/assets/app_icon.icns" ]; then
  "$PROJECT_DIR/venv/bin/python" "$PROJECT_DIR/packaging/generate_icons.py"
fi

rm -rf "$APP_DIR"
mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

cp "$PROJECT_DIR/packaging/Info.plist" "$CONTENTS_DIR/Info.plist"
cp "$PROJECT_DIR/assets/app_icon.icns" "$RESOURCES_DIR/app_icon.icns"

cat > "$MACOS_DIR/RetroBrowser" <<EOF
#!/usr/bin/env bash
set -euo pipefail

BUNDLE_ROOT="\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/../../.." && pwd)"
if [ -f "\$BUNDLE_ROOT/src/main.py" ]; then
  PROJ_ROOT="\$BUNDLE_ROOT"
else
  PROJ_ROOT="$PROJECT_DIR"
fi

cd "\$PROJ_ROOT"
if [ ! -d "venv" ]; then
  python3 -m venv venv
  ./venv/bin/python -m pip install --upgrade pip --quiet
  ./venv/bin/pip install -r requirements.txt --quiet
fi

exec ./venv/bin/python src/main.py
EOF

chmod +x "$MACOS_DIR/RetroBrowser"
echo "Built $APP_DIR successfully."
