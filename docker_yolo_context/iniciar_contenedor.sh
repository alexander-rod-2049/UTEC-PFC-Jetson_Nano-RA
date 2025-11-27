#!/bin/bash

# --- Configuración ---
IMAGEN="ultralytics/ultralytics:latest-jetson-jetpack4"
DIR_LOCAL="/home/jetson/PFCII"
DIR_DOCKER="/ultralytics/PFCII"

# --- Verificación ---
if [ ! -d "$DIR_LOCAL" ]; then
    echo "❌ [Jetson Nano] Error: El directorio $DIR_LOCAL no existe."
    exit 1
fi

echo "🚀 [Jetson Nano] Iniciando entorno YOLO en Jetson Nano..."
echo "📂 [Jetson Nano] Montando: $DIR_LOCAL -> $DIR_DOCKER"

# --- Ejecución de Docker ---
# -it: Interactivo
# --ipc=host: Necesario para compartir memoria con la cámara/procesos
# --runtime=nvidia: Acceso a la GPU
# --rm: (Opcional) Borra el contenedor al salir para no acumular basura. Quítalo si prefieres persistencia.
sudo docker run -it --name yolo_robot --ipc=host --runtime=nvidia -v "$DIR_LOCAL:$DIR_DOCKER" -v /dev/shm:/dev/shm "$IMAGEN"
