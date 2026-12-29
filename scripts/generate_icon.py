#!/usr/bin/env python3
"""Generate crisp Retina macOS AppIcon.icns and favicon using native macOS Quartz/Cocoa."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import Cocoa
import Quartz


def render_icon_png(out_path: Path, size: int = 1024) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cs = Quartz.CGColorSpaceCreateDeviceRGB()
    ctx = Quartz.CGBitmapContextCreate(
        None,
        size,
        size,
        8,
        size * 4,
        cs,
        Quartz.kCGImageAlphaPremultipliedLast,
    )
    Quartz.CGContextSetAllowsAntialiasing(ctx, True)
    Quartz.CGContextSetShouldAntialias(ctx, True)

    s = float(size)
    margin = s * 0.08
    rect = Quartz.CGRectMake(margin, margin, s - 2 * margin, s - 2 * margin)
    radius = s * 0.21

    # Rounded macOS squircle clipping path
    path = Quartz.CGPathCreateWithRoundedRect(rect, radius, radius, None)
    Quartz.CGContextSaveGState(ctx)
    Quartz.CGContextAddPath(ctx, path)
    Quartz.CGContextClip(ctx)

    # Background obsidian vertical gradient
    bg_grad = Quartz.CGGradientCreateWithColors(
        cs,
        [
            Quartz.CGColorCreateGenericRGB(0.06, 0.06, 0.09, 1.0),
            Quartz.CGColorCreateGenericRGB(0.11, 0.11, 0.16, 1.0),
        ],
        [0.0, 1.0],
    )
    Quartz.CGContextDrawLinearGradient(
        ctx, bg_grad, (0, 0), (0, s), 0
    )

    # Subtle warm amber radial studio spotlight behind mic
    glow_grad = Quartz.CGGradientCreateWithColors(
        cs,
        [
            Quartz.CGColorCreateGenericRGB(0.96, 0.62, 0.05, 0.34),
            Quartz.CGColorCreateGenericRGB(0.02, 0.71, 0.83, 0.10),
            Quartz.CGColorCreateGenericRGB(0.05, 0.05, 0.08, 0.0),
        ],
        [0.0, 0.55, 1.0],
    )
    Quartz.CGContextDrawRadialGradient(
        ctx,
        glow_grad,
        (s * 0.5, s * 0.56),
        0.0,
        (s * 0.5, s * 0.54),
        s * 0.42,
        0,
    )

    # Symmetrical glowing equalizer soundwave bars (left & right of mic)
    bars = [
        (0.22, 0.14, (0.02, 0.71, 0.83, 0.85)),
        (0.28, 0.26, (0.06, 0.78, 0.75, 0.92)),
        (0.34, 0.19, (0.96, 0.62, 0.05, 0.90)),
        (0.66, 0.19, (0.96, 0.62, 0.05, 0.90)),
        (0.72, 0.26, (0.06, 0.78, 0.75, 0.92)),
        (0.78, 0.14, (0.02, 0.71, 0.83, 0.85)),
    ]
    bar_w = s * 0.032
    for cx_ratio, h_ratio, rgba in bars:
        bh = s * h_ratio
        bx = s * cx_ratio - bar_w / 2.0
        by = s * 0.54 - bh / 2.0
        bpath = Quartz.CGPathCreateWithRoundedRect(
            Quartz.CGRectMake(bx, by, bar_w, bh), bar_w / 2.0, bar_w / 2.0, None
        )
        Quartz.CGContextSetRGBFillColor(ctx, *rgba)
        Quartz.CGContextAddPath(ctx, bpath)
        Quartz.CGContextFillPath(ctx)

    # Studio condenser microphone capsule
    mic_w = s * 0.21
    mic_h = s * 0.34
    mic_x = (s - mic_w) / 2.0
    mic_y = s * 0.44
    mic_path = Quartz.CGPathCreateWithRoundedRect(
        Quartz.CGRectMake(mic_x, mic_y, mic_w, mic_h), mic_w / 2.0, mic_w / 2.0, None
    )
    Quartz.CGContextSaveGState(ctx)
    Quartz.CGContextAddPath(ctx, mic_path)
    Quartz.CGContextClip(ctx)
    mic_grad = Quartz.CGGradientCreateWithColors(
        cs,
        [
            Quartz.CGColorCreateGenericRGB(0.98, 0.75, 0.15, 1.0),
            Quartz.CGColorCreateGenericRGB(0.88, 0.50, 0.04, 1.0),
            Quartz.CGColorCreateGenericRGB(0.55, 0.28, 0.03, 1.0),
        ],
        [0.0, 0.55, 1.0],
    )
    Quartz.CGContextDrawLinearGradient(
        ctx, mic_grad, (mic_x, mic_y + mic_h), (mic_x + mic_w, mic_y), 0
    )
    # Subtle grille lines
    Quartz.CGContextSetRGBStrokeColor(ctx, 0.08, 0.06, 0.05, 0.45)
    Quartz.CGContextSetLineWidth(ctx, s * 0.011)
    for k in range(5):
        gy = mic_y + mic_h * (0.28 + k * 0.115)
        Quartz.CGContextMoveToPoint(ctx, mic_x + mic_w * 0.16, gy)
        Quartz.CGContextAddLineToPoint(ctx, mic_x + mic_w * 0.84, gy)
        Quartz.CGContextStrokePath(ctx)
    Quartz.CGContextRestoreGState(ctx)

    # U-shaped shock-mount cradle arc
    Quartz.CGContextSetRGBStrokeColor(ctx, 0.92, 0.93, 0.96, 0.95)
    Quartz.CGContextSetLineWidth(ctx, s * 0.034)
    Quartz.CGContextSetLineCap(ctx, Quartz.kCGLineCapRound)
    arc_r = mic_w * 0.76
    arc_cx = s * 0.5
    arc_cy = mic_y + mic_w * 0.48
    Quartz.CGContextAddArc(ctx, arc_cx, arc_cy, arc_r, 3.14159265, 0.0, 0)
    Quartz.CGContextStrokePath(ctx)

    # Vertical stand stem + base
    stem_top = arc_cy - arc_r
    stem_bot = s * 0.22
    Quartz.CGContextMoveToPoint(ctx, arc_cx, stem_top)
    Quartz.CGContextAddLineToPoint(ctx, arc_cx, stem_bot)
    Quartz.CGContextStrokePath(ctx)

    Quartz.CGContextMoveToPoint(ctx, arc_cx - s * 0.12, stem_bot)
    Quartz.CGContextAddLineToPoint(ctx, arc_cx + s * 0.12, stem_bot)
    Quartz.CGContextStrokePath(ctx)

    Quartz.CGContextRestoreGState(ctx)

    # Subtle glossy inner rim on squircle
    Quartz.CGContextAddPath(ctx, path)
    Quartz.CGContextSetRGBStrokeColor(ctx, 1.0, 1.0, 1.0, 0.16)
    Quartz.CGContextSetLineWidth(ctx, s * 0.008)
    Quartz.CGContextStrokePath(ctx)

    cg_img = Quartz.CGBitmapContextCreateImage(ctx)
    rep = Cocoa.NSBitmapImageRep.alloc().initWithCGImage_(cg_img)
    png_data = rep.representationUsingType_properties_(Cocoa.NSBitmapImageFileTypePNG, {})
    png_data.writeToFile_atomically_(str(out_path), True)


def build_icns(png_1024: Path, icns_out: Path) -> None:
    icns_out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "AppIcon.iconset"
        iconset.mkdir()
        sizes = [
            (16, "icon_16x16.png"),
            (32, "icon_16x16@2x.png"),
            (32, "icon_32x32.png"),
            (64, "icon_32x32@2x.png"),
            (128, "icon_128x128.png"),
            (256, "icon_128x128@2x.png"),
            (256, "icon_256x256.png"),
            (512, "icon_256x256@2x.png"),
            (512, "icon_512x512.png"),
            (1024, "icon_512x512@2x.png"),
        ]
        for px, fname in sizes:
            target = iconset / fname
            if px == 1024:
                shutil.copy2(png_1024, target)
            else:
                subprocess.run(
                    ["sips", "-z", str(px), str(px), str(png_1024), "--out", str(target)],
                    check=True,
                    capture_output=True,
                )
        subprocess.run(
            ["iconutil", "-c", "icns", str(iconset), "-o", str(icns_out)],
            check=True,
            capture_output=True,
        )


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    png_1024 = root / "resources" / "icon_1024.png"
    icns_path = root / "resources" / "AppIcon.icns"
    favicon = root / "backend" / "static" / "icon.png"

    render_icon_png(png_1024, size=1024)
    build_icns(png_1024, icns_path)
    subprocess.run(
        ["sips", "-z", "256", "256", str(png_1024), "--out", str(favicon)],
        check=True,
        capture_output=True,
    )
    print(f"ICON_OK: {icns_path} & {favicon}")


if __name__ == "__main__":
    main()
