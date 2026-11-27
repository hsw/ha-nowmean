#!/bin/sh
# Run the tests against an older Home Assistant release on Linux (CI, or a python container with a C++ compiler).
#   scripts/test-ha-release.sh [PHCC_VERSION [PYTHON]]   (default: the oldest supported release, 2025.7)
# Home Assistant publishes its own test package (pytest-homeassistant) only from 2026.11; older releases are tested
# with the community package that tracked them (pytest-homeassistant-custom-component), installed under that
# release's own version constraints. .github/workflows/validate.yml maps each release to its package version.
set -eu
PHCC=${1:-0.13.264}  # 0.13.264 = Home Assistant 2025.7.4
PY=${2:-3.13}
VENV=.venv-ha-$PHCC
uv venv -q -p "$PY" "$VENV"
uv pip install -q -p "$VENV" "pytest-homeassistant-custom-component==$PHCC" "epaper-dithering==6.1.1"
HA=$("$VENV/bin/python" -c "import homeassistant, os; print(os.path.dirname(homeassistant.__file__))")
REQS=$("$VENV/bin/python" -c "
import json
def reqs(domain):
    return json.load(open('$HA/components/' + domain + '/manifest.json')).get('requirements', [])
r = reqs('bluetooth') + reqs('usb')
r += [x for x in reqs('esphome') if x.startswith('aioesphomeapi')]  # some releases' serialx (usb) imports it
print(' '.join(r))")
uv pip install -q -p "$VENV" -c "$HA/package_constraints.txt" \
  "pytest-homeassistant-custom-component==$PHCC" "epaper-dithering==6.1.1" $REQS
# some releases leave pycares open and get pycares 5, which their aiodns cannot import
"$VENV/bin/python" -c "import aiodns" 2>/dev/null || uv pip install -q -p "$VENV" "pycares<5"
"$VENV/bin/python" -c "import homeassistant.const as c; print('Home Assistant', c.__version__)"
"$VENV/bin/python" -m pytest -q tests -p no:respx -p no:warnings
