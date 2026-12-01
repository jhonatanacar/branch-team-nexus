#!/bin/sh
# Prueba larga de reproducibilidad (~8 h, GPU T4, 0 envíos): ver train/kaggle/prueba8h.py.
# Uso: sh train/kaggle/run_prueba8h.sh lanzar   -> sube el kernel privado nexus-prueba8h y vuelve (no espera)
#      sh train/kaggle/run_prueba8h.sh estado   -> QUEUED / RUNNING / COMPLETE / ERROR
#      sh train/kaggle/run_prueba8h.sh bajar    -> baja las salidas a train/kaggle/_p8/out y agrega los RESULTADO a resultados.log
# Usa un kernel y una carpeta propios: no toca nexus-submission ni train/kaggle/_nb/.
set -e
USUARIO=jhonatanacar; KERNEL=nexus-prueba8h
HERE="$(cd "$(dirname "$0")" && pwd)"; B="$HERE/_p8"
case "$1" in
  lanzar)
    rm -rf "$B/k"; mkdir -p "$B/k"
    # el kernel = modelo.py (el mismo del producto y del notebook) + la prueba
    cat "$HERE/../modelo.py" "$HERE/prueba8h.py" > "$B/k/prueba8h_kernel.py"
    cat > "$B/k/kernel-metadata.json" <<JSON
{"id": "$USUARIO/$KERNEL", "title": "$KERNEL", "code_file": "prueba8h_kernel.py", "language": "python",
 "kernel_type": "script", "is_private": true, "enable_gpu": true, "enable_internet": false,
 "competition_sources": ["hackathon-ia-pucp-2026"], "dataset_sources": [], "kernel_sources": []}
JSON
    CMD='kaggle kernels push -p /b/k --accelerator NvidiaTeslaT4 && sleep 20 && kaggle kernels status "$K"' ;;
  estado) CMD='kaggle kernels status "$K"' ;;
  bajar)
    rm -rf "$B/out"; mkdir -p "$B/out"
    CMD='kaggle kernels status "$K"; kaggle kernels output "$K" -p /b/out >/dev/null 2>&1 || true
ls -la /b/out | head -40; python /h/resumen.py /b/out /h/resultados.log || true
cat /b/out/resumen_prueba8h.json 2>/dev/null | head -80 || true' ;;
  *) echo "uso: sh $0 lanzar|estado|bajar"; exit 1 ;;
esac
MSYS_NO_PATHCONV=1 docker run --rm -e K="$USUARIO/$KERNEL" -v "$HOME/.kaggle:/root/.kaggle:ro" -v "$B:/b" -v "$HERE:/h" \
  python:3.12-slim sh -c "export KAGGLE_API_TOKEN=\"\$(cat /root/.kaggle/access_token)\"; pip install -q kaggle==2.2.5 six 2>/dev/null; $CMD"
