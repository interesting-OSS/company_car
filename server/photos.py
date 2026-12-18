from io import BytesIO
from PIL import Image, ImageOps, UnidentifiedImageError
from fleet import check, Problem
from hashlib import sha256
import secrets, os
from store import photos


def decode(files):
    check(1 <= len(files) <= 3, "每辆车请上传 1 至 3 张照片")
    result = []
    for f in files:
        raw = f.read(8 * 1024 * 1024 + 1)
        check(len(raw) <= 8 * 1024 * 1024, "每张照片不能超过 8 MB")
        try:
            with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as im:
                check(
                    im.width * im.height <= 32_000_000
                    and not getattr(im, "is_animated", False),
                    "请选择 3200 万像素内的静态照片",
                )
                im.draft("RGB", (2048, 2048))
                im.thumbnail((2048, 2048))
                image = ImageOps.exif_transpose(im).convert("RGB")
                image.info.clear()
                out = BytesIO()
                image.save(out, "JPEG", quality=86, optimize=True)
                result.append(out.getvalue())
        except (
            Image.DecompressionBombError,
            UnidentifiedImageError,
            ValueError,
            OSError,
            SyntaxError,
            OverflowError,
        ):
            raise Problem("照片无法读取，请选择 JPG、PNG 或 WebP 图片") from None
    return result


def save(c, folder, owner, images, written):
    ids = []
    for image in images:
        key = secrets.token_hex(16)
        path = folder / (key + ".jpg")
        with path.open("xb") as f:
            written.append(path)
            f.write(image)
            f.flush()
            os.fsync(f.fileno())
        c.execute(
            photos.insert().values(
                id=key, owner=owner, sha256=sha256(image).hexdigest()
            )
        )
        ids.append(key)
    return ids
