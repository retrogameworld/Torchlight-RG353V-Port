#!/bin/bash
# Builds an aarch64 cross toolchain (GCC 14, glibc 2.30, Linux 4.19 headers) with crosstool-ng,
# so binaries run on ArkOS (Ubuntu 19.10, glibc 2.30). Run inside WSL Debian as root.
# Result: /opt/x-tools/aarch64-unknown-linux-gnu/bin/aarch64-unknown-linux-gnu-g++
set -euo pipefail

id builder >/dev/null 2>&1 || useradd -m -s /bin/bash builder
mkdir -p /opt/x-tools && chown builder:builder /opt/x-tools

sudo_b() { runuser -u builder -- bash -lc "$*"; }

sudo_b '
set -euo pipefail
cd ~
if [ ! -x ~/ct-ng-inst/bin/ct-ng ]; then
  rm -rf crosstool-ng
  git clone --quiet https://github.com/crosstool-ng/crosstool-ng.git
  cd crosstool-ng
  tag=$(git tag -l "crosstool-ng-1.*" | sort -V | tail -1)
  echo "crosstool-ng tag: $tag"
  git checkout --quiet "$tag"
  ./bootstrap >/dev/null
  ./configure --prefix=$HOME/ct-ng-inst >/dev/null
  make -j"$(nproc)" >/dev/null
  make install >/dev/null
fi
mkdir -p ~/tc && cd ~/tc
export PATH=$HOME/ct-ng-inst/bin:$PATH
ct-ng aarch64-unknown-linux-gnu >/dev/null
sed -i -E "/^CT_(GLIBC|GCC|LINUX)_V_/d; /^# CT_(GLIBC|GCC|LINUX)_V_/d; /^CT_PREFIX_DIR=/d; /^CT_LOG_PROGRESS_BAR/d; /^CT_LOCAL_TARBALLS_DIR=/d" .config
cat >> .config <<EOF
CT_GLIBC_V_2_30=y
CT_GCC_V_14=y
CT_LINUX_V_4_19=y
CT_PREFIX_DIR="/opt/x-tools/\${CT_TARGET}"
# CT_LOG_PROGRESS_BAR is not set
CT_LOCAL_TARBALLS_DIR="\${HOME}/src"
EOF
ct-ng olddefconfig >/dev/null
grep -E "^CT_(GLIBC_VERSION|GCC_VERSION|LINUX_VERSION|PREFIX_DIR|CC_LANG_CXX)=" .config
ct-ng build.$(nproc)
'
/opt/x-tools/aarch64-unknown-linux-gnu/bin/aarch64-unknown-linux-gnu-g++ --version | head -1
echo TOOLCHAIN_DONE
