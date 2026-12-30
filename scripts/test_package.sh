#!/usr/bin/env bash
# Install a .deb or .rpm, check that sot runs, then remove it again.
#
# Changes the system it runs on, so run it as root in a throwaway container:
#   docker run --rm -v "$PWD:/sot:ro" debian:12-slim \
#     /sot/scripts/test_package.sh /sot/dist/sot-v7.0.0-arm64.deb
set -euo pipefail

PACKAGE=$1

# Without any repositories, so a dependency the distro is missing fails the
# install. rpm 6 (Fedora) refuses unsigned packages, dnf takes local ones.
case "$PACKAGE" in
  *.deb) MANAGER=deb; dpkg -i "$PACKAGE" ;;
  *.rpm) MANAGER=rpm; dnf -y install --disablerepo='*' "$PACKAGE" ;;
  *) echo "❌ Not a .deb or .rpm: $PACKAGE" >&2; exit 1 ;;
esac

# The version in the file name is the one that has to run.
VERSION=$(basename "$PACKAGE" | sed 's/^sot-v\(.*\)-[^-]*$/\1/')
OUTPUT=$(sot --version)
echo "$OUTPUT"
if ! grep -qF "$VERSION" <<<"$OUTPUT"; then
  echo "❌ Expected version $VERSION" >&2
  exit 1
fi
sot info >/dev/null
sot disk --list >/dev/null
sot --json | /opt/sot/bin/python -m json.tool >/dev/null

# `sot update` picks the package to download from this.
FOUND=$(/opt/sot/bin/python -c \
  'from sot.update.install import detect_install; print(detect_install().manager)')
if [ "$FOUND" != "$MANAGER" ]; then
  echo "❌ Installed from a $MANAGER, detected as $FOUND" >&2
  exit 1
fi

case "$MANAGER" in
  deb) dpkg -r sot ;;
  rpm) rpm -e sot ;;
esac
for LEFT in /opt/sot /usr/bin/sot; do
  if [ -e "$LEFT" ] || [ -L "$LEFT" ]; then
    echo "❌ Removing the package left $LEFT" >&2
    exit 1
  fi
done

# shellcheck source=/dev/null
echo "✅ $(basename "$PACKAGE") works on $(. /etc/os-release && echo "$PRETTY_NAME")"
