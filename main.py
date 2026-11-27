import os
import sys
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QLabel, QVBoxLayout, 
    QHBoxLayout, QWidget, QComboBox, QTextEdit, QFrame,
    QPushButton, QStackedWidget, QLineEdit, QTableWidget,
    QTableWidgetItem, QHeaderView, QTabBar, QMessageBox,
    QButtonGroup, QProgressBar, QCheckBox, QGridLayout
)
from PySide6.QtCore import Qt, Signal, Slot, QTimer
from PySide6.QtGui import QFont, QIcon

# Importar trabajadores y funciones del instalador
from installer import (
    InstallWorker, PackageListWorker, PackageActionWorker, 
    SystemCleanerWorker, ServiceActionWorker, obtener_detalles_os, 
    obtener_informacion_hardware, obtener_porcentajes_recursos,
    obtener_lista_procesos, finalizar_proceso, obtener_estado_servicios
)
from locale_helper import tr


class AreaArrastrarSoltar(QFrame):
    """Componente para la carga visual drag-and-drop de archivos .tar.gz."""
    archivo_soltado = Signal(str)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        self.setObjectName("AreaArrastrarSoltar")
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        self.label_titulo = QLabel(tr("Arrastra tu archivo comprimido aquí"))
        self.label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_titulo.setObjectName("DropTitle")
        
        self.label_subtitulo = QLabel(tr("Soporta .tar.gz, .tgz, .tar.xz, .txz, .tar.zst, .tzst y .zip"))
        self.label_subtitulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label_subtitulo.setObjectName("DropSubtitle")
        
        layout.addWidget(self.label_titulo)
        layout.addWidget(self.label_subtitulo)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.establecer_estilo_normal()

    def establecer_estilo_normal(self):
        self.setStyleSheet("""
            #AreaArrastrarSoltar {
                border: 2px dashed #4f46e5;
                border-radius: 12px;
                background-color: #1e1b4b;
            }
            #DropTitle {
                color: #e0e7ff;
                font-size: 16px;
                font-weight: bold;
            }
            #DropSubtitle {
                color: #818cf8;
                font-size: 12px;
            }
        """)

    def establecer_estilo_flotando(self):
        self.setStyleSheet("""
            #AreaArrastrarSoltar {
                border: 2px dashed #a855f7;
                border-radius: 12px;
                background-color: #3b0764;
            }
            #DropTitle {
                color: #f3e8ff;
                font-size: 16px;
                font-weight: bold;
            }
            #DropSubtitle {
                color: #c084fc;
                font-size: 12px;
            }
        """)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            ruta = event.mimeData().urls()[0].toLocalFile()
            if ruta.endswith(('.tar.gz', '.tgz', '.tar.xz', '.txz', '.tar.zst', '.tzst', '.zip')):
                self.establecer_estilo_flotando()
                event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self.establecer_estilo_normal()

    def dropEvent(self, event):
        self.establecer_estilo_normal()
        urls = event.mimeData().urls()
        if urls:
            ruta = urls[0].toLocalFile()
            self.archivo_soltado.emit(ruta)


class VentanaPrincipal(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("TuxDash Linux Suite"))
        self.resize(950, 650)
        self.setMinimumSize(850, 580)
        
        self.hilo_instalacion = None
        self.hilo_lista = None
        self.hilo_accion = None
        self.hilo_limpieza = None
        self.hilo_servicio = None
        
        self.paquetes_totales = [] # Caché de la lista de paquetes
        self.procesos_totales = [] # Caché de la lista de procesos
        self.os_info = obtener_detalles_os()
        self.hardware_info = obtener_informacion_hardware()
        
        self.aplicar_estilos()
        self.init_ui()
        
        # Cargar los paquetes instalados por primera vez
        self.recargar_lista_paquetes()

        # Temporizador para actualizar recursos, procesos y servicios en tiempo real
        self.timer_monitoreo = QTimer(self)
        self.timer_monitoreo.timeout.connect(self.actualizar_datos_periodicos)
        self.timer_monitoreo.start(2000) # Cada 2 segundos

    def init_ui(self):
        # Widget raíz con distribución horizontal (Sidebar a la izquierda, Contenido a la derecha)
        widget_raiz = QWidget()
        layout_raiz = QHBoxLayout(widget_raiz)
        layout_raiz.setContentsMargins(0, 0, 0, 0)
        layout_raiz.setSpacing(0)

        # ----------------- SIDEBAR -----------------
        sidebar_frame = QFrame()
        sidebar_frame.setObjectName("SidebarFrame")
        layout_sidebar = QVBoxLayout(sidebar_frame)
        layout_sidebar.setContentsMargins(10, 20, 10, 20)
        layout_sidebar.setSpacing(10)

        # Logo / Título del Sidebar
        self.label_logo = QLabel(tr("Software Suite"))
        self.label_logo.setObjectName("SidebarTitle")
        self.label_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_sidebar.addWidget(self.label_logo)

        # Divisor
        linea = QFrame()
        linea.setFrameShape(QFrame.Shape.HLine)
        linea.setFrameShadow(QFrame.Shadow.Sunken)
        linea.setStyleSheet("background-color: #1e293b;")
        layout_sidebar.addWidget(linea)

        # Botones de navegación del Sidebar
        self.btn_install = QPushButton(tr("📥 Instalar .tar.gz"))
        self.btn_install.setCheckable(True)
        self.btn_install.setChecked(True)
        self.btn_install.setObjectName("SidebarBtn")
        self.btn_install.setProperty("class", "SidebarButton")

        self.btn_manage = QPushButton(tr("📦 Gestor Paquetes"))
        self.btn_manage.setCheckable(True)
        self.btn_manage.setObjectName("SidebarBtn")
        self.btn_manage.setProperty("class", "SidebarButton")

        self.btn_clean = QPushButton(tr("🧹 Limpieza Sistema"))
        self.btn_clean.setCheckable(True)
        self.btn_clean.setObjectName("SidebarBtn")
        self.btn_clean.setProperty("class", "SidebarButton")

        self.btn_monitor = QPushButton(tr("📊 Monitor Recursos"))
        self.btn_monitor.setCheckable(True)
        self.btn_monitor.setObjectName("SidebarBtn")
        self.btn_monitor.setProperty("class", "SidebarButton")

        self.btn_processes = QPushButton(tr("☠️ Admin Procesos"))
        self.btn_processes.setCheckable(True)
        self.btn_processes.setObjectName("SidebarBtn")
        self.btn_processes.setProperty("class", "SidebarButton")

        self.btn_services = QPushButton(tr("⚙️ Servicios Sistema"))
        self.btn_services.setCheckable(True)
        self.btn_services.setObjectName("SidebarBtn")
        self.btn_services.setProperty("class", "SidebarButton")

        self.btn_info = QPushButton(tr("ℹ️ Info / Acerca"))
        self.btn_info.setCheckable(True)
        self.btn_info.setObjectName("SidebarBtn")
        self.btn_info.setProperty("class", "SidebarButton")

        # Agruparlos para que actúen como exclusión mutua
        self.grupo_sidebar = QButtonGroup(self)
        self.grupo_sidebar.addButton(self.btn_install, 0)
        self.grupo_sidebar.addButton(self.btn_manage, 1)
        self.grupo_sidebar.addButton(self.btn_clean, 2)
        self.grupo_sidebar.addButton(self.btn_monitor, 3)
        self.grupo_sidebar.addButton(self.btn_processes, 4)
        self.grupo_sidebar.addButton(self.btn_services, 5)
        self.grupo_sidebar.addButton(self.btn_info, 6)
        self.grupo_sidebar.idClicked.connect(self.cambiar_vista)

        layout_sidebar.addWidget(self.btn_install)
        layout_sidebar.addWidget(self.btn_manage)
        layout_sidebar.addWidget(self.btn_clean)
        layout_sidebar.addWidget(self.btn_monitor)
        layout_sidebar.addWidget(self.btn_processes)
        layout_sidebar.addWidget(self.btn_services)
        layout_sidebar.addWidget(self.btn_info)
        layout_sidebar.addStretch()

        # Mostrar OS info abajo del Sidebar
        label_os = QLabel(f"SO: {self.os_info['name']}\nVer: {self.os_info['version']}")
        label_os.setObjectName("SidebarOSLabel")
        label_os.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_sidebar.addWidget(label_os)

        layout_raiz.addWidget(sidebar_frame)

        # ----------------- CONTENIDO CENTRAL (STACKED WIDGET) -----------------
        self.stacked_widget = QStackedWidget()
        
        # Inicializar las vistas independientes
        self.vista_instalador = self.crear_vista_instalador()
        self.vista_gestor = self.crear_vista_gestor()
        self.vista_limpiador = self.crear_vista_limpiador()
        self.vista_monitor = self.crear_vista_monitor()
        self.vista_procesos = self.crear_vista_procesos()
        self.vista_servicios = self.crear_vista_servicios()
        self.vista_info = self.crear_vista_info()

        self.stacked_widget.addWidget(self.vista_instalador)
        self.stacked_widget.addWidget(self.vista_gestor)
        self.stacked_widget.addWidget(self.vista_limpiador)
        self.stacked_widget.addWidget(self.vista_monitor)
        self.stacked_widget.addWidget(self.vista_procesos)
        self.stacked_widget.addWidget(self.vista_servicios)
        self.stacked_widget.addWidget(self.vista_info)

        layout_raiz.addWidget(self.stacked_widget)
        self.setCentralWidget(widget_raiz)

    # =========================================================================
    # VISTA 1: INSTALADOR TAR.GZ
    # =========================================================================
    def crear_vista_instalador(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        label_titulo = QLabel(tr("Instalador de Paquetes Comprimidos"))
        label_titulo.setObjectName("HeaderLabel")
        layout.addWidget(label_titulo)

        layout_distro = QHBoxLayout()
        label_distro = QLabel(tr("Distribución objetivo de la instalación:"))
        label_distro.setObjectName("LabelNormal")
        
        self.combobox_distro = QComboBox()
        self.combobox_distro.addItems([
            "Ubuntu / Debian / Linux Mint (Apt)",
            "Fedora / RHEL / CentOS (Dnf)",
            "Arch Linux / Manjaro (Pacman)",
            tr("Otro / Solo Extraer")
        ])
        
        distro_id = self.os_info.get("id", "").lower()
        id_like = self.os_info.get("id_like", "").lower()
        
        if distro_id in ["ubuntu", "debian", "linuxmint", "pop", "kali", "zorin", "elementary"] or "ubuntu" in id_like or "debian" in id_like:
            self.combobox_distro.setCurrentIndex(0)
        elif distro_id in ["fedora", "rhel", "centos", "rocky", "almalinux", "nobara"] or "fedora" in id_like or "rhel" in id_like:
            self.combobox_distro.setCurrentIndex(1)
        elif distro_id in ["arch", "manjaro", "cachyos", "endeavouros", "garuda", "artix"] or "arch" in id_like:
            self.combobox_distro.setCurrentIndex(2)
        else:
            self.combobox_distro.setCurrentIndex(3)

        layout_distro.addWidget(label_distro)
        layout_distro.addWidget(self.combobox_distro)
        layout_distro.addStretch()
        layout.addLayout(layout_distro)

        self.area_drop = AreaArrastrarSoltar()
        self.area_drop.archivo_soltado.connect(self.iniciar_instalacion_tar)
        layout.addWidget(self.area_drop)

        self.label_estado_tar = QLabel(tr("Estado: Listo"))
        self.label_estado_tar.setObjectName("StatusLabel")
        layout.addWidget(self.label_estado_tar)

        self.consola_tar = QTextEdit()
        self.consola_tar.setReadOnly(True)
        self.consola_tar.setPlaceholderText(tr("Logs de compilación e instalación en tiempo real..."))
        layout.addWidget(self.consola_tar)

        return vista

    # =========================================================================
    # VISTA 2: GESTOR DE PAQUETES NATIVOS
    # =========================================================================
    def crear_vista_gestor(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        layout_cabecera = QHBoxLayout()
        label_titulo = QLabel(tr("Administrador de Paquetes"))
        label_titulo.setObjectName("HeaderLabel")
        layout_cabecera.addWidget(label_titulo)
        layout_cabecera.addStretch()

        self.btn_sys_update = QPushButton(tr("🔄 Buscar Actualizaciones"))
        self.btn_sys_update.setProperty("class", "ActionButton")
        self.btn_sys_update.clicked.connect(lambda: self.ejecutar_accion_sistema("update_cache"))

        self.btn_sys_upgrade = QPushButton(tr("⚡ Actualizar Todo"))
        self.btn_sys_upgrade.setObjectName("BtnUpgrade")
        self.btn_sys_upgrade.setProperty("class", "ActionButton")
        self.btn_sys_upgrade.clicked.connect(lambda: self.ejecutar_accion_sistema("upgrade_all"))

        self.btn_dist_upgrade = QPushButton(tr("💻 Actualizar S.O."))
        self.btn_dist_upgrade.setObjectName("BtnDistUpgrade")
        self.btn_dist_upgrade.setProperty("class", "ActionButton")
        self.btn_dist_upgrade.clicked.connect(lambda: self.ejecutar_accion_sistema("upgrade_system"))

        layout_cabecera.addWidget(self.btn_sys_update)
        layout_cabecera.addWidget(self.btn_sys_upgrade)
        layout_cabecera.addWidget(self.btn_dist_upgrade)
        layout.addLayout(layout_cabecera)

        layout_search = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(tr("🔍 Buscar paquete instalado por nombre..."))
        self.search_input.textChanged.connect(self.filtrar_paquetes)
        
        self.btn_recargar = QPushButton(tr("🔄 Recargar Lista"))
        self.btn_recargar.setStyleSheet("padding: 6px 12px;")
        self.btn_recargar.clicked.connect(self.recargar_lista_paquetes)
        
        layout_search.addWidget(self.search_input)
        layout_search.addWidget(self.btn_recargar)
        layout.addLayout(layout_search)

        self.tab_categorias = QTabBar()
        self.tab_categorias.addTab(tr("📥 Actualizaciones"))
        self.tab_categorias.addTab(tr("🖥️ Aplicaciones"))
        self.tab_categorias.addTab(tr("⚙️ Desarrollo"))
        self.tab_categorias.addTab(tr("🗃️ Sistema"))
        self.tab_categorias.addTab(tr("📦 Todo"))
        self.tab_categorias.setCurrentIndex(4) 
        self.tab_categorias.currentChanged.connect(self.filtrar_paquetes)
        layout.addWidget(self.tab_categorias)

        self.tabla = QTableWidget()
        self.tabla.setColumnCount(4)
        self.tabla.setHorizontalHeaderLabels([tr("Nombre del Paquete"), tr("Versión"), tr("Estado"), tr("Acciones")])
        self.tabla.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabla.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabla)

        self.label_estado_gestor = QLabel(tr("Estado: Cargando lista de paquetes..."))
        self.label_estado_gestor.setObjectName("StatusLabel")
        layout.addWidget(self.label_estado_gestor)

        self.progress_bar_gestor = QProgressBar()
        self.progress_bar_gestor.setFixedHeight(4)
        self.progress_bar_gestor.setTextVisible(False)
        self.progress_bar_gestor.setRange(0, 0)
        self.progress_bar_gestor.setStyleSheet("""
            QProgressBar {
                background-color: transparent;
                border: none;
                height: 4px;
            }
            QProgressBar::chunk {
                background-color: #6366f1;
            }
        """)
        self.progress_bar_gestor.setVisible(True)
        layout.addWidget(self.progress_bar_gestor)

        self.consola_gestor = QTextEdit()
        self.consola_gestor.setReadOnly(True)
        self.consola_gestor.setFixedHeight(100)
        self.consola_gestor.setPlaceholderText(tr("Logs de mantenimiento y operaciones en segundo plano..."))
        layout.addWidget(self.consola_gestor)

        return vista

    # =========================================================================
    # VISTA 3: LIMPIADOR DEL SISTEMA (CLEANER)
    # =========================================================================
    def crear_vista_limpiador(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        label_titulo = QLabel(tr("Limpiador de Espacio en Disco"))
        label_titulo.setObjectName("HeaderLabel")
        layout.addWidget(label_titulo)

        label_desc = QLabel(tr("Libera espacio en el disco eliminando archivos de caché de software, logs obsoletos y dependencias huérfanas."))
        label_desc.setObjectName("LabelNormal")
        layout.addWidget(label_desc)

        self.group_options = QFrame()
        self.group_options.setStyleSheet("background-color: #111827; border: 1px solid #1e293b; border-radius: 8px; padding: 15px;")
        layout_options = QVBoxLayout(self.group_options)
        layout_options.setSpacing(10)

        self.cb_cache = QCheckBox(tr("🧹 Eliminar caché de descargas del Gestor de Paquetes"))
        self.cb_cache.setChecked(True)
        self.cb_orphans = QCheckBox(tr("📦 Desinstalar paquetes huérfanos del sistema (sin uso)"))
        self.cb_orphans.setChecked(True)
        self.cb_logs = QCheckBox(tr("📄 Rotar y reducir archivos de registro (logs antiguos)"))
        self.cb_logs.setChecked(True)
        self.cb_user_cache = QCheckBox(tr("👤 Limpiar carpeta de caché del usuario (~/.cache)"))
        self.cb_user_cache.setChecked(True)

        layout_options.addWidget(self.cb_cache)
        layout_options.addWidget(self.cb_orphans)
        layout_options.addWidget(self.cb_logs)
        layout_options.addWidget(self.cb_user_cache)
        layout.addWidget(self.group_options)

        self.frame_res = QFrame()
        self.frame_res.setStyleSheet("background-color: #0b0f19; border: 1px dashed #334155; border-radius: 8px; padding: 15px;")
        layout_res = QVBoxLayout(self.frame_res)
        
        self.label_res_cache = QLabel(tr("• Caché de descargas: Pendiente de analizar"))
        self.label_res_cache.setObjectName("LabelNormal")
        self.label_res_orphans = QLabel(tr("• Paquetes huérfanos: Pendiente de analizar"))
        self.label_res_orphans.setObjectName("LabelNormal")
        self.label_res_logs = QLabel(tr("• Registros de logs: Pendiente de analizar"))
        self.label_res_logs.setObjectName("LabelNormal")
        self.label_res_user_cache = QLabel(tr("• Caché del usuario: Pendiente de analizar"))
        self.label_res_user_cache.setObjectName("LabelNormal")

        self.label_res_total = QLabel(tr("Espacio estimado recuperable: 0 MB"))
        self.label_res_total.setStyleSheet("color: #38bdf8; font-size: 16px; font-weight: bold; margin-top: 10px;")

        layout_res.addWidget(self.label_res_cache)
        layout_res.addWidget(self.label_res_orphans)
        layout_res.addWidget(self.label_res_logs)
        layout_res.addWidget(self.label_res_user_cache)
        layout_res.addWidget(self.label_res_total)
        layout.addWidget(self.frame_res)

        layout_buttons = QHBoxLayout()
        self.btn_analizar = QPushButton(tr("🔍 Analizar Sistema"))
        self.btn_analizar.setProperty("class", "ActionButton")
        self.btn_analizar.clicked.connect(self.analizar_sistema)

        self.btn_limpiar = QPushButton(tr("🧹 Ejecutar Limpieza"))
        self.btn_limpiar.setProperty("class", "ActionButton")
        self.btn_limpiar.setStyleSheet("background-color: #ef4444; border-color: #ef4444; color: white;")
        self.btn_limpiar.setEnabled(False) 
        self.btn_limpiar.clicked.connect(self.limpiar_sistema)

        layout_buttons.addWidget(self.btn_analizar)
        layout_buttons.addWidget(self.btn_limpiar)
        layout_buttons.addStretch()
        layout.addLayout(layout_buttons)

        self.consola_limpieza = QTextEdit()
        self.consola_limpieza.setReadOnly(True)
        self.consola_limpieza.setFixedHeight(120)
        self.consola_limpieza.setPlaceholderText(tr("Logs del limpiador del sistema..."))
        layout.addWidget(self.consola_limpieza)

        return vista

    # =========================================================================
    # VISTA 4: MONITOR DE RECURSOS (DASHBOARD)
    # =========================================================================
    def crear_vista_monitor(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(20)

        label_titulo = QLabel(tr("Monitor de Hardware y Recursos"))
        label_titulo.setObjectName("HeaderLabel")
        layout.addWidget(label_titulo)

        frame_hw = QFrame()
        frame_hw.setStyleSheet("background-color: #111827; border: 1px solid #1e293b; border-radius: 8px; padding: 15px;")
        layout_hw = QGridLayout(frame_hw)
        layout_hw.setSpacing(10)

        self.label_hw_cpu = QLabel(f"<b>{tr('CPU')}:</b> {self.hardware_info['cpu']}")
        self.label_hw_cores = QLabel(f"<b>{tr('Núcleos')}:</b> {self.hardware_info['cores']}")
        self.label_hw_ram = QLabel(f"<b>{tr('RAM Total')}:</b> {self.hardware_info['ram']}")
        self.label_hw_disk = QLabel(f"<b>{tr('Disco Total')}:</b> {self.hardware_info['disk']}")
        self.label_hw_kernel = QLabel(f"<b>{tr('Núcleo Kernel')}:</b> {self.hardware_info['kernel']}")
        self.label_hw_uptime = QLabel(f"<b>{tr('Tiempo Encendido')}:</b> {self.hardware_info['uptime']}")

        for label in [self.label_hw_cpu, self.label_hw_cores, self.label_hw_ram, 
                      self.label_hw_disk, self.label_hw_kernel, self.label_hw_uptime]:
            label.setStyleSheet("color: #e2e8f0; font-size: 12px;")

        layout_hw.addWidget(self.label_hw_cpu, 0, 0)
        layout_hw.addWidget(self.label_hw_cores, 0, 1)
        layout_hw.addWidget(self.label_hw_ram, 1, 0)
        layout_hw.addWidget(self.label_hw_disk, 1, 1)
        layout_hw.addWidget(self.label_hw_kernel, 2, 0)
        layout_hw.addWidget(self.label_hw_uptime, 2, 1)

        layout.addWidget(frame_hw)

        frame_resources = QFrame()
        frame_resources.setStyleSheet("background-color: #05070c; border: 1px solid #0f172a; border-radius: 8px; padding: 20px;")
        layout_resources = QVBoxLayout(frame_resources)
        layout_resources.setSpacing(15)

        # CPU
        layout_cpu = QHBoxLayout()
        label_cpu_txt = QLabel(tr("Carga del Procesador (CPU):"))
        label_cpu_txt.setStyleSheet("color: #94a3b8; font-weight: bold; width: 180px;")
        self.pb_cpu = QProgressBar()
        self.pb_cpu.setRange(0, 100)
        self.pb_cpu.setValue(0)
        layout_cpu.addWidget(label_cpu_txt)
        layout_cpu.addWidget(self.pb_cpu)
        layout_resources.addLayout(layout_cpu)

        # RAM
        layout_ram = QHBoxLayout()
        label_ram_txt = QLabel(tr("Memoria RAM en uso:"))
        label_ram_txt.setStyleSheet("color: #94a3b8; font-weight: bold; width: 180px;")
        self.pb_ram = QProgressBar()
        self.pb_ram.setRange(0, 100)
        self.pb_ram.setValue(0)
        layout_ram.addWidget(label_ram_txt)
        layout_ram.addWidget(self.pb_ram)
        layout_resources.addLayout(layout_ram)

        # Disco
        layout_disk = QHBoxLayout()
        label_disk_txt = QLabel(tr("Espacio usado en Disco (/) :"))
        label_disk_txt.setStyleSheet("color: #94a3b8; font-weight: bold; width: 180px;")
        self.pb_disk = QProgressBar()
        self.pb_disk.setRange(0, 100)
        self.pb_disk.setValue(0)
        layout_disk.addWidget(label_disk_txt)
        layout_disk.addWidget(self.pb_disk)
        layout_resources.addLayout(layout_disk)

        layout.addWidget(frame_resources)
        layout.addStretch()

        return vista

    # =========================================================================
    # VISTA 5: ADMINISTRADOR DE PROCESOS (TASK MANAGER)
    # =========================================================================
    def crear_vista_procesos(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        label_titulo = QLabel(tr("Administrador de Procesos Activos"))
        label_titulo.setObjectName("HeaderLabel")
        layout.addWidget(label_titulo)

        label_desc = QLabel(tr("Supervisa el consumo de CPU y memoria de los procesos del sistema y cierra aplicaciones rebeldes."))
        label_desc.setObjectName("LabelNormal")
        layout.addWidget(label_desc)

        # Barra de búsqueda
        self.search_process = QLineEdit()
        self.search_process.setPlaceholderText(tr("🔍 Filtrar procesos por nombre..."))
        self.search_process.textChanged.connect(self.actualizar_procesos_sistema)
        layout.addWidget(self.search_process)

        # Tabla de procesos
        self.tabla_proc = QTableWidget()
        self.tabla_proc.setColumnCount(5)
        self.tabla_proc.setHorizontalHeaderLabels([tr("Nombre"), "PID", "CPU (%)", "RAM (%)", tr("Acción")])
        self.tabla_proc.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabla_proc.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_proc.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_proc.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_proc.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_proc.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_proc.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabla_proc)

        self.label_estado_procesos = QLabel(tr("Cargando lista de procesos..."))
        self.label_estado_procesos.setObjectName("StatusLabel")
        layout.addWidget(self.label_estado_procesos)

        return vista

    # =========================================================================
    # VISTA 6: ADMINISTRADOR DE SERVICIOS DE SISTEMA (SYSTEMD)
    # =========================================================================
    def crear_vista_servicios(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(25, 25, 25, 25)
        layout.setSpacing(15)

        label_titulo = QLabel(tr("Servicios de Sistema (Systemd)"))
        label_titulo.setObjectName("HeaderLabel")
        layout.addWidget(label_titulo)

        label_desc = QLabel(tr("Controla el arranque, detención y reinicio de servicios clave del sistema operativo."))
        label_desc.setObjectName("LabelNormal")
        layout.addWidget(label_desc)

        # Tabla de servicios
        self.tabla_servicios = QTableWidget()
        self.tabla_servicios.setColumnCount(3)
        self.tabla_servicios.setHorizontalHeaderLabels([tr("Servicio"), tr("Estado"), tr("Acciones")])
        self.tabla_servicios.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tabla_servicios.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_servicios.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tabla_servicios.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tabla_servicios.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.tabla_servicios)

        self.label_estado_servicios = QLabel(tr("Cargando estado de servicios..."))
        self.label_estado_servicios.setObjectName("StatusLabel")
        layout.addWidget(self.label_estado_servicios)

        # Consola de Servicios
        self.consola_servicios = QTextEdit()
        self.consola_servicios.setReadOnly(True)
        self.consola_servicios.setFixedHeight(100)
        self.consola_servicios.setPlaceholderText(tr("Logs del administrador de servicios systemd..."))
        layout.addWidget(self.consola_servicios)

        return vista

    # =========================================================================
    # VISTA 7: INFO / ACERCA DE
    # =========================================================================
    def crear_vista_info(self):
        vista = QWidget()
        layout = QVBoxLayout(vista)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(20)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        label_titulo = QLabel("TuxDash")
        label_titulo.setObjectName("HeaderLabel")
        label_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label_titulo)

        label_ver = QLabel(tr("Versión 1.2.1 (Suite de Administración Extendida)"))
        label_ver.setStyleSheet("color: #6366f1; font-weight: bold; font-size: 14px;")
        label_ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label_ver)

        label_desc = QLabel(tr(
            "Esta herramienta proporciona un control gráfico completo sobre sistemas Linux,\n"
            "permitiendo realizar instalaciones de software, gestionar paquetes nativos del sistema,\n"
            "limpiar archivos obsoletos para ahorrar almacenamiento, monitorear el consumo de hardware,\n"
            "administrar procesos en ejecución y controlar servicios del sistema (systemd) en segundo plano.\n\n"
            "Desarrollado en Python con PySide6 y empaquetado nativamente para Linux."
        ))
        label_desc.setStyleSheet("color: #94a3b8; font-size: 13px; line-height: 1.6;")
        label_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label_desc)

        # Tarjeta de Autor / Portafolio
        frame_autor = QFrame()
        frame_autor.setStyleSheet("background-color: #111827; border: 1px solid #1e293b; border-radius: 8px; padding: 20px; min-width: 350px;")
        layout_autor = QVBoxLayout(frame_autor)
        layout_autor.setSpacing(10)
        layout_autor.setAlignment(Qt.AlignmentFlag.AlignCenter)

        label_autor_titulo = QLabel(tr("Desarrollador / Autor"))
        label_autor_titulo.setStyleSheet("color: #a855f7; font-weight: bold; font-size: 14px;")
        label_autor_titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_autor.addWidget(label_autor_titulo)

        label_nombre = QLabel("Christopher Rivera — Servitechnology")
        label_nombre.setStyleSheet("color: #ffffff; font-size: 13px; font-weight: 500;")
        label_nombre.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_autor.addWidget(label_nombre)

        # Sitios webs/enlaces clickables
        label_web = QLabel('<b>Sitio Web / Portafolio:</b> <a href="https://servitechnology.cl" style="color: #38bdf8; text-decoration: none;">https://servitechnology.cl</a>')
        label_web.setStyleSheet("color: #94a3b8; font-size: 12px;")
        label_web.setOpenExternalLinks(True)
        label_web.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_autor.addWidget(label_web)

        label_email = QLabel('<b>Contacto:</b> <a href="mailto:contacto@servitechnology.cl" style="color: #38bdf8; text-decoration: none;">contacto@servitechnology.cl</a>')
        label_email.setStyleSheet("color: #94a3b8; font-size: 12px;")
        label_email.setOpenExternalLinks(True)
        label_email.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout_autor.addWidget(label_email)

        layout.addWidget(frame_autor)
        layout.addStretch()
        return vista

    # =========================================================================
    # ESTILOS QSS GENERALES
    # =========================================================================
    def aplicar_estilos(self):
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0b0f19;
            }
            
            /* ---- SIDEBAR ---- */
            #SidebarFrame {
                background-color: #05070c;
                border-right: 1px solid #1e293b;
                min-width: 190px;
                max-width: 190px;
            }
            #SidebarTitle {
                color: #ffffff;
                font-size: 16px;
                font-weight: bold;
                padding: 10px 0;
            }
            .SidebarButton {
                background-color: transparent;
                color: #94a3b8;
                border: none;
                border-radius: 6px;
                padding: 10px 15px;
                text-align: left;
                font-size: 13px;
                font-weight: 500;
            }
            .SidebarButton:hover {
                background-color: #1e293b;
                color: #ffffff;
            }
            .SidebarButton:checked {
                background-color: #4f46e5;
                color: #ffffff;
                font-weight: bold;
            }
            #SidebarOSLabel {
                color: #475569;
                font-size: 10px;
                font-weight: 600;
                padding-top: 10px;
                border-top: 1px solid #0f172a;
            }

            /* ---- CONTENIDO ---- */
            #HeaderLabel {
                color: #ffffff;
                font-size: 22px;
                font-weight: bold;
            }
            #LabelNormal {
                color: #94a3b8;
                font-size: 13px;
            }
            #StatusLabel {
                color: #38bdf8;
                font-size: 13px;
                font-weight: bold;
            }

            /* ---- CHECKBOXES ---- */
            QCheckBox {
                color: #e2e8f0;
                font-size: 13px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                background-color: #1e293b;
                border: 1px solid #475569;
                border-radius: 4px;
            }
            QCheckBox::indicator:checked {
                background-color: #6366f1;
                border-color: #6366f1;
            }

            /* ---- BARRAS DE PROGRESO ---- */
            QProgressBar {
                background-color: #1e293b;
                border: 1px solid #475569;
                border-radius: 8px;
                text-align: center;
                color: #ffffff;
                font-weight: bold;
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7);
                border-radius: 7px;
            }

            /* ---- INPUTS Y COMBOS ---- */
            QComboBox {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 6px 12px;
                font-size: 13px;
            }
            QComboBox:hover {
                border-color: #6366f1;
            }
            QComboBox QAbstractItemView {
                background-color: #1e293b;
                color: #f8fafc;
                selection-background-color: #4f46e5;
                selection-color: #ffffff;
                border: 1px solid #475569;
            }
            QLineEdit {
                background-color: #1e293b;
                color: #f8fafc;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 7px 12px;
                font-size: 13px;
            }
            QLineEdit:focus {
                border-color: #6366f1;
            }

            /* ---- BOTONES DE ACCIÓN ---- */
            .ActionButton {
                background-color: #1e293b;
                color: #e2e8f0;
                border: 1px solid #475569;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 12px;
                font-weight: bold;
            }
            .ActionButton:hover {
                background-color: #334155;
                border-color: #6366f1;
                color: #ffffff;
            }
            #BtnUpgrade {
                background-color: #1e1b4b;
                border-color: #4f46e5;
                color: #c7d2fe;
            }
            #BtnUpgrade:hover {
                background-color: #312e81;
                color: #ffffff;
            }

            /* ---- TABS ---- */
            QTabBar::tab {
                background-color: #0f172a;
                color: #94a3b8;
                padding: 8px 14px;
                border: 1px solid #1e293b;
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 3px;
                font-size: 12px;
                font-weight: 500;
            }
            QTabBar::tab:selected {
                background-color: #1e293b;
                color: #ffffff;
                border-bottom: 2px solid #6366f1;
            }
            QTabBar::tab:hover {
                background-color: #1e293b;
            }

            /* ---- TABLAS ---- */
            QTableWidget {
                background-color: #020617;
                color: #f8fafc;
                border: 1px solid #1e293b;
                gridline-color: #0f172a;
                border-radius: 8px;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #0f172a;
                color: #94a3b8;
                padding: 8px;
                border: none;
                border-bottom: 1px solid #1e293b;
                font-weight: bold;
            }
            QTableWidget::item {
                border-bottom: 1px solid #0f172a;
            }

            /* ---- CONSOLA ---- */
            QTextEdit {
                background-color: #020617;
                color: #10b981;
                border: 1px solid #1e293b;
                border-radius: 8px;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 12px;
                padding: 8px;
            }
        """)

    # =========================================================================
    # LÓGICA DE CONTROLADORES Y TRABAJADORES
    # =========================================================================
    @Slot(int)
    def cambiar_vista(self, id_vista):
        self.stacked_widget.setCurrentIndex(id_vista)
        # Recargar lista de servicios o procesos al entrar en su pestaña
        if id_vista == 4:
            self.actualizar_procesos_sistema()
        elif id_vista == 5:
            self.actualizar_servicios_sistema()

    # --- ACTUALIZADOR PERIÓDICO TIMER ---
    def actualizar_datos_periodicos(self):
        # 1. Dashboard Monitor (si está visible)
        if self.stacked_widget.currentIndex() == 3:
            self.actualizar_recursos_sistema()
        # 2. Procesos (si está visible)
        elif self.stacked_widget.currentIndex() == 4:
            self.actualizar_procesos_sistema()
        # 3. Servicios (si está visible)
        elif self.stacked_widget.currentIndex() == 5:
            self.actualizar_servicios_sistema()

    # --- MONITOREO DE RECURSOS EN TIEMPO REAL ---
    def actualizar_recursos_sistema(self):
        recursos = obtener_porcentajes_recursos()
        self.pb_cpu.setValue(recursos["cpu"])
        self.pb_ram.setValue(recursos["ram"])
        self.pb_disk.setValue(recursos["disk"])
        
        info_actualizada = obtener_informacion_hardware()
        self.label_hw_uptime.setText(f"<b>Tiempo Encendido:</b> {info_actualizada['uptime']}")

    # --- MONITOREO DE PROCESOS ---
    def actualizar_procesos_sistema(self):
        # Obtener lista real de procesos consumiendo CPU/RAM
        self.procesos_totales = obtener_lista_procesos()
        
        query = self.search_process.text().lower().strip()
        procesos_filtrados = []
        for p in self.procesos_totales:
            if query and query not in p["name"].lower():
                continue
            procesos_filtrados.append(p)
            
        self.tabla_proc.setRowCount(0)
        self.label_estado_procesos.setText(f"Procesos activos listados: {len(procesos_filtrados)}")

        # Mostrar los top 80 procesos por consumo para evitar lag en renderizado
        for p in procesos_filtrados[:80]:
            row = self.tabla_proc.rowCount()
            self.tabla_proc.insertRow(row)

            self.tabla_proc.setItem(row, 0, QTableWidgetItem(p["name"]))
            self.tabla_proc.setItem(row, 1, QTableWidgetItem(str(p["pid"])))
            self.tabla_proc.setItem(row, 2, QTableWidgetItem(f"{p['cpu']}%"))
            self.tabla_proc.setItem(row, 3, QTableWidgetItem(f"{p['mem']}%"))

            # Botón de matar proceso
            btn_kill = QPushButton("☠️ Finalizar")
            btn_kill.setStyleSheet("""
                background-color: #ef4444;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 3px 6px;
                font-size: 11px;
                font-weight: bold;
            """)
            # Binding del PID al botón
            btn_kill.clicked.connect(lambda checked=False, pid=p["pid"], name=p["name"]: self.matar_proceso_seleccionado(pid, name))
            
            container = QWidget()
            layout = QHBoxLayout(container)
            layout.addWidget(btn_kill)
            layout.setContentsMargins(5, 2, 5, 2)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla_proc.setCellWidget(row, 4, container)

    def matar_proceso_seleccionado(self, pid, name):
        confirmar = QMessageBox.question(
            self,
            tr("Finalizar Tarea"),
            f"{tr('¿Estás seguro de que deseas forzar el cierre del proceso')} '{name}' (PID: {pid})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirmar == QMessageBox.StandardButton.No:
            return

        exito, msg = finalizar_proceso(pid)
        if exito:
            self.label_estado_procesos.setText(f"Estado: {msg}")
            # Forzar refresco inmediato de procesos
            self.actualizar_procesos_sistema()
        else:
            QMessageBox.critical(self, tr("Error al finalizar proceso"), msg)

    # --- MONITOREO DE SERVICIOS ---
    def actualizar_servicios_sistema(self):
        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]

        servicios = obtener_estado_servicios(distro_seleccionada)
        
        self.tabla_servicios.setRowCount(0)
        self.label_estado_servicios.setText(f"Servicios comunes monitoreados: {len(servicios)}")

        for s in servicios:
            row = self.tabla_servicios.rowCount()
            self.tabla_servicios.insertRow(row)

            self.tabla_servicios.setItem(row, 0, QTableWidgetItem(s["name"]))
            
            # Badge de Estado
            label_status = QLabel()
            label_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if s["status"] == "Activo":
                label_status.setText("Running")
                label_status.setStyleSheet("background-color: #10b981; color: white; border-radius: 4px; padding: 2px 6px; font-weight: bold; font-size: 10px;")
            else:
                label_status.setText("Stopped")
                label_status.setStyleSheet("background-color: #ef4444; color: white; border-radius: 4px; padding: 2px 6px; font-weight: bold; font-size: 10px;")

            container_status = QWidget()
            layout_status = QHBoxLayout(container_status)
            layout_status.addWidget(label_status)
            layout_status.setContentsMargins(5, 2, 5, 2)
            layout_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla_servicios.setCellWidget(row, 1, container_status)

            # Botones de Acciones del Servicio (Toggle Start/Stop, Reiniciar)
            container_actions = QWidget()
            layout_actions = QHBoxLayout(container_actions)
            layout_actions.setContentsMargins(5, 2, 5, 2)
            layout_actions.setSpacing(5)
            layout_actions.setAlignment(Qt.AlignmentFlag.AlignCenter)

            if s["status"] == "Activo":
                btn_toggle = QPushButton("🛑 Detener")
                btn_toggle.setStyleSheet("background-color: #7f1d1d; color: #fca5a5; border: none; border-radius: 4px; padding: 4px 8px; font-size: 11px; font-weight: bold;")
                btn_toggle.clicked.connect(lambda checked=False, name=s["name"]: self.lanzar_accion_servicio("stop", name))
            else:
                btn_toggle = QPushButton("▶️ Iniciar")
                btn_toggle.setStyleSheet("background-color: #064e3b; color: #6ee7b7; border: none; border-radius: 4px; padding: 4px 8px; font-size: 11px; font-weight: bold;")
                btn_toggle.clicked.connect(lambda checked=False, name=s["name"]: self.lanzar_accion_servicio("start", name))

            btn_restart = QPushButton("🔄 Reiniciar")
            btn_restart.setStyleSheet("background-color: #1e3a8a; color: #93c5fd; border: none; border-radius: 4px; padding: 4px 8px; font-size: 11px; font-weight: bold;")
            btn_restart.clicked.connect(lambda checked=False, name=s["name"]: self.lanzar_accion_servicio("restart", name))

            layout_actions.addWidget(btn_toggle)
            layout_actions.addWidget(btn_restart)
            self.tabla_servicios.setCellWidget(row, 2, container_actions)

    def lanzar_accion_servicio(self, action_type, service_name):
        self.consola_servicios.clear()
        self.consola_servicios.append(f"=== EJECUTANDO [{action_type}] EN SERVICIO: {service_name} ===")
        self.label_estado_servicios.setText(f"Estado: Procesando {action_type}...")
        self.tabla_servicios.setEnabled(False)

        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]

        self.hilo_servicio = ServiceActionWorker(action_type, distro_seleccionada, service_name)
        self.hilo_servicio.log_signal.connect(self.recibir_log_servicios)
        self.hilo_servicio.status_signal.connect(self.actualizar_estado_servicios_log)
        self.hilo_servicio.finished_signal.connect(self.finalizar_accion_servicio)
        self.hilo_servicio.start()

    @Slot(str)
    def recibir_log_servicios(self, log):
        self.consola_servicios.append(log)
        sb = self.consola_servicios.verticalScrollBar()
        sb.setValue(sb.maximum())

    @Slot(str)
    def actualizar_estado_servicios_log(self, estado):
        self.label_estado_servicios.setText(f"Estado: {estado}")

    @Slot(bool, str)
    def finalizar_accion_servicio(self, exito, mensaje):
        self.tabla_servicios.setEnabled(True)
        if exito:
            self.label_estado_servicios.setText("Estado: Servicio operado con éxito.")
            self.consola_servicios.append(f"\n[ÉXITO] {mensaje}")
            self.actualizar_servicios_sistema()
        else:
            self.label_estado_servicios.setText("Estado: La operación de servicio falló.")
            self.consola_servicios.append(f"\n[ERROR] {mensaje}")

    # --- CARGAR PAQUETES ---
    def recargar_lista_paquetes(self):
        if self.hilo_lista and self.hilo_lista.isRunning():
            return
            
        self.progress_bar_gestor.setVisible(True)
        self.label_estado_gestor.setText("Estado: Cargando lista de paquetes...")
        
        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]
        
        self.hilo_lista = PackageListWorker(distro_seleccionada)
        self.hilo_lista.finished_signal.connect(self.mostrar_paquetes)
        self.hilo_lista.error_signal.connect(self.mostrar_error_carga)
        self.hilo_lista.start()

    @Slot(list)
    def mostrar_paquetes(self, paquetes):
        self.progress_bar_gestor.setVisible(False)
        self.paquetes_totales = paquetes
        self.filtrar_paquetes()
        cant_actualizaciones = len([p for p in paquetes if p["upgradable"]])
        self.tab_categorias.setTabText(0, f"📥 Actualizaciones ({cant_actualizaciones})")

    @Slot(str)
    def mostrar_error_carga(self, error):
        self.progress_bar_gestor.setVisible(False)
        self.label_estado_gestor.setText(f"Estado: Error al listar paquetes.")
        self.consola_gestor.append(f"[ERROR DE CARGA] {error}")

    # --- FILTRAR Y BUSCAR ---
    @Slot()
    def filtrar_paquetes(self):
        query = self.search_input.text().lower().strip()
        categoria_idx = self.tab_categorias.currentIndex()
        
        paquetes_filtrados = []
        for pkg in self.paquetes_totales:
            if query and query not in pkg["name"].lower():
                continue
                
            if categoria_idx == 0: 
                if not pkg["upgradable"]:
                    continue
            elif categoria_idx == 1: 
                if pkg["category"] != "Aplicaciones":
                    continue
            elif categoria_idx == 2: 
                if pkg["category"] != "Desarrollo":
                    continue
            elif categoria_idx == 3: 
                if pkg["category"] != "Sistema":
                    continue
            
            paquetes_filtrados.append(pkg)
            
        self.tabla.setRowCount(0)
        
        # Evitar lag y congelamiento limitando a los primeros 120 paquetes.
        # Al buscar o filtrar, el número se reduce drásticamente de forma instantánea.
        limite_filas = 120
        paquetes_a_renderizar = paquetes_filtrados[:limite_filas]
        
        for pkg in paquetes_a_renderizar:
            row = self.tabla.rowCount()
            self.tabla.insertRow(row)
            
            self.tabla.setItem(row, 0, QTableWidgetItem(pkg["name"]))
            self.tabla.setItem(row, 1, QTableWidgetItem(pkg["version"]))
            
            label_badge = QLabel()
            label_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if pkg["upgradable"]:
                label_badge.setText(f"Desactualizado ({pkg['new_version']})")
                label_badge.setStyleSheet("""
                    background-color: #f59e0b; 
                    color: #000000; 
                    border-radius: 4px; 
                    font-size: 10px; 
                    font-weight: bold;
                    padding: 2px 5px;
                """)
            else:
                label_badge.setText("Al día")
                label_badge.setStyleSheet("""
                    background-color: #10b981; 
                    color: #ffffff; 
                    border-radius: 4px; 
                    font-size: 10px; 
                    font-weight: bold;
                    padding: 2px 5px;
                """)
            
            container_badge = QWidget()
            layout_badge = QHBoxLayout(container_badge)
            layout_badge.addWidget(label_badge)
            layout_badge.setContentsMargins(5, 2, 5, 2)
            layout_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tabla.setCellWidget(row, 2, container_badge)
            
            container_acciones = QWidget()
            layout_acciones = QHBoxLayout(container_acciones)
            layout_acciones.setContentsMargins(5, 2, 5, 2)
            layout_acciones.setSpacing(5)
            layout_acciones.setAlignment(Qt.AlignmentFlag.AlignCenter)
            
            if pkg["upgradable"]:
                btn_up = QPushButton("⚡ Actualizar")
                btn_up.setStyleSheet("""
                    background-color: #f59e0b;
                    color: black;
                    border: none;
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-size: 11px;
                    font-weight: bold;
                """)
                btn_up.clicked.connect(lambda checked=False, p=pkg["name"]: self.ejecutar_accion_paquete("upgrade_single", p))
                layout_acciones.addWidget(btn_up)

            btn_del = QPushButton("🗑️ Desinstalar")
            btn_del.setStyleSheet("""
                background-color: #ef4444;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11px;
                font-weight: bold;
            """)
            btn_del.clicked.connect(lambda checked=False, p=pkg["name"]: self.ejecutar_accion_paquete("uninstall", p))
            layout_acciones.addWidget(btn_del)
            
            self.tabla.setCellWidget(row, 3, container_acciones)

        cant_actualizaciones = len([p for p in self.paquetes_totales if p["upgradable"]])
        if len(paquetes_filtrados) > limite_filas:
            self.label_estado_gestor.setText(
                f"Estado: Mostrando primeros {limite_filas} de {len(paquetes_filtrados)} paquetes (escribe para filtrar). "
                f"{cant_actualizaciones} desactualizados."
            )
        else:
            self.label_estado_gestor.setText(
                f"Estado: Listo. {len(paquetes_filtrados)} paquetes mostrados. "
                f"{cant_actualizaciones} desactualizados."
            )

    # --- EJECUTAR ACCIÓN SOBRE PAQUETE INDIVIDUAL ---
    def ejecutar_accion_paquete(self, action_type, pkg_name):
        if action_type == "uninstall":
            confirmar = QMessageBox.question(
                self, 
                tr("Confirmar Desinstalación"),
                f"{tr('¿Estás seguro de que deseas desinstalar el paquete')} '{pkg_name}'?\n"
                f"{tr('Esta acción podría requerir privilegios de administrador.')}",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if confirmar == QMessageBox.StandardButton.No:
                return

        self.desactivar_controles_gestor()
        self.consola_gestor.clear()
        self.consola_gestor.append(f"=== INICIANDO ACCIÓN [{action_type}] PARA: {pkg_name} ===")
        
        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]
        
        self.hilo_accion = PackageActionWorker(action_type, distro_seleccionada, pkg_name)
        self.hilo_accion.log_signal.connect(self.recibir_log_gestor)
        self.hilo_accion.status_signal.connect(self.actualizar_estado_gestor)
        self.hilo_accion.finished_signal.connect(self.finalizar_accion_gestor)
        self.hilo_accion.start()

    # --- EJECUTAR ACCIÓN GLOBAL DE SISTEMA ---
    def ejecutar_accion_sistema(self, action_type):
        self.desactivar_controles_gestor()
        self.consola_gestor.clear()
        self.consola_gestor.append(f"=== INICIANDO ACCIÓN SISTEMA [{action_type}] ===")
        
        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]
        
        self.hilo_accion = PackageActionWorker(action_type, distro_seleccionada)
        self.hilo_accion.log_signal.connect(self.recibir_log_gestor)
        self.hilo_accion.status_signal.connect(self.actualizar_estado_gestor)
        self.hilo_accion.finished_signal.connect(self.finalizar_accion_gestor)
        self.hilo_accion.start()

    @Slot(str)
    def recibir_log_gestor(self, log):
        self.consola_gestor.append(log)
        sb = self.consola_gestor.verticalScrollBar()
        sb.setValue(sb.maximum())

    @Slot(str)
    def actualizar_estado_gestor(self, estado):
        self.label_estado_gestor.setText(f"Estado: {estado}")

    @Slot(bool, str)
    def finalizar_accion_gestor(self, exito, mensaje):
        self.activar_controles_gestor()
        if exito:
            self.label_estado_gestor.setText("Estado: Operación completada con éxito.")
            self.consola_gestor.append(f"\n[ÉXITO] {mensaje}")
            self.recargar_lista_paquetes()
        else:
            self.label_estado_gestor.setText("Estado: La operación falló.")
            self.consola_gestor.append(f"\n[ERROR] {mensaje}")

    def desactivar_controles_gestor(self):
        self.btn_sys_update.setEnabled(False)
        self.btn_sys_upgrade.setEnabled(False)
        self.btn_dist_upgrade.setEnabled(False)
        self.btn_recargar.setEnabled(False)
        self.tabla.setEnabled(False)

    def activar_controles_gestor(self):
        self.btn_sys_update.setEnabled(True)
        self.btn_sys_upgrade.setEnabled(True)
        self.btn_dist_upgrade.setEnabled(True)
        self.btn_recargar.setEnabled(True)
        self.tabla.setEnabled(True)

    # --- INSTALAR TAR.GZ ---
    @Slot(str)
    def iniciar_instalacion_tar(self, ruta_archivo):
        if self.hilo_instalacion and self.hilo_instalacion.isRunning():
            self.consola_tar.append(">>> Ya hay una instalación activa. Espera a que finalice.")
            return

        nombre_archivo = os.path.basename(ruta_archivo)
        self.label_estado_tar.setText(f"Estado: Instalando {nombre_archivo}...")
        self.consola_tar.clear()
        self.consola_tar.append(f"=== INICIANDO INSTALACIÓN DE: {nombre_archivo} ===")
        
        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]

        self.hilo_instalacion = InstallWorker(ruta_archivo, distro_seleccionada)
        self.hilo_instalacion.log_signal.connect(self.recibir_log_tar)
        self.hilo_instalacion.status_signal.connect(self.actualizar_estado_tar)
        self.hilo_instalacion.finished_signal.connect(self.finalizar_instalacion_tar)
        self.hilo_instalacion.start()

    @Slot(str)
    def recibir_log_tar(self, mensaje):
        self.consola_tar.append(mensaje)
        sb = self.consola_tar.verticalScrollBar()
        sb.setValue(sb.maximum())

    @Slot(str)
    def actualizar_estado_tar(self, estado):
        self.label_estado_tar.setText(f"Estado: {estado}")

    @Slot(bool, str)
    def finalizar_instalacion_tar(self, exito, mensaje):
        if exito:
            self.label_estado_tar.setText("Estado: ¡Instalación finalizada!")
            self.consola_tar.append(f"\n[ÉXITO] {mensaje}")
            self.recargar_lista_paquetes()
        else:
            self.label_estado_tar.setText("Estado: Error al instalar")
            self.consola_tar.append(f"\n[ERROR] {mensaje}")

    # =========================================================================
    # LÓGICA DE LIMPIADOR DEL SISTEMA (CLEANER)
    # =========================================================================
    def analizar_sistema(self):
        if self.hilo_limpieza and self.hilo_limpieza.isRunning():
            return

        self.btn_analizar.setEnabled(False)
        self.btn_limpiar.setEnabled(False)
        self.consola_limpieza.clear()
        self.consola_limpieza.append("Iniciando análisis de almacenamiento...")

        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]

        opciones = {
            "cache": self.cb_cache.isChecked(),
            "orphans": self.cb_orphans.isChecked(),
            "logs": self.cb_logs.isChecked(),
            "user_cache": self.cb_user_cache.isChecked()
        }

        self.hilo_limpieza = SystemCleanerWorker("analyze", distro_seleccionada, opciones)
        self.hilo_limpieza.log_signal.connect(self.recibir_log_cleaner)
        self.hilo_limpieza.finished_signal.connect(self.finalizar_analisis_cleaner)
        self.hilo_limpieza.start()

    def limpiar_sistema(self):
        confirmar = QMessageBox.question(
            self,
            tr("Confirmar Limpieza"),
            tr("¿Estás seguro de que deseas purgar los archivos seleccionados?\nEsto liberará espacio en disco de forma permanente."),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if confirmar == QMessageBox.StandardButton.No:
            return

        self.btn_analizar.setEnabled(False)
        self.btn_limpiar.setEnabled(False)
        self.consola_limpieza.clear()
        self.consola_limpieza.append("=== INICIANDO PURGA DE ARCHIVOS BASURA ===")

        index_distro = self.combobox_distro.currentIndex()
        distros_id_map = ["ubuntu", "fedora", "arch", "generic"]
        distro_seleccionada = distros_id_map[index_distro]

        opciones = {
            "cache": self.cb_cache.isChecked(),
            "orphans": self.cb_orphans.isChecked(),
            "logs": self.cb_logs.isChecked(),
            "user_cache": self.cb_user_cache.isChecked()
        }

        self.hilo_limpieza = SystemCleanerWorker("clean", distro_seleccionada, opciones)
        self.hilo_limpieza.log_signal.connect(self.recibir_log_cleaner)
        self.hilo_limpieza.finished_signal.connect(self.finalizar_limpieza_cleaner)
        self.hilo_limpieza.start()

    @Slot(str)
    def recibir_log_cleaner(self, log):
        self.consola_limpieza.append(log)
        sb = self.consola_limpieza.verticalScrollBar()
        sb.setValue(sb.maximum())

    @Slot(bool, dict)
    def finalizar_analisis_cleaner(self, exito, resultados):
        self.btn_analizar.setEnabled(True)
        if exito and resultados:
            self.label_res_cache.setText(f"• {tr('Caché de descargas')}: {resultados['cache']}")
            self.label_res_orphans.setText(f"• {tr('Paquetes huérfanos')}: {resultados['orphans']}")
            self.label_res_logs.setText(f"• {tr('Registros de logs')}: {resultados['logs']}")
            self.label_res_user_cache.setText(f"• {tr('Caché del usuario')}: {resultados.get('user_cache', '0 MB')}")
            self.label_res_total.setText(f"{tr('Espacio estimado recuperable: 0 MB').replace('0 MB', resultados['total'])}")
            self.btn_limpiar.setEnabled(True)
        else:
            self.consola_limpieza.append("[ERROR] El análisis falló.")

    @Slot(bool, dict)
    def finalizar_limpieza_cleaner(self, exito, resultados):
        self.btn_analizar.setEnabled(True)
        self.btn_limpiar.setEnabled(False)
        if exito:
            self.label_res_cache.setText(f"• {tr('Caché de descargas')}: 0 MB")
            self.label_res_orphans.setText(f"• {tr('Paquetes huérfanos')}: 0 paquetes (0 MB)")
            self.label_res_logs.setText(f"• {tr('Registros de logs')}: 0 MB")
            self.label_res_user_cache.setText(f"• {tr('Caché del usuario')}: 0 MB")
            self.label_res_total.setText(f"{tr('Espacio estimado recuperable: 0 MB')}")
            QMessageBox.information(self, tr("Limpieza Completada"), tr("Se han purgado con éxito todos los archivos temporales."))
        else:
            self.consola_limpieza.append("[ERROR] La limpieza falló.")

    def closeEvent(self, event):
        if hasattr(self, "timer_monitoreo") and self.timer_monitoreo.isActive():
            self.timer_monitoreo.stop()
        for worker in [self.hilo_instalacion, self.hilo_lista, self.hilo_accion, self.hilo_limpieza, self.hilo_servicio]:
            if worker and worker.isRunning():
                worker.quit()
                if not worker.wait(1500):
                    worker.terminate()
                    worker.wait(500)
        event.accept()


def main():
    app = QApplication(sys.argv)
    ventana = VentanaPrincipal()
    ventana.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
