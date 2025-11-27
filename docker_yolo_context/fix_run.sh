#!/bin/bash

echo "------------------------------------------------"
echo "🔧 SETUP DE ENTORNO: COMPATIBILIDAD NUMPY-TENSORRT"

# 1. Cambiamos de directorio (Asumiendo que el script está en /ultralytics/PFCII)
echo "📂 Moviéndonos al directorio raíz de trabajo (cd ..)"
cd ..
echo "   📍 Ahora estamos en: $(pwd)"

# 2. Imprimimos y aplicamos el parche
ARCHIVO_TRT="/usr/local/lib/python3.8/dist-packages/tensorrt/__init__.py"
CMD_SED="sed -i 's/np.bool,/bool,/g' $ARCHIVO_TRT"

echo "🛠️  Aplicando parche..."
echo "   Comando: $CMD_SED"
eval $CMD_SED

echo "✅ Parche aplicado. Entorno listo."
echo "------------------------------------------------"

cd PFCII

echo "   📍 Ahora estamos en: $(pwd)"

# 3. Ejecutamos el comando que le pases al script (o bash si no pasas nada)
if [ -z "$1" ]; then
    echo "⚠️  No se pasó ningún comando. Abriendo terminal..."
    /bin/bash
else
    echo "🚀 Ejecutando: $@"
    exec "$@"
fi
