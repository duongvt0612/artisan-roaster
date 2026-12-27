#!/usr/bin/env bash
# Checks that must pass before a build of the LVG ERP fork is made: lint and tests of src/erp.
# Used by the "test" job of .circleci/config.yml and by .github/workflows/lvg-quality.yml.
# Installs nothing: src/requirements-dev.txt and src/requirements.txt must be installed already.
set -euo pipefail

cd "$(dirname "$0")/../src"
export QT_QPA_PLATFORM=offscreen

ruff check erp
python3 -m pylint --disable=C,R,E0401,E0611 --extension-pkg-allow-list=PyQt6 \
  --load-plugins=pylint.extensions.no_self_use,pylint.extensions.private_import erp
python3 -m pytest test/unitary/erp -q
