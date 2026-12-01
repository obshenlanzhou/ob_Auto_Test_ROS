#!/usr/bin/env bash

set -euo pipefail

workspace_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${workspace_root}/src/orbbec_camera_auto_test_ui:${PYTHONPATH:-}"
exec python3 -m orbbec_camera_auto_test_ui.feedback_server "$@"
