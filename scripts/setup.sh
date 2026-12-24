#!/usr/bin/env bash
# Tạo môi trường Python riêng cho skill (Pillow + numpy). In ra đường dẫn python để dùng.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
[ -x "$ROOT/.venv/bin/python" ] || python3 -m venv "$ROOT/.venv"
"$ROOT/.venv/bin/python" -c "import PIL, numpy" 2>/dev/null || "$ROOT/.venv/bin/pip" -q install -r "$ROOT/requirements.txt" >&2
echo "$ROOT/.venv/bin/python"
