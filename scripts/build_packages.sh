#!/usr/bin/env bash
# Build the .deb and .rpm for the architecture this runs on, into dist/.
#
# /opt/sot is a virtualenv with its own Python under /opt/sot/python, so the
# packages need nothing from the distro but glibc. Virtualenvs hold absolute
# paths, so it's built in place: /opt/sot must be empty and writable.
#
# Needs uv, fpm and rpmbuild. Usage: scripts/build_packages.sh
set -euo pipefail

cd "$(dirname "$0")/.."

PYTHON_VERSION=3.12
PREFIX=/opt/sot
# What uv's Python and the manylinux2014 wheels are built against.
GLIBC=2.17

VERSION=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/sot/__about__.py)
RPM_ARCH=$(uname -m)
case "$RPM_ARCH" in
  x86_64) DEB_ARCH=amd64 ;;
  aarch64) DEB_ARCH=arm64 ;;
  *) echo "❌ No packages for $RPM_ARCH" >&2; exit 1 ;;
esac

if [ -n "$(ls -A "$PREFIX" 2>/dev/null)" ]; then
  echo "❌ $PREFIX isn't empty" >&2
  exit 1
fi

STAGE=$(mktemp -d)
trap 'rm -rf "$STAGE"' EXIT

uv run --locked python scripts/build_manpage.py
uv build --wheel --out-dir "$STAGE/wheel"

uv python install "$PYTHON_VERSION" --install-dir "$PREFIX/python" --no-bin
PYTHON=$(echo "$PREFIX"/python/cpython-"$PYTHON_VERSION".*/bin/python"$PYTHON_VERSION")
"$PYTHON" -m venv --without-pip "$PREFIX"
uv pip install --python "$PREFIX/bin/python" --link-mode copy "$STAGE"/wheel/*.whl

# Ship the bytecode, or running sot as root leaves files the package doesn't own.
# Hash-based, since packaging can change the timestamps.
"$PREFIX/bin/python" -m compileall -q -j 0 --invalidation-mode unchecked-hash \
  "$PREFIX/lib" "$PREFIX/python"

mkdir -p "$STAGE/root/opt" "$STAGE/root/usr/bin" "$STAGE/root/usr/share/man/man1"
cp -a "$PREFIX" "$STAGE/root/opt/"
ln -s "$PREFIX/bin/sot" "$STAGE/root/usr/bin/sot"
cp man/sot.1 "$STAGE/root/usr/share/man/man1/"

package() {
  fpm -s dir -n sot -v "$VERSION" \
    --description "Command-line System Observation Tool" \
    --url "https://github.com/anistark/sot" \
    --license "MIT" \
    --maintainer "Kumar Anirudha <sot@anirudha.dev>" \
    -C "$STAGE/root" \
    "$@" opt usr
}

# `sot update` downloads these by name, see _package_name in sot/update/install.py.
mkdir -p dist
package -t deb -a "$DEB_ARCH" --depends "libc6 >= $GLIBC" \
  -p "dist/sot-v$VERSION-$DEB_ARCH.deb"
package -t rpm -a "$RPM_ARCH" --depends "glibc >= $GLIBC" --directories "$PREFIX" \
  -p "dist/sot-v$VERSION-$RPM_ARCH.rpm"
