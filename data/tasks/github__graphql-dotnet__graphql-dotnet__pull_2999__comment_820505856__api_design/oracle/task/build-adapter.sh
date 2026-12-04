#!/usr/bin/env bash
set -euo pipefail

file="${REPO_DIR:?}/src/GraphQL/Validation/ValidationOptions.cs"

if ! grep -q 'public ValidationOptions()' "$file"; then
  python3 - "$file" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
text = text.replace(
    "    public readonly struct ValidationOptions\n    {\n",
    "    public readonly struct ValidationOptions\n    {\n"
    "        public ValidationOptions()\n"
    "        {\n"
    "            Rules = null;\n"
    "            CancellationToken = default;\n"
    "        }\n\n",
    1,
)
path.write_text(text)
PY
fi
