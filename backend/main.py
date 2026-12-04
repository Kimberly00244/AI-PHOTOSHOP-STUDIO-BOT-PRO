import base64, os, secrets, time, uuid
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from .processor import open_photo, retouch_preview, encode_jpeg

app=FastAPI(title="AI Photoshop Studio Bot Pro",version="0.7.0")
jobs={}
MAX_FILES=10
MAX_FILE_BYTES=12*1024*1024
MAX_BATCH_BYTES=60*1024*1024
JOB_TTL_SECONDS=1800

class Approval(BaseModel):
    approved: bool

def verify_access(x_bot_key: str | None):
    expected=(os.getenv("BOT_ACCESS_KEY") or "").strip()
    supplied=(x_bot_key or "").strip()
    if not expected:
        raise HTTPException(503,"Le propriétaire doit configurer BOT_ACCESS_KEY dans les variables d'environnement.")
    if not supplied or not secrets.compare_digest(supplied,expected):
        raise HTTPException(401,"Clé d'accès incorrecte. Vérifie BOT_ACCESS_KEY dans Render et réessaie.")

def cleanup_jobs():
    now=time.time()
    for key in list(jobs):
        if now-jobs[key]["created"]>JOB_TTL_SECONDS:
            jobs.pop(key,None)

@app.get("/",response_class=HTMLResponse)
def home():
    return """<!doctype html><html lang="fr"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Photoshop Studio Bot Pro</title>
<style>
body{font:16px system-ui;max-width:900px;margin:20px auto;padding:16px;background:#10131a;color:#f6f6f6}
section{background:#202632;padding:14px;border-radius:12px;margin:16px 0}
label{display:flex;justify-content:space-between;gap:12px;margin-top:12px}
input[type=range]{width:100%}input[type=password]{width:95%;padding:12px}
button{padding:12px 16px;margin:8px 5px 8px 0;border:0;border-radius:8px;background:#c99b45;color:#171717;font-weight:700}
img{max-width:100%;border-radius:8px}.compare{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.compare figure{margin:0;min-width:0}.compare img{width:100%;display:block}
.compare figcaption{font-size:13px;color:#ddd;margin:4px 0 8px}
details{background:#171d27;padding:12px;border-radius:8px;margin:12px 0}
summary{font-weight:700;cursor:pointer;padding:6px}
small,.hint{color:#c5cbd5}
</style>
<body><h1>AI PHOTOSHOP STUDIO BOT PRO</h1><p>Retouche studio 0.7 — HSL, éclairage local des visages, hautes lumières, bruit et détails.</p>
<section><h2>Clé privée d'accès</h2><input id="key" type="password" autocomplete="off" placeholder="Entre ta clé d'accès privée"><p>Ne partage jamais cette clé.</p></section>
<section><h2>1. Importer les photos</h2><p>Maximum 10 photos par lot, 12 Mo par photo et 60 Mo par lot.</p><input id="f" type="file" accept="image/*,.dng,.cr2,.cr3,.nef,.arw,.raf,.rw2,.orf" multiple></section>
<section><h2>2. Réglages professionnels</h2><div id="sliders"></div>
<details><summary>Corrections sélectives HSL — 8 couleurs</summary><p class="hint">Teinte, saturation et luminance par famille de couleurs. Les valeurs à zéro ne changent pas la couleur.</p><div id="hsl"></div></details>
<button onclick="reset()">Réglages auto</button></section>
<button onclick="go()">Lancer la retouche</button><div id="out"></div>
<script>
const defs=[
['exposure','Exposition',-2,2,.05,0.10],['contrast','Contraste',-50,50,1,14],
['highlights','Récupération hautes lumières',-100,100,1,-48],['shadows','Ombres',-100,100,1,24],
['whites','Blancs',-100,100,1,5],['blacks','Noirs',-100,100,1,-8],
['temperature','Température',-50,50,1,-3],['tint','Teinte globale',-50,50,1,0],
['vibrance','Vibrance',-100,100,1,24],['saturation','Saturation globale',-100,100,1,3],
['face_light','Éclaircissement visage',0,60,1,18],
['noise_reduction','Réduction du bruit',0,100,1,18],
['clarity','Clarté / microcontraste',0,100,1,12],['sharpening','Netteté intelligente',0,100,1,38]
];
const hslDefs=[['hsl_red_h','RED — Teinte',-30,30,1,0],['hsl_red_s','RED — Saturation',-100,100,1,0],['hsl_red_l','RED — Luminance',-100,100,1,0],['hsl_orange_h','ORANGE — Teinte',-30,30,1,0],['hsl_orange_s','ORANGE — Saturation',-100,100,1,0],['hsl_orange_l','ORANGE — Luminance',-100,100,1,0],['hsl_yellow_h','YELLOW — Teinte',-30,30,1,0],['hsl_yellow_s','YELLOW — Saturation',-100,100,1,0],['hsl_yellow_l','YELLOW — Luminance',-100,100,1,0],['hsl_green_h','GREEN — Teinte',-30,30,1,0],['hsl_green_s','GREEN — Saturation',-100,100,1,0],['hsl_green_l','GREEN — Luminance',-100,100,1,0],['hsl_aqua_h','AQUA — Teinte',-30,30,1,0],['hsl_aqua_s','AQUA — Saturation',-100,100,1,0],['hsl_aqua_l','AQUA — Luminance',-100,100,1,0],['hsl_blue_h','BLUE — Teinte',-30,30,1,0],['hsl_blue_s','BLUE — Saturation',-100,100,1,0],['hsl_blue_l','BLUE — Luminance',-100,100,1,0],['hsl_purple_h','PURPLE — Teinte',-30,30,1,0],['hsl_purple_s','PURPLE — Saturation',-100,100,1,0],['hsl_purple_l','PURPLE — Luminance',-100,100,1,0],['hsl_magenta_h','MAGENTA — Teinte',-30,30,1,0],['hsl_magenta_s','MAGENTA — Saturation',-100,100,1,0],['hsl_magenta_l','MAGENTA — Luminance',-100,100,1,0]];
const allDefs=defs.concat(hslDefs);
function addSliders(target,items){for(const [id,label,min,max,step,val] of items){
 const row=document.createElement('div'),l=document.createElement('label'),span=document.createElement('span'),v=document.createElement('span'),input=document.createElement('input');
 l.append(span,v);span.textContent=label;v.textContent=val;input.type='range';input.id=id;input.min=min;input.max=max;input.step=step;input.value=val;
 input.oninput=()=>v.textContent=input.value;row.append(l,input);target.append(row);
}}
addSliders(document.getElementById('sliders'),defs);addSliders(document.getElementById('hsl'),hslDefs);
function reset(){for(const [id,label,min,max,step,val] of allDefs){const el=document.getElementById(id);el.value=val;el.previousSibling.lastChild.textContent=val}}
async function go(){
 const key=document.getElementById('key').value.trim();if(!key){alert('Entre ta clé privée.');return}
 const fs=document.getElementById('f').files;if(!fs.length||fs.length>10){alert('Choisis entre 1 et 10 photos.');return}
 const d=new FormData();for(const f of fs)d.append('files',f);for(const [id] of allDefs)d.append(id,document.getElementById(id).value);
 const r=await fetch('/api/preview',{method:'POST',headers:{'X-Bot-Key':key},body:d}),j=await r.json();if(!r.ok){alert(j.detail||'Erreur');return}
 const out=document.getElementById('out');out.innerHTML='<h2>3. Vérifier et exporter</h2>';
 for(const x of j.items){
  const s=document.createElement('section'),h=document.createElement('h3'),compare=document.createElement('div'),before=document.createElement('figure'),after=document.createElement('figure'),im0=document.createElement('img'),im=document.createElement('img'),cap0=document.createElement('figcaption'),cap1=document.createElement('figcaption'),b=document.createElement('button');
  h.textContent=x.filename;compare.className='compare';im0.src='data:image/jpeg;base64,'+x.original;im.src='data:image/jpeg;base64,'+x.preview;cap0.textContent='ORIGINAL';cap1.textContent='APRÈS RETOUCHE';before.append(im0,cap0);after.append(im,cap1);compare.append(before,after);
  b.textContent='Valider et exporter';b.onclick=async()=>{const a=await fetch('/api/approve/'+x.id,{method:'POST',headers:{'Content-Type':'application/json','X-Bot-Key':key},body:JSON.stringify({approved:true})});if(!a.ok){alert((await a.json()).detail||'Export impossible');return}const blob=await a.blob(),u=URL.createObjectURL(blob),link=document.createElement('a');link.href=u;link.download=x.filename.replace(/\.[^.]+$/,'')+'_retouched.jpg';link.click();URL.revokeObjectURL(u)};
  s.append(h,compare,b);out.append(s);
 }
}
</script></body></html>"""

@app.get("/health")
def health():
    return {"status":"ok","version":"0.7.0"}

@app.post("/api/preview")
async def preview(
    files:list[UploadFile]=File(...), x_bot_key:str|None=Header(default=None),
    exposure:float=Form(0.10),contrast:float=Form(14),highlights:float=Form(-48),
    shadows:float=Form(24),whites:float=Form(5),blacks:float=Form(-8),
    temperature:float=Form(-3),tint:float=Form(0),vibrance:float=Form(24),
    saturation:float=Form(3),face_light:float=Form(18),noise_reduction:float=Form(18),
    clarity:float=Form(12),sharpening:float=Form(38),
    hsl_red_h:float=Form(0),
    hsl_red_s:float=Form(0),
    hsl_red_l:float=Form(0),
    hsl_orange_h:float=Form(0),
    hsl_orange_s:float=Form(0),
    hsl_orange_l:float=Form(0),
    hsl_yellow_h:float=Form(0),
    hsl_yellow_s:float=Form(0),
    hsl_yellow_l:float=Form(0),
    hsl_green_h:float=Form(0),
    hsl_green_s:float=Form(0),
    hsl_green_l:float=Form(0),
    hsl_aqua_h:float=Form(0),
    hsl_aqua_s:float=Form(0),
    hsl_aqua_l:float=Form(0),
    hsl_blue_h:float=Form(0),
    hsl_blue_s:float=Form(0),
    hsl_blue_l:float=Form(0),
    hsl_purple_h:float=Form(0),
    hsl_purple_s:float=Form(0),
    hsl_purple_l:float=Form(0),
    hsl_magenta_h:float=Form(0),
    hsl_magenta_s:float=Form(0),
    hsl_magenta_l:float=Form(0),
):
    verify_access(x_bot_key)
    cleanup_jobs()
    if not 1<=len(files)<=MAX_FILES: raise HTTPException(400,"Choisis entre 1 et 10 photos.")
    settings={k:v for k,v in locals().copy().items() if k not in {"files","x_bot_key"}}
    total=0
    items=[]
    for f in files:
        name=f.filename or "photo"
        data=await f.read()
        total+=len(data)
        if len(data)>MAX_FILE_BYTES: raise HTTPException(413,f"Photo trop volumineuse : {name} (12 Mo maximum).")
        if total>MAX_BATCH_BYTES: raise HTTPException(413,"Le lot dépasse 60 Mo.")
        try:
            original_image=open_photo(data,name)
            original_preview=encode_jpeg(original_image)
            result=encode_jpeg(retouch_preview(original_image,settings))
        except Exception as e: raise HTTPException(422,f"Traitement impossible pour {name}: {e}")
        ident=str(uuid.uuid4());jobs[ident]={"data":result,"created":time.time(),"filename":name}
        items.append({"id":ident,"filename":name,"original":base64.b64encode(original_preview).decode(),"preview":base64.b64encode(result).decode()})
    return {"items":items}

@app.post("/api/approve/{ident}")
def approve(ident:str,approval:Approval,x_bot_key:str|None=Header(default=None)):
    verify_access(x_bot_key)
    cleanup_jobs()
    job=jobs.get(ident)
    if job is None: raise HTTPException(404,"Aperçu expiré ou introuvable.")
    if not approval.approved:
        jobs.pop(ident,None)
        return {"status":"discarded"}
    return Response(job["data"],media_type="image/jpeg",headers={"Content-Disposition":'attachment; filename="retouched.jpg"'})
