from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

RAW_EXTENSIONS={".3fr",".ari",".arw",".bay",".cr2",".cr3",".dng",".erf",".fff",".gpr",".iiq",".kdc",".mef",".mos",".mrw",".nef",".nrw",".orf",".pef",".raf",".raw",".rw2",".rwl",".sr2",".srf",".srw",".x3f"}
HUES=("red","orange","yellow","green","aqua","blue","purple","magenta")
HUE_CENTERS=np.array([0,30,60,120,180,220,275,320],dtype=np.float32)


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
    """Conservative skin-colour mask used only to soften detail/noise processing."""
    r,g,b=a[:,:,0],a[:,:,1],a[:,:,2]
    mx=a.max(axis=2); mn=a.min(axis=2)
    return np.clip((r-g-0.018)/0.17,0,1)*np.clip((r-b-0.025)/0.25,0,1)*np.clip((mx-mn)/0.25,0,1)


def _face_mask(a):
    """Feathered face-region mask from frontal-face detection; empty if unavailable."""
    try:
        import cv2
        gray=cv2.cvtColor(np.uint8(np.clip(a*255,0,255)),cv2.COLOR_RGB2GRAY)
        cascade=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
        if cascade.empty():
            return np.zeros(a.shape[:2],dtype=np.float32)
        h,w=gray.shape
        scale=min(1.0,900.0/max(h,w))
        small=cv2.resize(gray,(max(1,int(w*scale)),max(1,int(h*scale)))) if scale<1 else gray
        faces=cascade.detectMultiScale(small,scaleFactor=1.1,minNeighbors=5,minSize=(36,36))
        mask=np.zeros((h,w),dtype=np.float32)
        yy,xx=np.ogrid[:h,:w]
        for (x,y,fw,fh) in faces:
            x=int(x/scale); y=int(y/scale); fw=int(fw/scale); fh=int(fh/scale)
            # Inner oval avoids brightening hair and most of the background.
            cx=x+fw*0.5; cy=y+fh*0.52
            rx=fw*0.46; ry=fh*0.49
            d=((xx-cx)/max(rx,1))**2+((yy-cy)/max(ry,1))**2
            oval=np.clip((1.12-d)/0.24,0,1)
            mask=np.maximum(mask,oval.astype(np.float32))
        # Feather the boundary to avoid a visible local-edit halo.
        if mask.max()>0:
            mask=cv2.GaussianBlur(mask,(0,0),sigmaX=max(2,w*0.004),sigmaY=max(2,h*0.004))
        return np.clip(mask,0,1)
    except Exception:
        return np.zeros(a.shape[:2],dtype=np.float32)


def _auto_tone(a):
    """Adaptive exposure and highlight roll-off with colour-preserving luminance scaling."""
    lum=_luma(a)
    sample=lum[lum>0.025]
    if sample.size==0: sample=lum.reshape(-1)
    p10,p50,p90=np.percentile(sample,(10,50,90))
    ev=float(np.clip((0.46-p50)*1.05,-0.16,0.20))
    a=np.clip(a*(2.0**ev),0,1)
    lum=_luma(a)
    # Compress only the upper tonal range; retain highlight colour instead of clipping RGB.
    over=np.clip((lum-0.70)/0.30,0,1)
    target=0.70+0.30*(1-np.exp(-over*1.15))
    scale=np.where(lum>0.70,target/np.maximum(lum,1e-5),1.0)
    a=a*scale[:,:,None]
    lum=_luma(a)
    shadow=np.clip((0.40-lum)/0.40,0,1)**1.7
    a=a+(shadow*0.035)[:,:,None]
    return np.clip(a,0,1)


def _rgb_to_hsv(a):
    mx=a.max(axis=2); mn=a.min(axis=2); d=mx-mn
    h=np.zeros_like(mx)
    nz=d>1e-7
    r,g,b=a[:,:,0],a[:,:,1],a[:,:,2]
    mr=nz&(mx==r); mg=nz&(mx==g); mb=nz&(mx==b)
    h[mr]=((g[mr]-b[mr])/d[mr])%6
    h[mg]=(b[mg]-r[mg])/d[mg]+2
    h[mb]=(r[mb]-g[mb])/d[mb]+4
    h=h*60.0
    s=np.where(mx>1e-7,d/np.maximum(mx,1e-7),0)
    return h,s,mx


def _hsv_to_rgb(h,s,v):
    c=v*s; hh=(h%360)/60; x=c*(1-np.abs(hh%2-1)); m=v-c
    out=np.zeros((*h.shape,3),dtype=np.float32)
    conds=[(hh>=0)&(hh<1),(hh>=1)&(hh<2),(hh>=2)&(hh<3),(hh>=3)&(hh<4),(hh>=4)&(hh<5),(hh>=5)&(hh<6)]
    vals=[(c,x,0),(x,c,0),(0,c,x),(0,x,c),(x,0,c),(c,0,x)]
    for cond,(rr,gg,bb) in zip(conds,vals):
        out[:,:,0][cond]=rr[cond] if isinstance(rr,np.ndarray) else rr
        out[:,:,1][cond]=gg[cond] if isinstance(gg,np.ndarray) else gg
        out[:,:,2][cond]=bb[cond] if isinstance(bb,np.ndarray) else bb
    return np.clip(out+m[:,:,None],0,1)


def _apply_hsl(a,s):
    h, sat, val=_rgb_to_hsv(a)
    # Smooth circular hue bands prevent hard colour boundaries.
    new_h=h.copy(); new_sat=sat.copy(); new_val=val.copy()
    for name,center in zip(HUES,HUE_CENTERS):
        delta=np.abs((h-center+180)%360-180)
        weight=np.exp(-0.5*(delta/25.0)**2)*np.clip(sat*5,0,1)
        hue_shift=float(s.get("hsl_"+name+"_h",0))
        sat_shift=float(s.get("hsl_"+name+"_s",0))/100.0
        lum_shift=float(s.get("hsl_"+name+"_l",0))/100.0
        new_h+=weight*hue_shift
        new_sat*=1.0+weight*sat_shift
        new_val*=1.0+weight*lum_shift
    return _hsv_to_rgb(new_h,np.clip(new_sat,0,1),np.clip(new_val,0,1))


def retouch_preview(image: Image.Image, settings: dict | None = None) -> Image.Image:
    """Natural event-studio processing; no face geometry or identity edits."""
    s=settings or {}
    a=np.asarray(image.convert("RGB"),dtype=np.float32)/255.0
    a=_auto_tone(a)
    skin=_skin_mask(a)
    faces=_face_mask(a)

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
    face_light=float(s.get("face_light",18))
    noise_reduction=float(s.get("noise_reduction",18))

    a=np.clip(a*(2.0**exposure),0,1)
    # Restrained white balance adjustment.
    a[:,:,0]*=1.0+temperature/1000.0+tint/2500.0
    a[:,:,2]*=1.0-temperature/1000.0+tint/2500.0
    a[:,:,1]*=1.0-tint/1400.0
    a=np.clip(a,0,1)

    lum=_luma(a)
    # Stronger, smoother highlight recovery with a skin-safe shadow lift.
    hm=np.clip((lum-0.48)/0.52,0,1)**1.55
    sm=np.clip((0.50-lum)/0.50,0,1)**1.65
    a-=((highlights/100.0)*0.20*hm)[:,:,None]
    a+=((shadows/100.0)*0.13*sm)[:,:,None]
    a+=((whites/100.0)*0.025*(lum**2))[:,:,None]
    a+=((blacks/100.0)*0.025*((1-lum)**2))[:,:,None]
    a=np.clip(a,0,1)
    c=1.0+contrast/250.0
    a=np.clip((a-0.46)*c+0.46,0,1)

    lum=_luma(a); chroma=a.max(axis=2)-a.min(axis=2)
    vib=1.0+(vibrance/180.0)*(1.0-np.clip(chroma*2.0,0,1))
    vib=1.0+(vib-1.0)*(1.0-skin*0.68)
    a=lum[:,:,None]+(a-lum[:,:,None])*(vib*(1+saturation/220.0))[:,:,None]
    a=np.clip(a,0,1)
    a=_apply_hsl(a,s)
    a=np.clip(a,0,1)

    # Face lift only inside detected face regions, smoothly feathered and capped.
    if faces.max()>0 and face_light>0:
        lum=_luma(a)
        lift=(face_light/100.0)*0.10*np.clip((0.82-lum)/0.62,0,1)
        a=np.clip(a+(faces*lift)[:,:,None],0,1)

    out=Image.fromarray(np.uint8(np.clip(a*255,0,255)),"RGB")

    # Edge-aware denoising. Skin gets more smoothing; edges and fabric are protected.
    if noise_reduction>0:
        try:
            import cv2
            arr=np.asarray(out)
            den=cv2.bilateralFilter(arr, d=5, sigmaColor=18+noise_reduction*0.55,
                                    sigmaSpace=12+noise_reduction*0.35)
            protect=np.clip((1-skin)*0.75+0.18,0,1)
            mix=(noise_reduction/100.0*0.72)*protect
            out=Image.fromarray(np.uint8(np.clip(arr*(1-mix[:,:,None])+den*mix[:,:,None],0,255)))
        except Exception:
            # Safe fallback: very light median denoise.
            if noise_reduction>=35:
                out=out.filter(ImageFilter.MedianFilter(size=3))

    # Local contrast and sharpening are reduced on skin and focused on real edges.
    base=np.asarray(out,dtype=np.float32)
    if clarity>0:
        blur=np.asarray(out.filter(ImageFilter.GaussianBlur(radius=2.0)),dtype=np.float32)
        edge=np.clip(np.abs(base-blur).mean(axis=2)/24.0,0,1)
        amount=min(0.20,clarity/300.0)
        local=amount*(1-skin*0.78)*np.clip(0.25+edge,0,1)
        base=np.clip(base+(base-blur)*local[:,:,None],0,255)
    if sharpening>0:
        temp=Image.fromarray(np.uint8(base))
        blurred=np.asarray(temp.filter(ImageFilter.GaussianBlur(radius=1.0)),dtype=np.float32)
        detail=base-blurred
        edge=np.clip(np.abs(detail).mean(axis=2)/18.0,0,1)
        amount=min(0.85,sharpening/100.0)
        protect=1-skin*0.82
        base=np.clip(base+detail*(amount*edge*protect)[:,:,None],0,255)
    return Image.fromarray(np.uint8(base),"RGB")


def encode_jpeg(image: Image.Image) -> bytes:
    output=BytesIO()
    image.save(output,format="JPEG",quality=96,optimize=True,subsampling=0)
    return output.getvalue()
