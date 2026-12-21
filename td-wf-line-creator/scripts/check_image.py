#!/usr/bin/env python3
"""Offline image-header/size preflight. Never uploads, downloads, converts, or overwrites."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

MAX_SIZE = 10 * 1024 * 1024


def dimensions(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 33 and data[12:16] == b"IHDR":
        return "png", *struct.unpack(">II", data[16:24])
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 13:
        return "gif", *struct.unpack("<HH", data[6:10])
    if data[:3] == b"\xff\xd8\xff":
        i = 2
        while i + 4 < len(data):
            if data[i] != 255:
                break
            marker = data[i + 1]
            if marker == 255:
                i += 1
                continue
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            length = int.from_bytes(data[i + 2:i + 4], "big")
            if length < 2 or i + 2 + length > len(data):
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF) and length >= 7:
                height, width = struct.unpack(">HH", data[i + 5:i + 9])
                return "jpeg", width, height
            i += 2 + length
    raise ValueError("JPEG / PNG / GIFの画像ヘッダーと寸法を確認できません。対応形式で再提供してください")


def inspect(image, purpose="message", copy_to=None):
    source = Path(image)
    if source.is_symlink() or not source.is_file():
        raise ValueError("通常の画像ファイルを指定してください（symlink不可）")
    if source.stat().st_size > MAX_SIZE:
        raise ValueError("この準備ツールの上限10MiBを超えています。用途に適したサイズで再提供してください")
    data = source.read_bytes()
    fmt, width, height = dimensions(data)
    if width <= 0 or height <= 0:
        raise ValueError("画像の寸法が不正です")
    if purpose == "richmenu":
        if fmt not in ("png", "jpeg"):
            raise ValueError("LINEリッチメニューにはJPEG / PNGを使用してください")
        if len(data) > 1_000_000:
            raise ValueError("LINEリッチメニュー画像は1MB以下にしてください")
        if width < 800 or width > 2500 or height < 250 or height > 2500 or width / height < 1.45:
            raise ValueError("LINEリッチメニューの画像寸法を満たしません（幅800〜2500、高さ250以上、比率1.45以上）")
    if purpose == "imagemap":
        # Imagemap: JPEG/PNG, 1040px wide original; the host must serve {baseUrl}/{240,300,460,700,1040}. See references/imagemap.md.
        if fmt not in ("png", "jpeg"):
            raise ValueError("イメージマップ画像はJPEG / PNGのみです")
        if width < 1040:
            raise ValueError("イメージマップ画像は幅1040px以上が必要です")
    stem = re.sub(r"[^A-Za-z0-9_-]", "-", source.stem).strip("-_")[:70] or "image"
    suggested = stem + {"png": ".png", "jpeg": ".jpg", "gif": ".gif"}[fmt]
    result = {"format": fmt, "width": width, "height": height, "size_bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "suggested_name": suggested, "header_only": True, "warnings": ["ヘッダーの検査のみ。破損・権利・公開範囲・実際の表示を別途確認してください。"]}
    if purpose == "imagemap":
        # Base width is fixed at 1040; the height keeps the uploaded aspect ratio.
        result["imagemap_base_height"] = round(1040 * height / width)
        result["warnings"].append("アップロードは1枚ずつ承認後に行い、返されたbaseUrlだけをYAMLに使ってください。画像の上書き・削除はしません。")
    if purpose == "message":
        result["warnings"].append("Flex画像の上限は用途のLINE公式仕様で確認してください。DAM・CDNの受付とLINEの受付は別です。")
    if copy_to:
        folder = Path(copy_to)
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError("案件内の既存assetsフォルダを指定してください")
        target = folder / suggested
        with target.open("xb") as f:
            f.write(data)
        result["copied_to"] = str(target)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image")
    p.add_argument("--purpose", choices=["message", "richmenu", "imagemap"], default="message")
    p.add_argument("--copy-to")
    a = p.parse_args()
    try:
        print(json.dumps(inspect(a.image, a.purpose, a.copy_to), ensure_ascii=False, indent=2))
    except (ValueError, OSError) as exc:
        p.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    main()
