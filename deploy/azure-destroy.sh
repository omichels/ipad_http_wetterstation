#!/usr/bin/env bash
#
# Raeumt das Azure-Deployment wieder ab. Loescht die komplette Resource
# Group - also auch alles, was sonst noch darin liegt.
#
set -euo pipefail

RG=${RG:-rg-ipad-wetterstation}
export PYTHONWARNINGS=ignore

if [[ "$(az group exists -n "$RG")" != "true" ]]; then
    echo "Resource Group $RG existiert nicht."
    exit 0
fi

echo "Folgendes wird geloescht (Resource Group $RG):"
az resource list -g "$RG" --query "[].{Name:name, Typ:type}" -o table

read -r -p $'\nWirklich loeschen? Zum Bestaetigen den Namen eintippen: ' answer
if [[ "$answer" != "$RG" ]]; then
    echo "Abgebrochen."
    exit 1
fi

az group delete -n "$RG" --yes
echo "Geloescht. Gegenprobe: az group exists -n $RG -> $(az group exists -n "$RG")"
