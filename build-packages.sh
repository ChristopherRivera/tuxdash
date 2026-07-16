#!/bin/bash
# Script de compilación, empaquetado y firmas para Linux Control Software Suite
# Creado para automatizar lanzamientos seguros

set -e

# Colores para la terminal
GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
NC='\033[0m' # Sin Color

echo -e "${BLUE}=== 1. Ejecutando pruebas de sintaxis y consistencia ===${NC}"
python3 -c "import ast; ast.parse(open('installer.py').read()); ast.parse(open('main.py').read())"
echo -e "${GREEN}✓ Sintaxis de Python verificada con éxito.${NC}\n"

echo -e "${BLUE}=== 2. Empaquetando aplicación con nfpm ===${NC}"
if ! command -v nfpm &> /dev/null; then
    echo -e "${RED}ERROR: nfpm no está instalado.${NC}"
    echo "Instálalo en CachyOS/Arch usando:"
    echo "  sudo pacman -S nfpm"
    exit 1
fi

# Eliminar paquetes anteriores si existen para evitar basura
rm -f tar-installer.deb tar-installer.rpm *.pkg.tar.zst

echo "Compilando paquete Debian/Ubuntu (.deb)..."
nfpm package --config nfpm.yaml --target tar-installer.deb

echo "Compilando paquete RedHat/Fedora (.rpm)..."
nfpm package --config nfpm.yaml --target tar-installer.rpm

if command -v makepkg &> /dev/null; then
    echo "Compilando paquete Arch Linux / CachyOS (.pkg.tar.zst)..."
    if [ "$EUID" -ne 0 ]; then
        makepkg -f --cleanbuild
    else
        REAL_USER=${SUDO_USER:-$USER}
        if [ -n "$REAL_USER" ] && [ "$REAL_USER" != "root" ]; then
            sudo -u "$REAL_USER" makepkg -f --cleanbuild
        else
            echo "ADVERTENCIA: No se puede ejecutar makepkg como root. Omitiendo..."
        fi
    fi
fi
echo -e "${GREEN}✓ Paquetes compilados correctamente.${NC}\n"

echo -e "${BLUE}=== 3. Generando sumas de verificación SHA256 (Seguridad) ===${NC}"
sha256sum tar-installer.deb tar-installer.rpm *.pkg.tar.zst > sha256sums.txt 2>/dev/null || sha256sum tar-installer.deb tar-installer.rpm > sha256sums.txt
echo -e "${GREEN}✓ Sumas de verificación generadas en 'sha256sums.txt':${NC}"
echo "--------------------------------------------------------"
cat sha256sums.txt
echo "--------------------------------------------------------"

echo -e "\n${GREEN}=== ¡Listo! Proceso terminado con éxito ===${NC}"
echo "Ahora puedes subir de forma segura a las Releases de tu GitHub:"
echo "  1. 'tar-installer.deb'"
echo "  2. 'tar-installer.rpm'"
echo "  3. Paquetes '.pkg.tar.zst' (para Arch/CachyOS)"
echo "  4. 'sha256sums.txt' (para que los usuarios verifiquen que los archivos no fueron alterados)"

