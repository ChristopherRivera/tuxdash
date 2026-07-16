# TuxDash 🐧💼

A powerful, universal graphical user interface (GUI) application written in **Python** and **PySide6** (Qt) designed to simplify administration, cleanup, monitoring, and maintenance of Linux-based operating systems.

This control center is particularly friendly for beginners and is natively compatible with distributions based on **Debian/Ubuntu** (such as **Linux Mint**, **Pop!_OS**), **Fedora/RHEL**, and **Arch Linux** (including derivatives like **CachyOS**, **EndeavourOS**).

---

## 🚀 Key Features

* **📥 Assisted `.tar.gz` Package Installer:** Forget about the terminal when installing tarballs. Drag and drop a `.tar.gz` archive, and the application will automatically detect if it contains installation scripts (`install.sh`), Makefiles (`configure`/`make`), Python packages (`setup.py`), or Arch Linux recipes (`PKGBUILD`) to compile and install them asynchronously.
* **📦 Native Package Manager:** Search, update, and uninstall system packages. Includes category filters (*Updates*, *Applications*, *Development*, and *System*) and global update tools (`apt update`/`upgrade`, `pacman -Syu`, etc.).
* **🧹 System Cleaner:** Safely scan and clean unnecessary disk files, such as package manager download caches, unused orphan packages, and old systemd journal logs.
* **📊 Real-Time Resource Monitor:** A graphical dashboard with dynamic statistics for **CPU**, **RAM**, and **Storage** usage, along with hardware details (processor, cores, uptime, and kernel version).
* **☠️ Active Process Manager (Task Manager):** An interactive list of running processes ordered by memory usage. Includes a search filter and a secure task termination (Kill) feature (utilizing graphical privilege elevation when access is denied).
* **⚙️ Systemd Service Control:** Monitor the active/inactive status of key background system services (e.g. `docker`, `ssh`, `bluetooth`, `NetworkManager`) with quick buttons to start, stop, or restart.

---

## 🛠️ Requirements & Installation

### Option 1: Native Installation from your Distribution's Repositories (Recommended)

Since the application interacts with system hardware and graphical libraries, you can install the dependencies natively via your distribution's terminal:

* **On CachyOS / Arch Linux / Manjaro:**
  ```bash
  sudo pacman -S python pyside6 python-psutil python-distro
  ```
* **On Ubuntu / Debian / Linux Mint / Pop!_OS:**
  *(Note: Since PySide6 is often missing or split in LTS repositories like Ubuntu 24.04, it is highly recommended to use **Option 2** with a virtual environment. On newer versions like Ubuntu 24.10+, you can try):*
  ```bash
  sudo apt install python3 python3-pyside6.qtwidgets python3-psutil python3-distro
  ```
* **On Fedora:**
  ```bash
  sudo dnf install python3 python3-pyside6 python3-psutil python3-distro
  ```

Once dependencies are installed, simply run the application:
```bash
python3 main.py
```

### Option 2: Isolated Virtual Environment (venv)

If you prefer testing or developing without modifying your system's global Python packages:

1. Create and activate a Python virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Install the dependencies listed in `requirements.txt`:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the application:
   ```bash
   python main.py
   ```

---

## 📦 Packaging for Distribution (.deb / .rpm / .pkg.tar.zst)

This application is preconfigured to be packaged into native installation formats using **`nfpm`** and **`makepkg`**. The resulting packages automatically manage the installation of Python and all required dependencies.

### Automated Packaging and Security Signatures

A Bash script `build-packages.sh` is provided to verify code syntax, build all distribution packages, and generate SHA256 verification sums automatically.

1. Ensure you have `nfpm` installed (and `makepkg` if you are on Arch/CachyOS).
2. Execute the build script:
   ```bash
   ./build-packages.sh
   ```
3. This will generate in the root directory:
   * **`tuxdash.deb`**: Package for Debian/Ubuntu/Mint/Pop!_OS.
   * **`tuxdash.rpm`**: Package for Fedora/RHEL/CentOS.
   * **`tuxdash-*.pkg.tar.zst`** (only on Arch/CachyOS): Native package for Arch.
   * **`sha256sums.txt`**: Cryptographic SHA256 verification sums to attach to GitHub Releases.

### Installing Local Packages

* **On CachyOS / Arch Linux (Natively):**
  ```bash
  sudo pacman -U tuxdash-*.pkg.tar.zst
  ```
* **On Ubuntu / Debian / Linux Mint:**
  ```bash
  sudo dpkg -i tuxdash.deb
  ```
* **On Fedora:**
  ```bash
  sudo dnf install ./tuxdash.rpm
  ```

The installer will place system files in standard directories:
* Main binary wrapper: `/usr/bin/tuxdash`
* Support source code: `/usr/share/tuxdash/`
* Desktop shortcut: `/usr/share/applications/tuxdash.desktop`

---

## 🔑 Security and Privilege Management

The application adheres to Linux security standards. Instead of running the entire application as `root` (which is a dangerous practice for GUI applications), it runs in user space.

When an administrative task is executed (such as uninstalling a package, cleaning system files, or managing services), the application invokes commands via **`pkexec`** (PolicyKit). This safely triggers your distribution's default graphical authentication dialog to enter your administrator password.
