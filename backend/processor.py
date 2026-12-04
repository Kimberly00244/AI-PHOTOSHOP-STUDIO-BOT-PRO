from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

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


def _auto_tone(a: np.ndarray) -> np.ndarray:
    """Gentle per-image tonal normalization, avoiding aggressive clipping."""
    lum=0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]
    low, high=np.percentile(lum,(1.0,99.0))
    if high-low < 0.18:
        return a
    # Small lift/extension, not a hard stretch to pure black and white.
    target_low=max(0.015, min(0.12, float(low)*0.55))
    target_high=min(0.985, max(0.88, 1.0-(1.0-float(high))*0.55))
    scale=(target_high-target_low)/max(float(high-low),1e-5)
    mapped=np.clip((lum-float(low))*scale+target_low,0,1)
    # Preserve original chroma while applying the tone curve to luminance.
    ratio=mapped/np.maximum(lum,0.035)
    return np.clip(a*ratio[:,:,None],0,1)


def _gentle_white_balance(a: np.ndarray) -> np.ndarray:
    """Very restrained gray-world correction; avoids strong color casts."""
    means=np.mean(a.reshape(-1,3),axis=0)
    neutral=float(np.mean(means))
    gains=np.clip(neutral/np.maximum(means,0.05),0.96,1.04)
    return np.clip(a*gains[None,None,:],0,1)


def retouch_preview(image: Image.Image, settings: dict | None = None) -> Image.Image:
    """Adaptive studio-style global correction. No generative or geometry edits."""
    s=settings or {}
    a=np.asarray(image.convert("RGB"),dtype=np.float32)/255.0

    # Each photograph receives a restrained tonal baseline before user controls.
    a=_auto_tone(a)
    a=_gentle_white_balance(a)

    exposure=float(s.get("exposure",0.25))
    contrast=float(s.get("contrast",12))
    highlights=float(s.get("highlights",-18))
    shadows=float(s.get("shadows",28))
    whites=float(s.get("whites",12))
    blacks=float(s.get("blacks",-10))
    temperature=float(s.get("temperature",-12))
    tint=float(s.get("tint",0))
    vibrance=float(s.get("vibrance",24))
    saturation=float(s.get("saturation",7))
    clarity=float(s.get("clarity",8))
    sharpening=float(s.get("sharpening",45))

    a=np.clip(a*(2.0**exposure),0,1)
    a[:,:,0]*=1.0+temperature/350.0
    a[:,:,2]*=1.0-temperature/350.0
    a[:,:,1]*=1.0-tint/450.0
    a=np.clip(a,0,1)

    lum=0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]
    shadow_mask=np.clip((0.68-lum)/0.68,0,1)**1.7
    highlight_mask=np.clip((lum-0.32)/0.68,0,1)**1.7
    a += (shadows/100.0*0.26*shadow_mask)[:,:,None]
    a += (highlights/100.0*0.30*highlight_mask)[:,:,None]
    a += (whites/100.0*0.10*(lum**2))[:,:,None]
    a += (blacks/100.0*0.10*((1-lum)**2))[:,:,None]
    a=np.clip(a,0,1)

    c=1.0+contrast/180.0
    a=np.clip((a-0.5)*c+0.5,0,1)

    # Luminance-based vibrance preserves already vivid colors better.
    lum=0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]
    mx=a.max(axis=2)
    mn=a.min(axis=2)
    chroma=mx-mn
    vib_factor=1.0+(vibrance/130.0)*(1.0-chroma)
    saturation_factor=1.0+saturation/120.0
    a=lum[:,:,None]+(a-lum[:,:,None])*(vib_factor*saturation_factor)[:,:,None]
    a=np.clip(a,0,1)

    # Local luminance contrast gives a more finished look without changing shapes.
    out=Image.fromarray(np.uint8(a*255.0),"RGB")
    if clarity>0:
        radius=2.0+min(clarity,30.0)/10.0
        blurred=out.filter(ImageFilter.GaussianBlur(radius=radius))
        base=np.asarray(out,dtype=np.float32)
        low=np.asarray(blurred,dtype=np.float32)
        detail=base-low
        amount=min(0.22,clarity/250.0)
        out=Image.fromarray(np.uint8(np.clip(base+detail*amount*4.0,0,255)),"RGB")

    # Restrained output sharpening; avoid exaggerated halos.
    if sharpening>0:
        out=out.filter(ImageFilter.UnsharpMask(
            radius=0.9,
            percent=max(0,min(110,int(sharpening*0.85))),
            threshold=4,
        ))
    return out


def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output,format="JPEG",quality=95,optimize=True,subsampling=0)
    return output.getvalue()
