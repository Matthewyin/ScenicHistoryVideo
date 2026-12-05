#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
: "${PYTHON:=.venv-desktop/bin/python}"
mkdir -p build/native
clang -dynamiclib -fobjc-arc -O2 -mmacosx-version-min=13.0 desktop/MacDesktop.m -framework AppKit -framework ScreenCaptureKit -framework ApplicationServices -framework CoreVideo -framework CoreMedia -o build/native/libTownscroll.dylib
"$PYTHON" -m PyInstaller --add-binary "$PWD/build/native/libTownscroll.dylib:." --icon "$PWD/desktop/assets/Townscroll.icns" --add-data "$PWD/desktop/assets/mark.png:." --add-data "$PWD/desktop/assets/connect.png:." --add-data "$PWD/desktop/assets/share.png:." --noconfirm --windowed --name Townscroll --osx-bundle-identifier app.townscroll.desktop --paths src --workpath build/desktop --specpath build/spec desktop/launch.py
ditto -c -k --keepParent dist/Townscroll.app dist/Townscroll-macOS.zip
