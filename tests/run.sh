#!/bin/bash
# Everything that needs no running desktop. `bin/omarchy-keys doctor` is the live check.
set -euo pipefail
cd "$(dirname "$0")/.."
for t in chord resolve actions rows; do node "tests/$t.test.js"; done
python3 -W ignore -m unittest tests.test_cli tests.test_static
