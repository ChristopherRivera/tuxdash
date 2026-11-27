# PKGBUILD para compilar e instalar tuxdash localmente en Arch Linux / CachyOS
# Mantenido para Linux Control Software Suite

pkgname=tuxdash
pkgver=1.2.1
pkgrel=1
pkgdesc="Suite de control, optimización, mantenimiento e instalación de paquetes para Linux"
arch=('any')
url="https://github.com/ChristopherRivera/tuxdash"
license=('MIT')
depends=('python' 'pyside6' 'python-psutil' 'python-distro' 'tar' 'gzip')
source=('tuxdash-wrapper'
        'main.py'
        'installer.py'
        'locale_helper.py'
        'tuxdash.desktop')
sha256sums=('SKIP'
            'SKIP'
            'SKIP'
            'SKIP'
            'SKIP')

package() {
  # Crear los directorios de destino en el sistema
  install -d "${pkgdir}/usr/bin"
  install -d "${pkgdir}/usr/share/tuxdash"
  install -d "${pkgdir}/usr/share/applications"

  # Instalar el wrapper en binario del sistema
  install -m755 "${srcdir}/tuxdash-wrapper" "${pkgdir}/usr/bin/tuxdash"

  # Instalar los archivos de código fuente
  install -m644 "${srcdir}/main.py" "${pkgdir}/usr/share/tuxdash/main.py"
  install -m644 "${srcdir}/installer.py" "${pkgdir}/usr/share/tuxdash/installer.py"
  install -m644 "${srcdir}/locale_helper.py" "${pkgdir}/usr/share/tuxdash/locale_helper.py"

  # Instalar el acceso directo de escritorio
  install -m644 "${srcdir}/tuxdash.desktop" "${pkgdir}/usr/share/applications/tuxdash.desktop"
}
