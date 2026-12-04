from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

RAW_EXTENSIONS={".3fr",".ari",".arw",".bay",".cr2",".cr3",".dng",".erf",".fff",".gpr",".iiq",".kdc",".mef",".mos",".mrw",".nef",".nrw",".orf",".pef",".raf",".raw",".rw2",".rwl",".sr2",".srf",".srw",".x3f"}


def open_photo(data: bytes, filename: str) -> Image.Image:
    """Open a supported raster image or decode a RAW file through LibRaw."""
    if Path(filename).suffix.lower() in RAW_EXTENSIONS:
        try:
            import rawpy
        except ImportError as exc:
            raise ValueError("Décodage RAW indisponible sur ce serveur.") from exc
        with rawpy.imread(BytesIO(data)) as raw:
            rgb=raw.postprocess(
                use_camera_wb=True,
                output_bps=8,
                no_auto_bright=True,
                gamma=(2.222, 4.5),
                highlight_mode=rawpy.HighlightMode.Blend,
            )
        return Image.fromarray(rgb).convert("RGB")
    with Image.open(BytesIO(data)) as source:
        return ImageOps.exif_transpose(source).convert("RGB")


def _luma(a: np.ndarray) -> np.ndarray:
    return 0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]


def _studio_base(a: np.ndarray) -> np.ndarray:
    """Subtle tonal balancing; ignore black letterbox borders when metering."""
    lum=_luma(a)
    valid=lum>0.025
    sample=lum[valid] if np.any(valid) else lum.reshape(-1)
    p2,p50,p98=np.percentile(sample,(2,50,98))
    # Avoid forcing every photograph to the same brightness or stretching its range.
    lift=float(np.clip(0.43-p50,-0.10,0.10))
    a=np.clip(a+lift*0.45,0,1)
    lum=_luma(a)
    # Gently compress only extreme highlights and open deep shadows.
    hi=np.clip((lum-0.68)/0.32,0,1)**1.7
    lo=np.clip((0.34-lum)/0.34,0,1)**1.6
    a=a-(hi*0.075)[:,:,None]
    a=a+(lo*0.035)[:,:,None]
    return np.clip(a,0,1)


def retouch_preview(image: Image.Image, settings: dict | None = None) -> Image.Image:
    """Natural event/portrait correction. Global color and tone only; no identity or geometry edits."""
    s=settings or {}
    a=np.asarray(image.convert("RGB"),dtype=np.float32)/255.0
    a=_studio_base(a)

    exposure=float(s.get("exposure",0.0))
    contrast=float(s.get("contrast",8))
    highlights=float(s.get("highlights",-28))
    shadows=float(s.get("shadows",14))
    whites=float(s.get("whites",-5))
    blacks=float(s.get("blacks",-4))
    temperature=float(s.get("temperature",0))
    tint=float(s.get("tint",0))
    vibrance=float(s.get("vibrance",8))
    saturation=float(s.get("saturation",-2))
    clarity=float(s.get("clarity",4))
    sharpening=float(s.get("sharpening",22))

    # Exposure in EV, applied without a second automatic brightness stretch.
    a=np.clip(a*(2.0**exposure),0,1)
    # Small white-balance adjustments; no automatic gray-world cast that can tint skin.
    a[:,:,0]*=1.0+temperature/700.0+tint/1800.0
    a[:,:,2]*=1.0-temperature/700.0+tint/1800.0
    a[:,:,1]*=1.0-tint/900.0
    a=np.clip(a,0,1)

    lum=_luma(a)
    shadow_mask=np.clip((0.48-lum)/0.48,0,1)**1.8
    highlight_mask=np.clip((lum-0.52)/0.48,0,1)**1.8
    a += (shadows/100.0*0.12*shadow_mask)[:,:,None]
    a -= (highlights/100.0*0.13*highlight_mask)[:,:,None]
    a += (whites/100.0*0.045*(lum**2))[:,:,None]
    a += (blacks/100.0*0.045*((1-lum)**2))[:,:,None]
    a=np.clip(a,0,1)

    # Moderate contrast centered on midtones.
    c=1.0+contrast/260.0
    a=np.clip((a-0.5)*c+0.5,0,1)

    # Restrained vibrance; already colorful pixels receive less saturation.
    lum=_luma(a)
    chroma=a.max(axis=2)-a.min(axis=2)
    vib=1.0+(vibrance/180.0)*(1.0-np.clip(chroma*2.2,0,1))
    sat=1.0+saturation/180.0
    a=lum[:,:,None]+(a-lum[:,:,None])*(vib*sat)[:,:,None]
    a=np.clip(a,0,1)

    out=Image.fromarray(np.uint8(np.clip(a*255.0,0,255)),"RGB")
    # Gentle local contrast; avoid crunchy skin texture and bright halos.
    if clarity>0:
        base=np.asarray(out,dtype=np.float32)
        blur=np.asarray(out.filter(ImageFilter.GaussianBlur(radius=2.2)),dtype=np.float32)
        amount=min(0.10,clarity/500.0)
        out=Image.fromarray(np.uint8(np.clip(base+(base-blur)*amount,0,255)),"RGB")
    if sharpening>0:
        out=out.filter(ImageFilter.UnsharpMask(
            radius=0.8,
            percent=max(0,min(75,int(sharpening*0.55))),
            threshold=5,
        ))
    return out


def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output,format="JPEG",quality=96,optimize=True,subsampling=0)
    return output.getvalue()
