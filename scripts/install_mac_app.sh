#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="Portfolio Engine"
TARGET_DIR="${1:-$HOME/Desktop}"
APP_BUNDLE="${TARGET_DIR}/${APP_NAME}.app"
CONTENTS="${APP_BUNDLE}/Contents"
MACOS_DIR="${CONTENTS}/MacOS"
RES_DIR="${CONTENTS}/Resources"

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

echo "Installing ${APP_BUNDLE} pointing to ${REPO_DIR}..."
rm -rf "${APP_BUNDLE}"
mkdir -p "${MACOS_DIR}" "${RES_DIR}"

# 1. Generate a crisp macOS .icns icon using CoreGraphics (via pyobjc already installed) + iconutil
ICONSET="$(mktemp -d)/AppIcon.iconset"
mkdir -p "${ICONSET}"
(
  cd "${REPO_DIR}"
  uv run --locked python - "${ICONSET}" <<'PY'
import sys
from pathlib import Path
import Quartz

out_dir = Path(sys.argv[1])
sizes = [16, 32, 64, 128, 256, 512, 1024]

def render(px: int, path: Path) -> None:
    cs = Quartz.CGColorSpaceCreateDeviceRGB()
    ctx = Quartz.CGBitmapContextCreate(
        None, px, px, 8, px * 4, cs, Quartz.kCGImageAlphaPremultipliedLast
    )
    # Rounded dark emerald-slate background
    r = px * 0.22
    rect = Quartz.CGRectMake(0, 0, px, px)
    bg_path = Quartz.CGPathCreateWithRoundedRect(rect, r, r, None)
    Quartz.CGContextAddPath(ctx, bg_path)
    Quartz.CGContextClip(ctx)
    Quartz.CGContextSetRGBFillColor(ctx, 0.043, 0.071, 0.125, 1.0)
    Quartz.CGContextFillRect(ctx, rect)

    # Subtle inner border
    inset = max(1.0, px * 0.03)
    border = Quartz.CGPathCreateWithRoundedRect(
        Quartz.CGRectMake(inset, inset, px - 2 * inset, px - 2 * inset),
        r * 0.85,
        r * 0.85,
        None,
    )
    Quartz.CGContextAddPath(ctx, border)
    Quartz.CGContextSetRGBStrokeColor(ctx, 0.086, 0.639, 0.290, 0.45)
    Quartz.CGContextSetLineWidth(ctx, max(1.0, px * 0.025))
    Quartz.CGContextStrokePath(ctx)

    # Rising portfolio line (emerald -> cyan)
    pts = [(0.16, 0.30), (0.34, 0.44), (0.50, 0.36), (0.68, 0.64), (0.84, 0.74)]
    Quartz.CGContextSetRGBStrokeColor(ctx, 0.22, 0.74, 0.97, 1.0)
    Quartz.CGContextSetLineWidth(ctx, max(1.5, px * 0.075))
    Quartz.CGContextSetLineCap(ctx, Quartz.kCGLineCapRound)
    Quartz.CGContextSetLineJoin(ctx, Quartz.kCGLineJoinRound)
    Quartz.CGContextMoveToPoint(ctx, pts[0][0] * px, pts[0][1] * px)
    for x, y in pts[1:]:
        Quartz.CGContextAddLineToPoint(ctx, x * px, y * px)
    Quartz.CGContextStrokePath(ctx)

    # Accent dot at peak
    dot_r = max(1.5, px * 0.065)
    Quartz.CGContextSetRGBFillColor(ctx, 0.13, 0.83, 0.56, 1.0)
    Quartz.CGContextFillEllipseInRect(
        ctx, Quartz.CGRectMake(0.84 * px - dot_r, 0.74 * px - dot_r, 2 * dot_r, 2 * dot_r)
    )

    img = Quartz.CGBitmapContextCreateImage(ctx)
    url = Quartz.CFURLCreateWithFileSystemPath(
        None, str(path), Quartz.kCFURLPOSIXPathStyle, False
    )
    dest = Quartz.CGImageDestinationCreateWithURL(url, "public.png", 1, None)
    Quartz.CGImageDestinationAddImage(dest, img, None)
    Quartz.CGImageDestinationFinalize(dest)

for s in sizes:
    if s <= 512:
        render(s, out_dir / f"icon_{s}x{s}.png")
    if s >= 32:
        half = s // 2
        render(s, out_dir / f"icon_{half}x{half}@2x.png")
PY
)
iconutil -c icns "${ICONSET}" -o "${RES_DIR}/AppIcon.icns"
rm -rf "$(dirname "${ICONSET}")"

# 2. Write Info.plist
cat > "${CONTENTS}/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleDisplayName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleIdentifier</key>
  <string>local.portfolio-engine.desktop</string>
  <key>CFBundleVersion</key>
  <string>2.1.0</string>
  <key>CFBundleShortVersionString</key>
  <string>2.1.0</string>
  <key>CFBundleExecutable</key>
  <string>PortfolioEngine</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>NSHighResolutionCapable</key>
  <true/>
</dict>
</plist>
EOF

# 3. Write resilient launcher script
cat > "${MACOS_DIR}/PortfolioEngine" <<EOF
#!/usr/bin/env bash
set -euo pipefail

export PATH="\$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:\$PATH"
REPO_DIR="${REPO_DIR}"
LOG_DIR="\$HOME/.portfolio_engine"
LOG_FILE="\$LOG_DIR/desktop.log"
mkdir -p "\$LOG_DIR"

fail() {
  /usr/bin/osascript -e "display alert \"Portfolio Engine\" message \"\$1\n\nDétails : \$LOG_FILE\" as critical" >/dev/null 2>&1 || true
  exit 1
}

cd "\$REPO_DIR" || fail "Dépôt introuvable : \$REPO_DIR"

# Auto-build frontend if dist is missing or older than frontend/src
DIST_INDEX="\$REPO_DIR/frontend/dist/index.html"
NEEDS_BUILD=0
if [ ! -f "\$DIST_INDEX" ]; then
  NEEDS_BUILD=1
elif [ -n "\$(find "\$REPO_DIR/frontend/src" -type f -newer "\$DIST_INDEX" -print -quit 2>/dev/null)" ]; then
  NEEDS_BUILD=1
fi

if [ "\$NEEDS_BUILD" -eq 1 ]; then
  echo "[\$(date -Iseconds)] Building frontend dist..." >> "\$LOG_FILE"
  (cd "\$REPO_DIR/frontend" && npm run build) >> "\$LOG_FILE" 2>&1 || fail "Échec du build frontend."
fi

echo "[\$(date -Iseconds)] Launching Portfolio Engine desktop..." >> "\$LOG_FILE"
exec uv run --locked pe-desktop >> "\$LOG_FILE" 2>&1
EOF

chmod +x "${MACOS_DIR}/PortfolioEngine"
touch "${APP_BUNDLE}"
echo "Done! ${APP_BUNDLE} is ready."
