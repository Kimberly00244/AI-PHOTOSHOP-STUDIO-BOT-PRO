from io import BytesIO
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps

RAW_EXTENSIONS={".3fr",".ari",".arw",".bay",".cr2",".cr3",".dng",".erf",".fff",".gpr",".iiq",".kdc",".mef",".mos",".mrw",".nef",".nrw",".orf",".pef",".raf",".raw",".rw2",".rwl",".sr2",".srf",".srw",".x3f"}

def open_photo(data: bytes, filename: str) -> Image.Image:
    if Path(filename).suffix.lower() in RAW_EXTENSIONS:
        try:
            import rawpy
        except ImportError as exc:
            raise ValueError("Décodage RAW indisponible sur ce serveur.") from exc
        with rawpy.imread(BytesIO(data)) as raw:
            rgb=raw.postprocess(use_camera_wb=True, output_bps=8)
        return Image.fromarray(rgb).convert("RGB")
    return ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")

def retouch_preview(image: Image.Image) -> Image.Image:
    image=ImageOps.autocontrast(image, cutoff=0.5)
    image=ImageEnhance.Contrast(image).enhance(1.04)
    image=ImageEnhance.Color(image).enhance(1.035)
    return ImageEnhance.Sharpness(image).enhance(1.08)

def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output, format="JPEG", quality=92, optimize=True)
    return output.getvalue()
