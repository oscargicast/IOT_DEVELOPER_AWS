#!/usr/bin/env bash
# Compara un plan de Terraform con la lista exacta de cambios esperados.
#
#   terraform plan -out plan.out && terraform show -json plan.out > plan.json
#   pruebas/plan_seguro.sh plan.json pruebas/esperado.txt
#
# Una línea por recurso: "[import+]acciones dirección", por ejemplo
#   import+no-op aws_iot_thing.dispositivo
#   import+update aws_lambda_function.alarma
#   create aws_dynamodb_table.telemetria
# Los recursos que ya están en el state y no cambian (no-op) no se listan.
#
# Rechaza cualquier borrado o reemplazo, aunque esté en la lista: en este
# laboratorio no se borra nada que ya exista.
set -euo pipefail

plan=$1
esperado=$2

real=$(jq -r '
  (.resource_changes // [])[]
  | select(.mode == "managed")
  | ((if .change.importing then "import+" else "" end) + (.change.actions | join(",")) + " " + .address)
' "$plan" | grep -vE '^no-op ' | sort || true)

if borrados=$(grep -E '(^|[+,])delete' <<<"$real"); then
  echo "$borrados" | sed 's/^/RECHAZADO: /'
  exit 1
fi

if diferencias=$(diff <(grep -v '^\s*$' "$esperado" | sort) <(echo -n "$real" | grep -v '^\s*$' || true)); then
  echo "PLAN OK"
else
  echo "El plan no coincide con $esperado  (< esperado, > real):"
  echo "$diferencias"
  exit 1
fi
