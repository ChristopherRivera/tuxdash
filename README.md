# Linux Control Software Suite 🐧💼

Una potente aplicación gráfica (GUI) universal escrita en **Python** y **PySide6** (Qt) diseñada para simplificar la administración, limpieza, monitoreo y mantenimiento de sistemas operativos basados en Linux.

Este centro de control es especialmente amigable para usuarios principiantes y es compatible de forma nativa con distribuciones basadas en **Debian/Ubuntu** (como **Linux Mint**, **Pop!_OS**), **Fedora/RHEL**, y **Arch Linux** (incluyendo derivados como **CachyOS**, **EndeavourOS**).

---

## 🚀 Características Principales

* **📥 Instalador asistido de archivos `.tar.gz`:** Olvídate de la terminal para instalar tarballs. Arrastra y suelta un archivo `.tar.gz` y la aplicación detectará automáticamente si contiene scripts de instalación (`install.sh`), Makefiles (`configure`/`make`), paquetes de Python (`setup.py`) o recetas de Arch Linux (`PKGBUILD`) para compilarlos e instalarlos de forma asíncrona.
* **📦 Gestor de Paquetes Nativos:** Busca, actualiza y desinstala paquetes del sistema. Incluye filtros por categorías (*Actualizaciones*, *Aplicaciones*, *Desarrollo* y *Sistema*) y herramientas de actualización global (`apt update`/`upgrade`, `pacman -Syu`, etc.).
* **🧹 Limpiador de Sistema (Cleaner):** Analiza y limpia de forma segura archivos innecesarios en disco como la caché de descargas de paquetes, paquetes huérfanos sin uso y logs antiguos de journald.
* **📊 Monitor de Recursos en Tiempo Real:** Dashboard gráfico con estadísticas dinámicas de consumo de **CPU**, **RAM** y **Almacenamiento**, junto con detalles técnicos del hardware (procesador, núcleos, uptime y kernel).
* **☠️ Administrador de Procesos (Task Manager):** Listado interactivo de procesos ordenados por consumo de memoria. Incluye buscador y opción de finalización forzada de tareas (Kill) segura (con elevación de privilegios gráfica en caso de denegación de acceso).
* **⚙️ Control de Servicios Systemd:** Verifica el estado activo/inactivo de servicios clave en segundo plano (e.g. `docker`, `ssh`, `bluetooth`, `NetworkManager`) con botones rápidos para iniciar, detener o reiniciar.

---

## 🛠️ Requisitos e Instalación

### Opción 1: Instalación desde los repositorios de tu Distro (Recomendado)

Dado que la aplicación requiere interactuar con el hardware y librerías gráficas, puedes instalar los requisitos de forma nativa desde la terminal de tu distribución:

* **En CachyOS / Arch Linux / Manjaro:**
  ```bash
  sudo pacman -S python pyside6 python-psutil python-distro
  ```
* **En Ubuntu / Debian / Linux Mint / Pop!_OS:**
  *(Nota: Debido a que PySide6 suele estar ausente o fragmentado en los repositorios APT de versiones LTS como Ubuntu 24.04, se recomienda encarecidamente utilizar la **Opción 2** con entorno virtual. En versiones más nuevas como Ubuntu 24.10+ puedes probar con):*
  ```bash
  sudo apt install python3 python3-pyside6.qtwidgets python3-psutil python3-distro
  ```
* **En Fedora:**
  ```bash
  sudo dnf install python3 python3-pyside6 python3-psutil python3-distro
  ```

Una vez instaladas las dependencias, simplemente ejecuta el programa:
```bash
python3 main.py
```

### Opción 2: Entorno Virtual (Aislado)

Si prefieres realizar pruebas de desarrollo sin modificar los paquetes del sistema:

1. Crea y activa un entorno virtual de Python:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Instala las dependencias listadas en `requirements.txt`:
   ```bash
   pip install -r requirements.txt
   ```
3. Ejecuta la aplicación:
   ```bash
   python main.py
   ```

---

## 📦 Empaquetado para Distribución (.deb / .rpm / .pkg.tar.zst)

Esta aplicación viene preconfigurada para compilarse en formatos de instalación nativos utilizando **`nfpm`** y **`makepkg`**. El paquete resultante gestiona automáticamente la instalación de Python y todas sus dependencias.

### Compilación automatizada y firmas de seguridad (Recomendado)

Dispones de un script en Bash `build-packages.sh` que verifica la sintaxis del código, genera todos los paquetes de distribución y crea las sumas de comprobación SHA256 de seguridad automáticamente.

1. Asegúrate de tener instalado `nfpm` (y `makepkg` si estás en Arch/CachyOS).
2. Ejecuta el script de compilación:
   ```bash
   ./build-packages.sh
   ```
3. Esto generará en la carpeta raíz:
   * **`tar-installer.deb`**: Paquete para distribuciones Debian/Ubuntu/Mint/Pop!_OS.
   * **`tar-installer.rpm`**: Paquete para distribuciones Fedora/RHEL/CentOS.
   * **`tar-installer-*.pkg.tar.zst`** (solo en Arch/CachyOS): Paquete nativo de Arch.
   * **`sha256sums.txt`**: Sumas criptográficas SHA256 de seguridad para adjuntar a las Releases de GitHub.

### Instalación de los paquetes locales

* **En CachyOS / Arch Linux (Nativo):**
  ```bash
  sudo pacman -U tar-installer-*.pkg.tar.zst
  ```
* **En Ubuntu / Debian / Linux Mint:**
  ```bash
  sudo dpkg -i tar-installer.deb
  ```
* **En Fedora:**
  ```bash
  sudo dnf install ./tar-installer.rpm
  ```

El instalador colocará los ejecutables y archivos del sistema en las rutas estándar:
* Binario ejecutable principal en `/usr/bin/tar-installer`
* Código de soporte en `/usr/share/tar-installer/`
* Acceso directo de escritorio en `/usr/share/applications/tar-installer.desktop`

---

## 🔑 Gestión de Privilegios de Seguridad
La aplicación cumple con los estándares de seguridad de Linux. En lugar de ejecutarse completa con privilegios de `root` (lo cual es una mala práctica para aplicaciones GUI), corre en el espacio de usuario. 

Cuando realizas una acción administrativa (como desinstalar un paquete, limpiar el disco o iniciar un servicio de sistema), la aplicación invoca comandos mediante **`pkexec`** (PolicyKit), lo que despliega la ventana gráfica estándar de tu distribución para ingresar de forma segura tu contraseña de administrador.
