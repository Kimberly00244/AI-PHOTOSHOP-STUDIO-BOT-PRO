from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

RAW_EXTENSIONS={".3fr",".ari",".arw",".bay",".cr2",".cr3",".dng",".erf",".fff",".gpr",".iiq",".kdc",".mef",".mos",".mrw",".nef",".nrw",".orf",".pef",".raf",".raw",".rw2",".rwl",".sr2",".srf",".srw",".x3f"}

def open_photo(data: bytes, filename: str) -> Image.Image:
    if Path(filename).suffix.lower() in RAW_EXTENSIONS:
        try:
            import rawpy
        except ImportError as exc:
            raise ValueError("Décodage RAW indisponible sur ce serveur.") from exc
        with rawpy.imread(BytesIO(data)) as raw:
            rgb=raw.postprocess(use_camera_wb=True, output_bps=16, no_auto_bright=False)
        return Image.fromarray((rgb / 257).astype(np.uint8)).convert("RGB")
    return ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")

def retouch_preview(image: Image.Image, settings: dict | None = None) -> Image.Image:
    """Lightroom-inspired global photo controls; never alters objects or facial geometry."""
    s=settings or {}
    a=np.asarray(image.convert("RGB"),dtype=np.float32)/255.0
    exposure=float(s.get("exposure",0.20))
    contrast=float(s.get("contrast",8))
    highlights=float(s.get("highlights",-18))
    shadows=float(s.get("shadows",18))
    whites=float(s.get("whites",5))
    blacks=float(s.get("blacks",-5))
    temperature=float(s.get("temperature",0))
    tint=float(s.get("tint",0))
    vibrance=float(s.get("vibrance",12))
    saturation=float(s.get("saturation",3))
    clarity=float(s.get("clarity",8))
    sharpening=float(s.get("sharpening",18))

    # Exposure and white balance are global pixel operations.
    a=np.clip(a*(2.0**(exposure/1.0)),0,1)
    a[:,:,0]*=1.0+temperature/250.0
    a[:,:,2]*=1.0-temperature/250.0
    a[:,:,1]*=1.0-tint/350.0
    a=np.clip(a,0,1)

    lum=0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]
    shadow_mask=np.clip((0.62-lum)/0.62,0,1)**1.5
    highlight_mask=np.clip((lum-0.38)/0.62,0,1)**1.5
    a += (shadows/100.0*0.24*shadow_mask)[:,:,None]
    a += (highlights/100.0*0.24*highlight_mask)[:,:,None]
    a += (whites/100.0*0.12*(lum**2))[:,:,None]
    a += (blacks/100.0*0.12*((1-lum)**2))[:,:,None]
    a=np.clip(a,0,1)

    # Contrast around middle gray.
    c=1.0+contrast/100.0
    a=np.clip((a-0.5)*c+0.5,0,1)
    lum=0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]
    mx=a.max(axis=2); mn=a.min(axis=2)
    sat=np.maximum(mx-mn,1e-6)
    # Approximate vibrance: boosts less-saturated pixels more than already vivid ones.
    vib_factor=1.0+(vibrance/100.0)*(1.0-sat)
    a=lum[:,:,None]+(a-lum[:,:,None])*vib_factor[:,:,None]
    a=lum[:,:,None]+(a-lum[:,:,None])*(1.0+saturation/100.0)
    out=Image.fromarray(np.uint8(np.clip(a,0,1)*255),"RGB")

    # Local contrast and sharpening use restrained unsharp masks.
    if clarity:
        out=out.filter(ImageFilter.UnsharpMask(radius=2,percent=max(0,min(100,int(abs(clarity)*1.4))),threshold=3))
    if sharpening:
        out=out.filter(ImageFilter.UnsharpMask(radius=1.2,percent=max(0,min(150,int(sharpening))),threshold=3))
    return out

def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output,format="JPEG",quality=94,optimize=True)
    return output.getvalue()
