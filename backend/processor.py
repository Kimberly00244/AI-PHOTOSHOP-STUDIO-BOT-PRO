from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

RAW_EXTENSIONS={".3fr",".ari",".arw",".bay",".cr2",".cr3",".dng",".erf",".fff",".gpr",".iiq",".kdc",".mef",".mos",".mrw",".nef",".nrw",".orf",".pef",".raf",".raw",".rw2",".rwl",".sr2",".srf",".srw",".x3f"}


def open_photo(data: bytes, filename: str) -> Image.Image:
    """Open a supported raster image or decode RAW through LibRaw."""
    if Path(filename).suffix.lower() in RAW_EXTENSIONS:
        try:
            import rawpy
        except ImportError as exc:
            raise ValueError("Décodage RAW indisponible sur ce serveur.") from exc
        with rawpy.imread(BytesIO(data)) as raw:
            rgb=raw.postprocess(use_camera_wb=True, output_bps=8, no_auto_bright=True,
                                gamma=(2.222,4.5), highlight_mode=rawpy.HighlightMode.Blend)
        return Image.fromarray(rgb).convert("RGB")
    with Image.open(BytesIO(data)) as source:
        return ImageOps.exif_transpose(source).convert("RGB")


def _luma(a):
    return 0.2126*a[:,:,0]+0.7152*a[:,:,1]+0.0722*a[:,:,2]


def _skin_mask(a):
    """Conservative warm-skin protection mask; never changes facial geometry."""
    r,g,b=a[:,:,0],a[:,:,1],a[:,:,2]
    mx=a.max(axis=2); mn=a.min(axis=2)
    # Warm orange/red pixels with sufficient red dominance and moderate chroma.
    return np.clip((r-g-0.025)/0.16,0,1)*np.clip((r-b-0.045)/0.24,0,1)*np.clip((mx-mn)/0.28,0,1)


def _auto_tone(a):
    """Gentle adaptive exposure and highlight/shadow recovery for event photos."""
    lum=_luma(a)
    valid=lum>0.025
    sample=lum[valid] if np.any(valid) else lum.reshape(-1)
    p10,p50,p90=np.percentile(sample,(10,50,90))
    # Only correct exposure when the median is clearly outside a comfortable range.
    ev=float(np.clip((0.46-p50)*1.15,-0.18,0.22))
    a=np.clip(a*(2.0**ev),0,1)
    lum=_luma(a)
    shadows=np.clip((0.48-lum)/0.48,0,1)**1.65
    highlights=np.clip((lum-0.56)/0.44,0,1)**1.8
    a=a+(shadows*0.055)[:,:,None]
    a=a-(highlights*0.055)[:,:,None]
    return np.clip(a,0,1)


def retouch_preview(image: Image.Image, settings: dict | None = None) -> Image.Image:
    """Studio event look: adaptive tonal balance, controlled color, local contrast and detail."""
    s=settings or {}
    a=np.asarray(image.convert("RGB"),dtype=np.float32)/255.0
    a=_auto_tone(a)
    skin=_skin_mask(a)

    exposure=float(s.get("exposure",0.10))
    contrast=float(s.get("contrast",14))
    highlights=float(s.get("highlights",-38))
    shadows=float(s.get("shadows",24))
    whites=float(s.get("whites",5))
    blacks=float(s.get("blacks",-8))
    temperature=float(s.get("temperature",-3))
    tint=float(s.get("tint",1))
    vibrance=float(s.get("vibrance",28))
    saturation=float(s.get("saturation",4))
    clarity=float(s.get("clarity",12))
    sharpening=float(s.get("sharpening",38))

    a=np.clip(a*(2.0**exposure),0,1)
    # Very subtle cool bias in darker tones, reduced over skin.
    lum=_luma(a)
    shadow_cool=np.clip((0.58-lum)/0.58,0,1)*0.018*(1-skin*0.85)
    a[:,:,2]+=shadow_cool
    a[:,:,0]-=shadow_cool*0.42
    # White balance controls remain intentionally restrained.
    a[:,:,0]*=1.0+temperature/900.0+tint/2200.0
    a[:,:,2]*=1.0-temperature/900.0+tint/2200.0
    a[:,:,1]*=1.0-tint/1200.0
    a=np.clip(a,0,1)

    lum=_luma(a)
    sm=np.clip((0.52-lum)/0.52,0,1)**1.7
    hm=np.clip((lum-0.50)/0.50,0,1)**1.8
    a+=(shadows/100.0*0.14*sm)[:,:,None]
    a-=(highlights/100.0*0.16*hm)[:,:,None]
    a+=(whites/100.0*0.035*(lum**2))[:,:,None]
    a+=(blacks/100.0*0.035*((1-lum)**2))[:,:,None]
    a=np.clip(a,0,1)

    c=1.0+contrast/230.0
    a=np.clip((a-0.46)*c+0.46,0,1)

    lum=_luma(a)
    chroma=a.max(axis=2)-a.min(axis=2)
    # Vibrance favours muted colours; skin gets a reduced boost to avoid orange faces.
    vib=1.0+(vibrance/155.0)*(1.0-np.clip(chroma*2.0,0,1))
    vib=1.0+(vib-1.0)*(1.0-skin*0.72)
    sat=1.0+saturation/190.0
    a=lum[:,:,None]+(a-lum[:,:,None])*(vib*sat)[:,:,None]
    a=np.clip(a,0,1)

    out=Image.fromarray(np.uint8(np.clip(a*255,0,255)),"RGB")
    # Local contrast enhances fabric, hair and décor; skin receives a softer amount.
    if clarity>0:
        base=np.asarray(out,dtype=np.float32)
        blur=np.asarray(out.filter(ImageFilter.GaussianBlur(radius=2.0)),dtype=np.float32)
        amount=min(0.16,clarity/330.0)
        protect=_skin_mask(base/255.0)
        local_amount=amount*(1-protect*0.72)
        out=Image.fromarray(np.uint8(np.clip(base+(base-blur)*local_amount[:,:,None],0,255)),"RGB")
    if sharpening>0:
        out=out.filter(ImageFilter.UnsharpMask(radius=1.05,percent=max(0,min(105,int(sharpening*1.45))),threshold=4))
    return out


def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output,format="JPEG",quality=96,optimize=True,subsampling=0)
    return output.getvalue()
