#!/bin/sh
# 웹앱(저장소 루트)을 안드로이드 앱 assets/www 로 복사합니다.
# index.html 을 고친 뒤 이 스크립트를 실행하고 커밋하면 APK 오프라인 화면도 함께 갱신됩니다.
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$ROOT/android/app/src/main/assets/www"
rm -rf "$DEST"
mkdir -p "$DEST/icons" "$DEST/samples"
cp "$ROOT/index.html" "$ROOT/manifest.json" "$ROOT/sw.js" "$ROOT/favicon.svg" "$DEST/"
cp "$ROOT"/icons/*.png "$DEST/icons/"
cp "$ROOT"/samples/*.jpg "$DEST/samples/"
echo "synced -> $DEST"
