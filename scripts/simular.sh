#!/usr/bin/env bash
# Roda as simulações do trabalho e gera as tabelas. Ajuda: scripts/simular.sh --help
exec python3 "$(dirname "$0")/simular.py" "$@"
