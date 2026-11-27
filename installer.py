import os
import sys
import tarfile
import tempfile
import shutil
import subprocess
import time
import platform
import distro
import psutil
from PySide6.QtCore import QThread, Signal

# Estado global simulado de servicios para Windows
ESTADO_SERVICIOS_SIMULADO = {}

def obtener_detalles_os():
    """Detecta la distribución de Linux utilizando la librería 'distro' y leyendo /etc/os-release."""
    try:
        id_like = ""
        if os.path.exists("/etc/os-release"):
            with open("/etc/os-release") as f:
                for line in f:
                    if line.startswith("ID_LIKE="):
                        id_like = line.strip().split("=", 1)[1].strip('"').lower()
                        break
        return {
            "id": distro.id(),
            "name": distro.name(),
            "version": distro.version(),
            "id_like": id_like
        }
    except Exception:
        if os.name == 'nt':
            return {
                "id": "windows",
                "name": "Windows",
                "version": sys.getwindowsversion().service_pack or "10/11",
                "id_like": ""
            }
        return {
            "id": "unknown",
            "name": "Distribución Desconocida",
            "version": "Desconocida",
            "id_like": ""
        }

def format_uptime(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    if hours > 0:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"

def obtener_informacion_hardware():
    """Obtiene especificaciones reales de hardware usando psutil y platform."""
    try:
        # Uptime
        boot_time = psutil.boot_time()
        uptime_seconds = time.time() - boot_time
        uptime_str = format_uptime(uptime_seconds)

        # CPU Name
        cpu_name = platform.processor()
        if os.name != 'nt':
            try:
                with open("/proc/cpuinfo") as f:
                    for line in f:
                        if "model name" in line:
                            cpu_name = line.split(":", 1)[1].strip()
                            break
            except:
                pass
        if not cpu_name:
            cpu_name = "Procesador Genérico x86_64"

        # Cores
        cores_fisicos = psutil.cpu_count(logical=False) or 2
        cores_logicos = psutil.cpu_count(logical=True) or 2

        # RAM
        mem = psutil.virtual_memory()
        total_ram_gb = round(mem.total / (1024**3), 1)

        # Disco
        disk = psutil.disk_usage('/')
        total_disk_gb = round(disk.total / (1024**3), 1)

        return {
            "cpu": cpu_name,
            "cores": f"{cores_fisicos} físicos / {cores_logicos} lógicos",
            "ram": f"{total_ram_gb} GB",
            "disk": f"{total_disk_gb} GB",
            "uptime": uptime_str,
            "kernel": f"{platform.system()} {platform.release()}"
        }
    except Exception:
        return {
            "cpu": "Desconocido",
            "cores": "Desconocido",
            "ram": "Desconocido",
            "disk": "Desconocido",
            "uptime": "Desconocido",
            "kernel": "Desconocido"
        }

def obtener_porcentajes_recursos():
    """Retorna el uso actual (%) de CPU, RAM y Disco."""
    try:
        return {
            "cpu": int(psutil.cpu_percent()),
            "ram": int(psutil.virtual_memory().percent),
            "disk": int(psutil.disk_usage('/').percent)
        }
    except:
        return {"cpu": 0, "ram": 0, "disk": 0}

def obtener_lista_procesos():
    """Retorna una lista de procesos activos consumiendo recursos."""
    procesos = []
    try:
        # Iterar sobre procesos pidiendo métricas básicas
        for proc in psutil.process_iter(['pid', 'name', 'username', 'cpu_percent', 'memory_percent']):
            try:
                info = proc.info
                cpu = info.get('cpu_percent') or 0.0
                mem = info.get('memory_percent') or 0.0
                
                procesos.append({
                    "pid": info['pid'],
                    "name": info['name'] or "desconocido",
                    "username": info['username'] or "sistema",
                    "cpu": round(cpu, 1),
                    "mem": round(mem, 1)
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
        
        # Ordenar por consumo de memoria por defecto, luego CPU
        procesos.sort(key=lambda x: (x['mem'], x['cpu']), reverse=True)
    except Exception:
        pass
    return procesos

def _es_root_linux():
    return os.name != 'nt' and hasattr(os, 'geteuid') and os.geteuid() == 0


def maybe_pkexec(cmd):
    """Antepone pkexec solo en Linux cuando el proceso no es ya root."""
    if os.name == 'nt' or _es_root_linux():
        return list(cmd)
    if cmd and cmd[0] == "pkexec":
        return list(cmd)
    return ["pkexec"] + list(cmd)


def obtener_usuario_real():
    """Retorna (username, uid, gid) del usuario de escritorio cuando se corre bajo sudo/pkexec."""
    if os.name == 'nt':
        return None, None, None
    try:
        import pwd
        real_user = os.environ.get("SUDO_USER")
        if not real_user and os.environ.get("PKEXEC_UID"):
            real_user = pwd.getpwuid(int(os.environ["PKEXEC_UID"])).pw_name
        if real_user and real_user != "root":
            pw = pwd.getpwnam(real_user)
            return pw.pw_name, pw.pw_uid, pw.pw_gid
    except Exception:
        pass
    return None, None, None


def chown_usuario_real(path):
    """Devuelve la propiedad de un archivo o carpeta al usuario real si se creó como root."""
    if not _es_root_linux() or not os.path.exists(path):
        return
    _, uid, gid = obtener_usuario_real()
    if uid is None:
        return
    try:
        if os.path.isdir(path):
            os.chown(path, uid, gid)
            for root, dirs, files in os.walk(path):
                for d in dirs:
                    try:
                        os.chown(os.path.join(root, d), uid, gid)
                    except Exception:
                        pass
                for f in files:
                    try:
                        os.chown(os.path.join(root, f), uid, gid)
                    except Exception:
                        pass
        else:
            os.chown(path, uid, gid)
    except Exception:
        pass


def extraer_seguro_zip(zip_path, dest_dir):
    """Extrae un ZIP bloqueando ataques Zip Slip (rutas fuera de dest_dir)."""
    import zipfile
    dest_real = os.path.realpath(dest_dir)
    with zipfile.ZipFile(zip_path, 'r') as zip_ref:
        for member in zip_ref.infolist():
            target_path = os.path.realpath(os.path.join(dest_real, member.filename))
            if not (target_path == dest_real or target_path.startswith(dest_real + os.sep)):
                raise Exception(f"Ruta insegura detectada en archivo ZIP: {member.filename}")
        zip_ref.extractall(dest_real)


def extraer_seguro_tar(tar_path, dest_dir):
    """Extrae un archivo tar.* bloqueando path traversal (Tar Slip)."""
    dest_real = os.path.realpath(dest_dir)
    with tarfile.open(tar_path, "r:*") as tar:
        for member in tar.getmembers():
            target_path = os.path.realpath(os.path.join(dest_real, member.name))
            if not (target_path == dest_real or target_path.startswith(dest_real + os.sep)):
                raise Exception(f"Ruta insegura detectada en archivo TAR: {member.name}")
        try:
            tar.extractall(path=dest_real, filter="data")
        except TypeError:
            tar.extractall(path=dest_real)


def finalizar_proceso(pid):
    """Intenta finalizar un proceso. Si falla por privilegios, utiliza pkexec kill en Linux."""
    try:
        p = psutil.Process(pid)
        p.kill()
        return True, f"El proceso {pid} fue finalizado correctamente."
    except psutil.AccessDenied:
        if os.name != 'nt':
            # Intentar matar el proceso con permisos elevados de root gráficamente
            try:
                subprocess.run(maybe_pkexec(["kill", "-9", str(pid)]), check=True)
                return True, f"El proceso {pid} fue finalizado con privilegios de root."
            except Exception as e:
                return False, f"No se pudo finalizar el proceso: Autorización denegada. ({e})"
        return False, "Acceso denegado: Se requiere ejecutar como Administrador en Windows."
    except Exception as e:
        return False, f"Error al finalizar el proceso: {str(e)}"

def obtener_estado_servicios(distro_id):
    """Consulta el estado de servicios systemd en Linux o los simula en Windows."""
    servicios_comunes = ["docker", "ssh", "bluetooth", "nginx", "cron", "NetworkManager"]
    resultados = []
    
    if os.name == 'nt' or distro_id == "generic":
        global ESTADO_SERVICIOS_SIMULADO
        for s in servicios_comunes:
            if s not in ESTADO_SERVICIOS_SIMULADO:
                # Inicializar simulados
                ESTADO_SERVICIOS_SIMULADO[s] = "Activo" if s in ["cron", "NetworkManager"] else "Inactivo"
            resultados.append({
                "name": s,
                "status": ESTADO_SERVICIOS_SIMULADO[s]
            })
        return resultados

    # Linux real
    for s in servicios_comunes:
        status = "Inactivo"
        try:
            res = subprocess.run(
                ["systemctl", "is-active", f"{s}.service"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            out = res.stdout.strip()
            if out == "active":
                status = "Activo"
        except:
            pass
        resultados.append({
            "name": s,
            "status": status
        })
    return resultados


def obtener_home_usuario():
    """Detecta de forma robusta el home del usuario real (incluso si se ejecuta con sudo/pkexec)."""
    if os.name == 'nt':
        return os.environ.get("USERPROFILE", "")

    real_user = os.environ.get("SUDO_USER")
    if not real_user:
        pkexec_uid = os.environ.get("PKEXEC_UID")
        if pkexec_uid:
            try:
                import pwd
                real_user = pwd.getpwuid(int(pkexec_uid)).pw_name
            except Exception:
                pass

    if os.geteuid() == 0 and real_user and real_user != "root":
        try:
            import pwd
            return pwd.getpwnam(real_user).pw_dir
        except Exception:
            pass
    return os.path.expanduser("~")


def obtener_ruta_escritorio():
    """Detecta de forma robusta la ruta al Escritorio del usuario real (incluso si se ejecuta con sudo/pkexec)."""
    if os.name == 'nt':
        return os.path.join(os.environ.get("USERPROFILE", ""), "Desktop")

    home_dir = obtener_home_usuario()

    # Intentar obtener la configuración regional del Escritorio usando XDG
    try:
        config_file = os.path.join(home_dir, ".config", "user-dirs.dirs")
        if os.path.exists(config_file):
            with open(config_file, "r") as f:
                for line in f:
                    if line.startswith("XDG_DESKTOP_DIR="):
                        val = line.strip().split("=", 1)[1].strip('"')
                        val = val.replace("$HOME", home_dir).replace("${HOME}", home_dir)
                        if os.path.exists(val):
                            return val
    except Exception:
        pass

    # Fallbacks comunes (Escritorio en español, Desktop en inglés)
    for folder in ["Escritorio", "Desktop"]:
        path = os.path.join(home_dir, folder)
        if os.path.exists(path):
            return path

    return os.path.join(home_dir, "Desktop")


class InstallWorker(QThread):
    log_signal = Signal(str)          
    status_signal = Signal(str)       
    finished_signal = Signal(bool, str) 

    def __init__(self, tar_path, distro_id):
        super().__init__()
        self.tar_path = tar_path
        self.distro_id = distro_id
        self.temp_dir = None

    def run(self):
        try:
            self.status_signal.emit("Validando archivo...")
            if not os.path.exists(self.tar_path):
                self.finished_signal.emit(False, "El archivo comprimido no existe.")
                return

            self.status_signal.emit("Creando espacio temporal...")
            self.temp_dir = tempfile.mkdtemp(prefix="tar_install_")

            self.status_signal.emit("Extrayendo archivos...")
            self.log_signal.emit(f"Extrayendo '{os.path.basename(self.tar_path)}' en '{self.temp_dir}'...")
            
            if self.tar_path.lower().endswith('.zip'):
                extraer_seguro_zip(self.tar_path, self.temp_dir)
            else:
                try:
                    extraer_seguro_tar(self.tar_path, self.temp_dir)
                except Exception as tar_err:
                    # Fallback a tar del sistema solo para formatos como .tar.zst no soportados por tarfile stdlib
                    if self.tar_path.lower().endswith(('.tar.zst', '.tzst')):
                        subprocess.run(["tar", "-xf", self.tar_path, "-C", self.temp_dir], check=True)
                    else:
                        raise tar_err
            self.log_signal.emit("Extracción completada con éxito.")

            archivos_extraidos = os.listdir(self.temp_dir)
            if len(archivos_extraidos) == 1 and os.path.isdir(os.path.join(self.temp_dir, archivos_extraidos[0])):
                working_dir = os.path.join(self.temp_dir, archivos_extraidos[0])
            else:
                working_dir = self.temp_dir

            self.log_signal.emit(f"Buscando archivos de instalación en '{working_dir}'...")
            contenido = os.listdir(working_dir)
            self.log_signal.emit(f"Archivos encontrados: {', '.join(contenido)}")

            script = None
            install_type = None

            for f in contenido:
                if f in ["install.sh", "setup.sh"]:
                    script = os.path.join(working_dir, f)
                    install_type = "script"
                    break
                elif f == "configure":
                    script = os.path.join(working_dir, f)
                    install_type = "autotools"
                    break
                elif f == "Makefile":
                    script = os.path.join(working_dir, f)
                    install_type = "make"
                    break
                elif f in ["setup.py", "pyproject.toml"]:
                    script = os.path.join(working_dir, f)
                    install_type = "python"
                    break
                elif f == "PKGBUILD":
                    script = os.path.join(working_dir, f)
                    install_type = "pkgbuild"
                    break

            if install_type == "script":
                self.status_signal.emit("Ejecutando script...")
                if os.name != 'nt':
                    self.run_command(["chmod", "+x", script], working_dir)
                
                cmd = [script]
                if os.name != 'nt' and self.needs_root(script):
                    if not _es_root_linux():
                        self.log_signal.emit("Se requiere autorización gráfica para instalar (pkexec)...")
                    cmd = maybe_pkexec([script])
                self.run_command(cmd, working_dir)

            elif install_type == "autotools":
                self.status_signal.emit("Configurando compilación...")
                if os.name != 'nt':
                    self.run_command(["chmod", "+x", script], working_dir)
                self.run_command([script], working_dir)
                
                self.status_signal.emit("Compilando...")
                self.run_command(["make"], working_dir)
                
                self.status_signal.emit("Instalando...")
                cmd = maybe_pkexec(["make", "install"])
                self.run_command(cmd, working_dir)

            elif install_type == "make":
                self.status_signal.emit("Compilando con Make...")
                self.run_command(["make"], working_dir)
                
                self.status_signal.emit("Instalando en el sistema...")
                cmd = maybe_pkexec(["make", "install"])
                self.run_command(cmd, working_dir)

            elif install_type == "python":
                self.status_signal.emit("Instalando módulo Python...")
                if "setup.py" in contenido:
                    cmd = maybe_pkexec(["python3", "setup.py", "install"]) if os.name != 'nt' else ["python", "setup.py", "install"]
                else:
                    cmd = maybe_pkexec(["pip3", "install", "."]) if os.name != 'nt' else ["pip", "install", "."]
                self.run_command(cmd, working_dir)

            elif install_type == "pkgbuild":
                self.status_signal.emit("Compilando paquete Arch (makepkg)...")
                cmd_build = ["makepkg", "--noconfirm", "--syncdeps"]
                if _es_root_linux():
                    real_user, _, _ = obtener_usuario_real()
                    if real_user:
                        os.chmod(self.temp_dir, 0o755)
                        chown_usuario_real(self.temp_dir)
                        cmd_build = ["sudo", "-u", real_user, "makepkg", "--noconfirm", "--syncdeps"]
                    else:
                        raise Exception("makepkg no permite compilar como root puro. Ejecuta TuxDash con tu usuario normal.")
                
                self.run_command(cmd_build, working_dir)
                
                self.status_signal.emit("Instalando paquete compilado con pacman...")
                archivos_generados = os.listdir(working_dir)
                paquetes_compilados = [
                    os.path.join(working_dir, f) for f in archivos_generados 
                    if f.endswith(('.pkg.tar.zst', '.pkg.tar.xz'))
                ]
                
                if not paquetes_compilados:
                    raise Exception("No se encontró ningún paquete compilado (.pkg.tar.zst o .pkg.tar.xz) después de ejecutar makepkg.")
                
                for pkg in paquetes_compilados:
                    self.log_signal.emit(f"Instalando {os.path.basename(pkg)}...")
                    cmd_install = maybe_pkexec(["pacman", "-U", "--noconfirm", pkg])
                    self.run_command(cmd_install, working_dir)

            else:
                self.status_signal.emit("Extrayendo al escritorio...")
                self.log_signal.emit("No se detectó un script de instalación estándar.")
                
                nombre_paquete = os.path.basename(self.tar_path)
                for ext in ['.tar.gz', '.tgz', '.tar.xz', '.txz', '.tar.zst', '.tzst', '.zip']:
                    if nombre_paquete.lower().endswith(ext):
                        nombre_paquete = nombre_paquete[:-len(ext)]
                        break
                
                desktop_path = obtener_ruta_escritorio()
                dest_dir = os.path.join(desktop_path, nombre_paquete)
                os.makedirs(dest_dir, exist_ok=True)
                
                for item in os.listdir(working_dir):
                    s = os.path.join(working_dir, item)
                    d = os.path.join(dest_dir, item)
                    if os.path.isdir(s):
                        if os.path.exists(d):
                            shutil.rmtree(d)
                        shutil.copytree(s, d)
                    else:
                        shutil.copy2(s, d)
                
                chown_usuario_real(dest_dir)
                self.log_signal.emit(f"Copiado exitoso en el Escritorio: '{dest_dir}'")

                if os.name != 'nt':
                    def es_ejecutable_elf(filepath):
                        if not os.path.isfile(filepath) or filepath.endswith('.so') or '.so.' in filepath:
                            return False
                        try:
                            with open(filepath, 'rb') as f_elf:
                                return f_elf.read(4) == b'\x7fELF'
                        except Exception:
                            return False

                    ejecutable = None
                    for item in os.listdir(dest_dir):
                        item_path = os.path.join(dest_dir, item)
                        if es_ejecutable_elf(item_path):
                            ejecutable = item_path
                            break
                    
                    if not ejecutable:
                        for root, dirs, files in os.walk(dest_dir):
                            depth = root[len(dest_dir):].count(os.sep)
                            if depth > 2:
                                continue
                            for f in files:
                                f_path = os.path.join(root, f)
                                if es_ejecutable_elf(f_path):
                                    ejecutable = f_path
                                    break
                            if ejecutable:
                                break

                    if ejecutable:
                        try:
                            os.chmod(ejecutable, 0o755)
                            self.log_signal.emit(f"Se detectó un ejecutable portátil: {os.path.basename(ejecutable)}")
                            
                            icono = "application-x-executable"
                            for root, dirs, files in os.walk(dest_dir):
                                depth = root[len(dest_dir):].count(os.sep)
                                if depth > 2:
                                    continue
                                for f in files:
                                    if f.lower().endswith(('.png', '.svg')) and any(k in f.lower() for k in ["icon", "logo", nombre_paquete.lower()]):
                                        icono = os.path.join(root, f)
                                        break
                                if icono != "application-x-executable":
                                    break
                            
                            home_dir = obtener_home_usuario()
                            local_apps_path = os.path.join(home_dir, ".local", "share", "applications")
                            os.makedirs(local_apps_path, exist_ok=True)
                            
                            desktop_file_path = os.path.join(local_apps_path, f"{nombre_paquete.lower()}.desktop")
                            nombre_legible = nombre_paquete.replace('-', ' ').replace('_', ' ').title()
                            
                            contenido_desktop = f"""[Desktop Entry]
Version=1.0
Type=Application
Name={nombre_legible}
Comment=Aplicación portátil instalada automáticamente
Exec="{ejecutable}"
Path={dest_dir}
Icon={icono}
Terminal=false
Categories=Utility;
"""
                            with open(desktop_file_path, "w") as df:
                                df.write(contenido_desktop)
                            
                            os.chmod(desktop_file_path, 0o755)
                            chown_usuario_real(desktop_file_path)
                            self.log_signal.emit(f"Acceso directo creado en el menú del sistema: {desktop_file_path}")
                        except Exception as ex:
                            self.log_signal.emit(f"Advertencia: No se pudo crear el acceso directo del menú. {ex}")

            self.status_signal.emit("Completado")
            self.finished_signal.emit(True, f"La instalación de '{os.path.basename(self.tar_path)}' finalizó correctamente.")

        except Exception as e:
            self.log_signal.emit(f"ERROR: {str(e)}")
            self.finished_signal.emit(False, f"La instalación falló: {str(e)}")
        finally:
            if self.temp_dir and os.path.exists(self.temp_dir):
                self.log_signal.emit("Limpiando espacio temporal...")
                try:
                    shutil.rmtree(self.temp_dir)
                except Exception as e:
                    self.log_signal.emit(f"Advertencia: No se pudo borrar la carpeta temporal. {e}")

    def run_command(self, cmd, cwd):
        self.log_signal.emit(f"Ejecutando: {' '.join(cmd)}")
        is_windows = os.name == 'nt'
        if is_windows and cmd[0] == "pkexec":
            cmd = cmd[1:]

        process = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            shell=is_windows
        )

        while True:
            output = process.stdout.readline()
            if output == '' and process.poll() is not None:
                break
            if output:
                self.log_signal.emit(output.strip())

        rc = process.poll()
        if rc != 0:
            raise Exception(f"El comando falló con código de retorno {rc}")

    def needs_root(self, script_path):
        try:
            with open(script_path, 'r', errors='ignore') as f:
                content = f.read()
                for keyword in ["sudo", "apt-get", "apt install", "dnf install", "pacman -S", "/usr/", "/opt/", "/etc/"]:
                    if keyword in content:
                        return True
        except Exception:
            pass
        return False


class PackageListWorker(QThread):
    finished_signal = Signal(list)
    error_signal = Signal(str)

    def __init__(self, distro_id):
        super().__init__()
        self.distro_id = distro_id

    def run(self):
        try:
            if os.name == 'nt' or self.distro_id == "generic":
                paquetes = self.obtener_paquetes_simulados()
                self.finished_signal.emit(paquetes)
                return

            paquetes = []
            
            # 1. Caso Ubuntu / Debian (Apt)
            if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop", "kali", "zorin", "elementary"] or (self.distro_id not in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix", "fedora", "rhel", "centos", "rocky", "almalinux", "nobara"] and shutil.which("dpkg-query")):
                cmd = ["dpkg-query", "-W", "-f=${Package};${Version};${Section}\n"]
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                stdout, _ = process.communicate()
                
                upgradables = {}
                try:
                    cmd_up = ["apt", "list", "--upgradable"]
                    process_up = subprocess.Popen(cmd_up, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    stdout_up, _ = process_up.communicate()
                    for line in stdout_up.splitlines():
                        if '/' in line and ' ' in line:
                            partes = line.split('/')
                            pkg_name = partes[0].strip()
                            detalles = line.split()
                            new_version = detalles[1]
                            upgradables[pkg_name] = new_version
                except Exception:
                    pass

                for line in stdout.splitlines():
                    if ';' in line:
                        partes = line.split(';')
                        if len(partes) >= 2:
                            name = partes[0]
                            version = partes[1]
                            section = partes[2] if len(partes) > 2 else "unknown"
                            
                            sec = section.lower()
                            if any(k in sec for k in ["lib", "kernel", "admin", "base", "shlibs", "introspection", "fonts", "boot", "core", "x11"]):
                                category = "Sistema"
                            elif any(k in sec for k in ["devel", "python", "perl", "rust", "golang", "compiler", "vcs", "git", "java"]):
                                category = "Desarrollo"
                            else:
                                category = "Aplicaciones"
                            
                            upgradable = name in upgradables
                            new_ver = upgradables[name] if upgradable else ""
                            
                            paquetes.append({
                                "name": name,
                                "version": version,
                                "category": category,
                                "upgradable": upgradable,
                                "new_version": new_ver
                            })

            # 2. Caso Arch Linux (Pacman)
            elif self.distro_id in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix"] or shutil.which("pacman"):
                cmd = ["pacman", "-Q"]
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                stdout, _ = process.communicate()
                
                upgradables = {}
                try:
                    process_up = subprocess.Popen(["checkupdates"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    stdout_up, _ = process_up.communicate()
                    for line in stdout_up.splitlines():
                        partes = line.split()
                        if len(partes) >= 4:
                            pkg_name = partes[0]
                            new_version = partes[3]
                            upgradables[pkg_name] = new_version
                except Exception:
                    pass

                for line in stdout.splitlines():
                    partes = line.split()
                    if len(partes) == 2:
                        name = partes[0]
                        version = partes[1]
                        
                        if any(k in name for k in ["lib", "linux", "systemd", "xorg", "wayland", "mesa", "dbus", "glibc", "pam"]):
                            category = "Sistema"
                        elif any(k in name for k in ["devel", "python", "gcc", "clang", "make", "cmake", "git", "rust", "go"]):
                            category = "Desarrollo"
                        else:
                            category = "Aplicaciones"
                            
                        upgradable = name in upgradables
                        new_ver = upgradables[name] if upgradable else ""
                        
                        paquetes.append({
                            "name": name,
                            "version": version,
                            "category": category,
                            "upgradable": upgradable,
                            "new_version": new_ver
                        })

            # 3. Caso Fedora (Dnf)
            elif self.distro_id in ["fedora", "rhel", "centos", "rocky", "almalinux", "nobara"] or shutil.which("rpm"):
                cmd = ["rpm", "-qa", "--qf", "%{NAME};%{VERSION};%{GROUP}\n"]
                process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                stdout, _ = process.communicate()
                
                upgradables = {}
                try:
                    process_up = subprocess.Popen(["dnf", "check-update", "--quiet"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                    stdout_up, _ = process_up.communicate()
                    for line in stdout_up.splitlines():
                        partes = line.split()
                        if len(partes) >= 2 and '.' in partes[1]:
                            pkg_name = partes[0]
                            new_version = partes[1]
                            upgradables[pkg_name] = new_version
                except Exception:
                    pass

                for line in stdout.splitlines():
                    if ';' in line:
                        partes = line.split(';')
                        if len(partes) >= 2:
                            name = partes[0]
                            version = partes[1]
                            group = partes[2].lower() if len(partes) > 2 else "unknown"
                            
                            if any(k in group or k in name for k in ["system", "library", "kernel", "libc", "base", "core"]):
                                category = "Sistema"
                            elif any(k in group or k in name for k in ["development", "compiler", "python", "devel", "git"]):
                                category = "Desarrollo"
                            else:
                                category = "Aplicaciones"
                                
                            upgradable = name in upgradables
                            new_ver = upgradables[name] if upgradable else ""
                            
                            paquetes.append({
                                "name": name,
                                "version": version,
                                "category": category,
                                "upgradable": upgradable,
                                "new_version": new_ver
                            })
            else:
                paquetes = self.obtener_paquetes_simulados()

            self.finished_signal.emit(paquetes)

        except Exception as e:
            self.error_signal.emit(str(e))

    def obtener_paquetes_simulados(self):
        return [
            {"name": "google-chrome-stable", "version": "122.0.6261.94", "category": "Aplicaciones", "upgradable": True, "new_version": "123.0.6312.58"},
            {"name": "firefox", "version": "123.0", "category": "Aplicaciones", "upgradable": False, "new_version": ""},
            {"name": "visual-studio-code", "version": "1.86.2", "category": "Desarrollo", "upgradable": True, "new_version": "1.87.0"},
            {"name": "gimp", "version": "2.10.36", "category": "Aplicaciones", "upgradable": False, "new_version": ""},
            {"name": "vlc", "version": "3.0.20", "category": "Aplicaciones", "upgradable": True, "new_version": "3.0.21"},
            {"name": "python3-minimal", "version": "3.10.12", "category": "Desarrollo", "upgradable": False, "new_version": ""},
            {"name": "python3-pip", "version": "22.0.2", "category": "Desarrollo", "upgradable": True, "new_version": "24.0"},
            {"name": "git", "version": "2.34.1", "category": "Desarrollo", "upgradable": False, "new_version": ""},
            {"name": "build-essential", "version": "12.9", "category": "Desarrollo", "upgradable": False, "new_version": ""},
            {"name": "docker-ce", "version": "24.0.7", "category": "Sistema", "upgradable": False, "new_version": ""},
            {"name": "libc6", "version": "2.35-0ubuntu3.6", "category": "Sistema", "upgradable": False, "new_version": ""},
            {"name": "linux-image-generic", "version": "5.15.0.94.91", "category": "Sistema", "upgradable": True, "new_version": "5.15.0.100.96"},
            {"name": "systemd", "version": "249.11-0ubuntu3.12", "category": "Sistema", "upgradable": False, "new_version": ""},
            {"name": "openssh-server", "version": "8.9p1-3ubuntu0.6", "category": "Sistema", "upgradable": False, "new_version": ""},
            {"name": "htop", "version": "3.0.5", "category": "Aplicaciones", "upgradable": False, "new_version": ""},
            {"name": "curl", "version": "7.81.0", "category": "Sistema", "upgradable": False, "new_version": ""},
            {"name": "nodejs", "version": "18.19.0", "category": "Desarrollo", "upgradable": True, "new_version": "20.11.1"}
        ]


class PackageActionWorker(QThread):
    log_signal = Signal(str)
    status_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(self, action_type, distro_id, target_pkg=None):
        super().__init__()
        self.action_type = action_type 
        self.distro_id = distro_id
        self.target_pkg = target_pkg

    def run(self):
        try:
            if os.name == 'nt' or self.distro_id == "generic":
                self.simular_accion_windows()
                return
            self.ejecutar_accion_linux()
        except Exception as e:
            self.log_signal.emit(f"ERROR: {str(e)}")
            self.finished_signal.emit(False, f"La operación falló: {str(e)}")

    def ejecutar_accion_linux(self):
        self.status_signal.emit("Preparando comandos...")
        cmd = []

        if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop", "kali", "zorin", "elementary"]:
            if self.action_type == "uninstall":
                self.status_signal.emit(f"Desinstalando {self.target_pkg}...")
                cmd = maybe_pkexec(["apt-get", "purge", "-y", self.target_pkg])
            elif self.action_type == "upgrade_single":
                self.status_signal.emit(f"Actualizando {self.target_pkg}...")
                cmd = maybe_pkexec(["apt-get", "install", "--only-upgrade", "-y", self.target_pkg])
            elif self.action_type == "update_cache":
                self.status_signal.emit("Buscando actualizaciones...")
                cmd = maybe_pkexec(["apt-get", "update"])
            elif self.action_type == "upgrade_all":
                self.status_signal.emit("Instalando todas las actualizaciones...")
                cmd = maybe_pkexec(["apt-get", "upgrade", "-y"])
            elif self.action_type == "upgrade_system":
                self.status_signal.emit("Ejecutando actualización de distribución...")
                cmd = maybe_pkexec(["apt-get", "dist-upgrade", "-y"])

        elif self.distro_id in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix"]:
            if self.action_type == "uninstall":
                self.status_signal.emit(f"Desinstalando {self.target_pkg}...")
                cmd = maybe_pkexec(["pacman", "-Rns", "--noconfirm", self.target_pkg])
            elif self.action_type == "upgrade_single":
                self.status_signal.emit(f"Actualizando {self.target_pkg}...")
                cmd = maybe_pkexec(["pacman", "-S", "--noconfirm", self.target_pkg])
            elif self.action_type == "update_cache":
                self.status_signal.emit("Buscando actualizaciones...")
                cmd = maybe_pkexec(["pacman", "-Sy"])
            elif self.action_type == "upgrade_all" or self.action_type == "upgrade_system":
                self.status_signal.emit("Actualizando sistema con Pacman...")
                cmd = maybe_pkexec(["pacman", "-Syu", "--noconfirm"])

        elif self.distro_id in ["fedora", "rhel", "centos", "rocky", "almalinux", "nobara"]:
            if self.action_type == "uninstall":
                self.status_signal.emit(f"Desinstalando {self.target_pkg}...")
                cmd = maybe_pkexec(["dnf", "remove", "-y", self.target_pkg])
            elif self.action_type == "upgrade_single":
                self.status_signal.emit(f"Actualizando {self.target_pkg}...")
                cmd = maybe_pkexec(["dnf", "upgrade", "-y", self.target_pkg])
            elif self.action_type == "update_cache":
                self.status_signal.emit("Buscando actualizaciones...")
                cmd = maybe_pkexec(["dnf", "check-update"])
            elif self.action_type == "upgrade_all" or self.action_type == "upgrade_system":
                self.status_signal.emit("Actualizando sistema con Dnf...")
                cmd = maybe_pkexec(["dnf", "upgrade", "-y"])

        if not cmd:
            self.finished_signal.emit(False, "Acción o distribución no soportada.")
            return

        allowed_codes = (0, 100) if ("dnf" in cmd and "check-update" in cmd) else (0,)
        self.run_command(cmd, allowed_codes=allowed_codes)
        self.finished_signal.emit(True, "La acción en el sistema finalizó correctamente.")

    def run_command(self, cmd, allowed_codes=(0,)):
        self.log_signal.emit(f"Ejecutando: {' '.join(cmd)}")
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )

        while True:
            output = process.stdout.readline()
            if output == '' and process.poll() is not None:
                break
            if output:
                self.log_signal.emit(output.strip())

        rc = process.poll()
        if rc not in allowed_codes:
            raise Exception(f"El comando falló con código de salida {rc}")

    def simular_accion_windows(self):
        self.log_signal.emit("================================================")
        self.log_signal.emit(f"MODO SIMULACIÓN ACTIVADO (OS: Windows)")
        self.log_signal.emit("================================================")
        
        if self.action_type == "uninstall":
            self.status_signal.emit(f"Desinstalando {self.target_pkg}...")
            self.log_signal.emit(f"Comando simulado: sudo apt-get purge -y {self.target_pkg}")
            time.sleep(1)
            self.log_signal.emit(f"Eliminando archivos de {self.target_pkg}...")
            for i in range(1, 6):
                time.sleep(0.3)
                self.log_signal.emit(f" -> Purgando: [{'#' * i}{'.' * (5-i)}] {i*20}%")
            self.finished_signal.emit(True, f"Paquete '{self.target_pkg}' desinstalado virtualmente.")

        elif self.action_type == "upgrade_single":
            self.status_signal.emit(f"Actualizando {self.target_pkg}...")
            self.log_signal.emit(f"Comando simulado: sudo apt-get install --only-upgrade {self.target_pkg}")
            time.sleep(0.5)
            self.log_signal.emit(f"Descargando actualización para '{self.target_pkg}'...")
            for i in range(1, 6):
                time.sleep(0.2)
                self.log_signal.emit(f" Descarga: [{'=' * i}{' ' * (5-i)}] {i*20}%")
            self.finished_signal.emit(True, f"Paquete '{self.target_pkg}' actualizado virtualmente.")

        elif self.action_type == "update_cache":
            self.status_signal.emit("Buscando actualizaciones...")
            self.log_signal.emit("Comando simulado: sudo apt-get update")
            for i in range(1, 4):
                time.sleep(0.5)
                self.log_signal.emit(f"Obj:{i} http://archive.ubuntu.com/ubuntu jammy InRelease")
            self.log_signal.emit("Leyendo lista de paquetes... Hecho.")
            self.finished_signal.emit(True, "Base de datos de paquetes actualizada virtualmente.")

        elif self.action_type == "upgrade_all":
            self.status_signal.emit("Instalando todas las actualizaciones...")
            self.log_signal.emit("Comando simulado: sudo apt-get upgrade -y")
            time.sleep(1)
            for p in ["google-chrome-stable", "visual-studio-code", "vlc", "python3-pip", "linux-image-generic", "nodejs"]:
                self.log_signal.emit(f" -> Actualizando {p}...")
                time.sleep(0.3)
            self.finished_signal.emit(True, "Todos los paquetes han sido actualizados virtualmente.")

        elif self.action_type == "upgrade_system":
            self.status_signal.emit("Actualizando sistema operativo...")
            self.log_signal.emit("Comando simulado: sudo apt-get dist-upgrade -y")
            for i in range(1, 4):
                time.sleep(0.5)
                self.log_signal.emit(f" -> Configurando kernel: {i*33}%")
            self.finished_signal.emit(True, "Sistema operativo actualizado virtualmente.")


class SystemCleanerWorker(QThread):
    log_signal = Signal(str)
    finished_signal = Signal(bool, dict) 

    def __init__(self, action_type, distro_id, options):
        super().__init__()
        self.action_type = action_type 
        self.distro_id = distro_id
        self.options = options 

    def run(self):
        try:
            if self.action_type == "analyze":
                self.ejecutar_analisis()
            elif self.action_type == "clean":
                self.ejecutar_limpieza()
        except Exception as e:
            self.log_signal.emit(f"ERROR: {str(e)}")
            self.finished_signal.emit(False, {})

    def ejecutar_analisis(self):
        self.log_signal.emit("Iniciando análisis del sistema...")
        time.sleep(1)

        cache_bytes = 0
        orphans_count = 0
        logs_bytes = 0
        user_cache_bytes = 0

        if os.name == 'nt' or self.distro_id == "generic":
            cache_bytes = 154 * 1024 * 1024  
            orphans_count = 8                
            logs_bytes = 42 * 1024 * 1024    
            user_cache_bytes = 210 * 1024 * 1024
            self.log_signal.emit("[Simulación] Escaneando caché temporal del explorador... 154 MB")
            self.log_signal.emit("[Simulación] Escaneando registros de volcado antiguos... 42 MB")
            self.log_signal.emit("[Simulación] Escaneando carpeta de caché del usuario... 210 MB")
        else:
            if self.options["cache"]:
                self.log_signal.emit("Analizando carpeta de caché de paquetes...")
                path_cache = ""
                if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop"]:
                    path_cache = "/var/cache/apt/archives"
                elif self.distro_id in ["fedora", "rhel"]:
                    path_cache = "/var/cache/dnf"
                elif self.distro_id in ["arch", "manjaro"]:
                    path_cache = "/var/cache/pacman/pkg"
                
                if path_cache and os.path.exists(path_cache):
                    cache_bytes = self.get_dir_size(path_cache)
                    
            if self.options["orphans"]:
                self.log_signal.emit("Consultando base de datos de huérfanos...")
                try:
                    if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop"]:
                        process = subprocess.Popen(["apt-get", "-s", "autoremove"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        stdout, _ = process.communicate()
                        for line in stdout.splitlines():
                            if line.startswith("Remv "):
                                orphans_count += 1
                    elif self.distro_id in ["arch", "manjaro"]:
                        process = subprocess.Popen(["pacman", "-Qtdq"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                        stdout, _ = process.communicate()
                        orphans_count = len(stdout.splitlines())
                except:
                    pass

            if self.options["logs"]:
                self.log_signal.emit("Midiendo tamaño de logs del sistema...")
                if os.path.exists("/var/log"):
                    logs_bytes = self.get_dir_size("/var/log")

            if self.options.get("user_cache"):
                self.log_signal.emit("Analizando carpeta de caché del usuario (~/.cache)...")
                home_dir = obtener_home_usuario()
                path_user_cache = os.path.join(home_dir, ".cache")
                if os.path.exists(path_user_cache):
                    user_cache_bytes = self.get_dir_size(path_user_cache)

        total_bytes = 0
        res = {}
        if self.options["cache"]:
            total_bytes += cache_bytes
            res["cache"] = self.format_bytes(cache_bytes)
        else:
            res["cache"] = "0 MB"

        if self.options["orphans"]:
            orphans_bytes = orphans_count * 15 * 1024 * 1024
            total_bytes += orphans_bytes
            res["orphans"] = f"{orphans_count} paquetes ({self.format_bytes(orphans_bytes)})"
        else:
            res["orphans"] = "0 paquetes (0 MB)"

        if self.options["logs"]:
            total_bytes += logs_bytes
            res["logs"] = self.format_bytes(logs_bytes)
        else:
            res["logs"] = "0 MB"

        if self.options.get("user_cache"):
            total_bytes += user_cache_bytes
            res["user_cache"] = self.format_bytes(user_cache_bytes)
        else:
            res["user_cache"] = "0 MB"

        res["total"] = self.format_bytes(total_bytes)
        self.log_signal.emit(f"Análisis completado. Espacio total liberable estimado: {res['total']}.")
        self.finished_signal.emit(True, res)

    def ejecutar_limpieza(self):
        self.log_signal.emit("Iniciando purga de archivos...")
        time.sleep(1)

        if os.name == 'nt' or self.distro_id == "generic":
            if self.options["cache"]:
                self.log_signal.emit(" -> Eliminando caché temporal de paquetes... Hecho.")
                time.sleep(0.5)
            if self.options["orphans"]:
                self.log_signal.emit(" -> Desinstalando 8 paquetes huérfanos... Hecho.")
                time.sleep(0.5)
            if self.options["logs"]:
                self.log_signal.emit(" -> Vaciando archivos de logs antiguos... Hecho.")
                time.sleep(0.5)
            if self.options.get("user_cache"):
                self.log_signal.emit(" -> Limpiando carpeta de caché del usuario... Hecho.")
                time.sleep(0.5)
        else:
            if self.options["cache"]:
                self.log_signal.emit("Limpiando caché del gestor de paquetes...")
                cmd = []
                if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop", "kali", "zorin", "elementary"]:
                    cmd = maybe_pkexec(["apt-get", "clean"])
                elif self.distro_id in ["fedora", "rhel", "centos", "rocky", "almalinux", "nobara"]:
                    cmd = maybe_pkexec(["dnf", "clean", "all"])
                elif self.distro_id in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix"]:
                    cmd = maybe_pkexec(["pacman", "-Scc", "--noconfirm"])
                
                if cmd:
                    self.run_silent_cmd(cmd)

            if self.options["orphans"]:
                self.log_signal.emit("Eliminando paquetes huérfanos del sistema...")
                cmd = []
                if self.distro_id in ["ubuntu", "debian", "linuxmint", "pop", "kali", "zorin", "elementary"]:
                    cmd = maybe_pkexec(["apt-get", "autoremove", "-y"])
                elif self.distro_id in ["fedora", "rhel", "centos", "rocky", "almalinux", "nobara"]:
                    cmd = maybe_pkexec(["dnf", "autoremove", "-y"])
                elif self.distro_id in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix"]:
                    try:
                        p_check = subprocess.Popen(["pacman", "-Qtdq"], stdout=subprocess.PIPE, text=True)
                        orphans = p_check.communicate()[0].strip().split()
                        if orphans:
                            cmd = maybe_pkexec(["pacman", "-Rns", "--noconfirm"] + orphans)
                    except:
                        pass
                
                if cmd:
                    self.run_silent_cmd(cmd)

            if self.options["logs"]:
                self.log_signal.emit("Rotando y reduciendo logs del sistema a 50MB...")
                cmd = maybe_pkexec(["journalctl", "--vacuum-size=50M"])
                self.run_silent_cmd(cmd)

            if self.options.get("user_cache"):
                self.log_signal.emit("Limpiando carpeta de caché del usuario (~/.cache)...")
                home_dir = obtener_home_usuario()
                path_user_cache = os.path.join(home_dir, ".cache")
                if os.path.exists(path_user_cache):
                    for item in os.listdir(path_user_cache):
                        item_path = os.path.join(path_user_cache, item)
                        try:
                            if os.path.isdir(item_path):
                                shutil.rmtree(item_path)
                            else:
                                os.remove(item_path)
                        except Exception:
                            pass
                self.log_signal.emit(" -> Caché de usuario limpia... Hecho.")

        self.log_signal.emit("Mantenimiento y limpieza de disco finalizados correctamente.")
        self.finished_signal.emit(True, {"cleaned": "true"})

    def get_dir_size(self, path):
        total = 0
        try:
            for entry in os.scandir(path):
                if entry.is_file():
                    total += entry.stat().st_size
                elif entry.is_dir():
                    total += self.get_dir_size(entry.path)
        except:
            pass
        return total

    def format_bytes(self, size_bytes):
        if size_bytes == 0:
            return "0 MB"
        mb = size_bytes / (1024 * 1024)
        if mb > 1024:
            return f"{round(mb / 1024, 2)} GB"
        return f"{round(mb, 2)} MB"

    def run_silent_cmd(self, cmd):
        try:
            self.log_signal.emit(f"Ejecutando: {' '.join(cmd)}")
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            while True:
                out = process.stdout.readline()
                if out == '' and process.poll() is not None:
                    break
                if out:
                    self.log_signal.emit(f"  [Output] {out.strip()}")
        except Exception as e:
            self.log_signal.emit(f"Error ejecutando comando de limpieza: {e}")


class ServiceActionWorker(QThread):
    """Hilo encargado de iniciar, detener o reiniciar servicios systemd de forma asíncrona."""
    log_signal = Signal(str)
    status_signal = Signal(str)
    finished_signal = Signal(bool, str)

    def __init__(self, action_type, distro_id, service_name):
        super().__init__()
        self.action_type = action_type # "start", "stop", "restart"
        self.distro_id = distro_id
        self.service_name = service_name

    def run(self):
        try:
            if os.name == 'nt' or self.distro_id == "generic":
                # Simular acción de servicio en Windows
                self.simular_servicio_windows()
                return
            
            # Ejecutar systemctl real en Linux con pkexec
            self.ejecutar_servicio_linux()
        except Exception as e:
            self.log_signal.emit(f"ERROR: {str(e)}")
            self.finished_signal.emit(False, f"La operación de servicio falló: {str(e)}")

    def ejecutar_servicio_linux(self):
        accion_verbos = {
            "start": "Iniciando",
            "stop": "Deteniendo",
            "restart": "Reiniciando"
        }
        self.status_signal.emit(f"{accion_verbos[self.action_type]} servicio {self.service_name}...")
        
        # Comando usando pkexec solo si no somos ya root
        cmd = maybe_pkexec(["systemctl", self.action_type, f"{self.service_name}.service"])
        self.log_signal.emit(f"Ejecutando: {' '.join(cmd)}")
        
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )
        
        # Capturar la salida si la hay (generalmente systemctl no saca nada si tiene éxito)
        while True:
            out = process.stdout.readline()
            if out == '' and process.poll() is not None:
                break
            if out:
                self.log_signal.emit(out.strip())
                
        rc = process.poll()
        if rc == 0:
            self.finished_signal.emit(True, f"Servicio '{self.service_name}' ejecutado con [{self.action_type}] correctamente.")
        else:
            raise Exception(f"Comando systemctl retornó código de salida {rc}")

    def simular_servicio_windows(self):
        global ESTADO_SERVICIOS_SIMULADO
        accion_verbos = {
            "start": "Iniciando",
            "stop": "Deteniendo",
            "restart": "Reiniciando"
        }
        self.status_signal.emit(f"{accion_verbos[self.action_type]} servicio {self.service_name}...")
        self.log_signal.emit(f"[Simulado] Ejecutando: sudo systemctl {self.action_type} {self.service_name}")
        time.sleep(1.2)
        
        # Cambiar el estado simulado en caché
        if self.action_type == "start":
            ESTADO_SERVICIOS_SIMULADO[self.service_name] = "Activo"
        elif self.action_type == "stop":
            ESTADO_SERVICIOS_SIMULADO[self.service_name] = "Inactivo"
        elif self.action_type == "restart":
            ESTADO_SERVICIOS_SIMULADO[self.service_name] = "Activo"
            self.log_signal.emit(f"[Simulado] Deteniendo {self.service_name}... Hecho.")
            time.sleep(0.3)
            self.log_signal.emit(f"[Simulado] Iniciando {self.service_name}... Hecho.")
            
        self.log_signal.emit(f"Servicio '{self.service_name}' ha cambiado a estado: {ESTADO_SERVICIOS_SIMULADO[self.service_name]}.")
        self.finished_signal.emit(True, f"Servicio '{self.service_name}' [{self.action_type}] completado con éxito.")
