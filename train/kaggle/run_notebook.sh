#!/bin/sh
# Corrobora la submission: ejecuta train/submission_notebook.ipynb en Kaggle (GPU T4) como notebook privado,
# espera a que termine, baja las salidas y agrega las líneas RESULTADO a resultados.log.
# Uso: sh train/kaggle/run_notebook.sh [rapido|validar]
#   rapido  -> prueba de humo (~20 min): solo I e Igr con 3 semillas + validación. Dice si el notebook corre de punta
#              a punta y si entrena como el pipeline. Su submission.csv NO es la final (no subirla como final).
#   validar -> notebook completo (v4, 5 configs x 5 semillas) + validación temporal (~2x tiempo).
#   (nada)  -> notebook completo tal cual está en el repo.
# Salidas: train/kaggle/_nb/out/
set -e
USUARIO=jhonatanacar; KERNEL=nexus-submission
HERE="$(cd "$(dirname "$0")" && pwd)"; B="$HERE/_nb"; NB="$B/k/submission_notebook.ipynb"
rm -rf "$B"; mkdir -p "$B/k"
cp "$HERE/../submission_notebook.ipynb" "$NB"
case "$1" in
  rapido)
    # agrega una línea al final de la celda de configuración (solo en la copia que se envía, no en el repo)
    printf '%s\n' "    \"OUT = '.'\\n\"," \
      "    \"CONFIGS = {k: CONFIGS[k] for k in ('I', 'Igr')}; SEEDS = [0, 1, 2]; VALIDAR = True  # MODO RAPIDO (prueba de humo)\"" > "$B/rapido.txt"
    sed -i "/^    \"OUT = '.'\"\$/{
r $B/rapido.txt
d
}" "$NB"
    grep -q 'MODO RAPIDO' "$NB" || { echo "no pude activar el modo rápido"; exit 1; } ;;
  validar)
    sed -i 's/VALIDAR = False/VALIDAR = True/' "$NB"
    grep -q 'VALIDAR = True' "$NB" || { echo "no pude activar VALIDAR"; exit 1; } ;;
esac
cat > "$B/k/kernel-metadata.json" <<JSON
{"id": "$USUARIO/$KERNEL", "title": "$KERNEL", "code_file": "submission_notebook.ipynb", "language": "python",
 "kernel_type": "notebook", "is_private": true, "enable_gpu": true, "enable_internet": false,
 "competition_sources": ["hackathon-ia-pucp-2026"], "dataset_sources": [], "kernel_sources": []}
JSON
MSYS_NO_PATHCONV=1 docker run --rm -e K="$USUARIO/$KERNEL" -v "$HOME/.kaggle:/root/.kaggle:ro" -v "$B:/b" -v "$HERE:/h" \
  python:3.12-slim sh -c '
export KAGGLE_API_TOKEN="$(cat /root/.kaggle/access_token)"; pip install -q kaggle==2.2.5 six 2>/dev/null
kaggle kernels push -p /b/k --accelerator NvidiaTeslaT4
visto=0; t0=$(date +%s)
while :; do
  s=$(kaggle kernels status "$K" 2>&1)
  case "$s" in *QUEUED*|*RUNNING*) visto=1;; esac
  if [ $visto = 1 ] || [ $(( $(date +%s) - t0 )) -gt 300 ]; then
    case "$s" in *COMPLETE*|*ERROR*|*CANCEL*) break;; esac
  fi
  sleep 30
done
echo "$s ($(( ($(date +%s) - t0) / 60 )) min)"
mkdir -p /b/out; kaggle kernels output "$K" -p /b/out >/dev/null 2>&1 || true
ls -la /b/out /b/out/models 2>/dev/null || true
python /h/resumen.py /b/out /h/resultados.log || true'
echo "salidas en $B/out"
