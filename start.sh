#!/bin/zsh
# Starts Ollama (model server) and Open WebUI (chat UI) locally.
cd "$(dirname "$0")"
export DATA_DIR="$PWD/webui-data"
export OLLAMA_BASE_URL=http://127.0.0.1:11434
export ENABLE_SIGNUP=false WEBUI_AUTH=false   # single-user, local only
export DEFAULT_MODEL_PARAMS='{"function_calling":"legacy"}'
export SCARF_NO_ANALYTICS=true DO_NOT_TRACK=true ANONYMIZED_TELEMETRY=false
pgrep -x ollama >/dev/null || (ollama serve >ollama.log 2>&1 &)
sleep 2
exec uvx --python 3.11 open-webui@latest serve --host 127.0.0.1 --port 8080
