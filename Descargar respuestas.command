#!/bin/zsh
# Descarga privada bajo demanda; el servidor guarda sin depender de este Mac.
set -u
cd -- "${0:A:h}"
if [[ -x .venv/bin/python ]]; then
    runner="$PWD/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    runner="$(command -v python3)"
else
    print 'No se encontró Python. Usa el entorno configurado del proyecto.'
    exit 1
fi
result=0
"$runner" manage.py export || result=$?
if (( result != 0 )); then
    print '\nNo se pudo descargar. La copia anterior no se ha reemplazado.'
fi
if [[ -t 0 ]]; then
    print '\nPulsa Enter para cerrar esta ventana.'
    read -r
fi
exit "$result"
