import base64, uuid
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from .processor import open_photo, retouch_preview, encode_jpeg

app=FastAPI(title="AI Photoshop Studio Bot Pro",version="0.2.0")
jobs={}
MAX_FILES=10
MAX_BYTES=25*1024*1024

class Approval(BaseModel):
    approved: bool

@app.get("/",response_class=HTMLResponse)
def home():
    return """<!doctype html><html lang="fr"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Photoshop Studio Bot Pro</title>
<style>body{font:16px system-ui;max-width:850px;margin:20px auto;padding:16px;background:#10131a;color:#f6f6f6}section{background:#202632;padding:14px;border-radius:12px;margin:16px 0}label{display:flex;justify-content:space-between;margin-top:12px}input[type=range]{width:100%}button{padding:12px 16px;margin:8px 5px 8px 0;border:0;border-radius:8px;background:#c99b45;color:#171717;font-weight:700}img{max-width:100%;border-radius:8px}</style>
<body><h1>AI PHOTOSHOP STUDIO BOT PRO</h1><p>Retouche studio automatique — jusqu'à 10 photos, aperçu et validation avant export.</p>
<section><h2>1. Importer les photos</h2><input id="f" type="file" accept="image/*,.dng,.cr2,.cr3,.nef,.arw,.raf,.rw2,.orf" multiple></section>
<section><h2>2. Réglages inspirés de Lightroom</h2><p>Le profil automatique applique une base douce. Ajuste si nécessaire.</p><div id="sliders"></div><button onclick="reset()">Réglages auto</button></section>
<button onclick="go()">Lancer la retouche</button><div id="out"></div>
<script>
const defs=[['exposure','Exposition',-2,2,.05,.20],['contrast','Contraste',-50,50,1,8],['highlights','Hautes lumières',-100,100,1,-18],['shadows','Ombres',-100,100,1,18],['whites','Blancs',-100,100,1,5],['blacks','Noirs',-100,100,1,-5],['temperature','Température',-50,50,1,0],['tint','Teinte',-50,50,1,0],['vibrance','Vibrance',-100,100,1,12],['saturation','Saturation',-100,100,1,3],['clarity','Clarté',0,100,1,8],['sharpening','Netteté',0,150,1,18]];
const host=document.getElementById('sliders');
for(const [id,label,min,max,step,val] of defs){const row=document.createElement('div'),l=document.createElement('label'),span=document.createElement('span'),v=document.createElement('span'),input=document.createElement('input');l.append(span,v);span.textContent=label;v.textContent=val;input.type='range';input.id=id;input.min=min;input.max=max;input.step=step;input.value=val;input.oninput=()=>v.textContent=input.value;row.append(l,input);host.append(row)}
function reset(){for(const [id,label,min,max,step,val] of defs){document.getElementById(id).value=val;document.getElementById(id).previousSibling.lastChild.textContent=val}}
async function go(){const fs=document.getElementById('f').files;if(!fs.length||fs.length>10){alert('Choisis entre 1 et 10 photos.');return}const d=new FormData();for(const f of fs)d.append('files',f);for(const [id] of defs)d.append(id,document.getElementById(id).value);const r=await fetch('/api/preview',{method:'POST',body:d}),j=await r.json();if(!r.ok){alert(j.detail||'Erreur');return}const out=document.getElementById('out');out.innerHTML='<h2>3. Vérifier et exporter</h2>';for(const x of j.items){const s=document.createElement('section'),h=document.createElement('h3'),im=document.createElement('img'),b=document.createElement('button');h.textContent=x.filename;im.src='data:image/jpeg;base64,'+x.preview;b.textContent='Valider et exporter';b.onclick=async()=>{const a=await fetch('/api/approve/'+x.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({approved:true})});if(!a.ok){alert('Export impossible');return}const blob=await a.blob(),u=URL.createObjectURL(blob),link=document.createElement('a');link.href=u;link.download=x.filename.replace(/\.[^.]+$/,'')+'_retouched.jpg';link.click();URL.revokeObjectURL(u)};s.append(h,im,b);out.append(s)}}
</script></body></html>"""

@app.get("/health")
def health():
    return {"status":"ok","version":"0.2.0"}

@app.post("/api/preview")
async def preview(
    files:list[UploadFile]=File(...),
    exposure:float=Form(0.20),contrast:float=Form(8),highlights:float=Form(-18),
    shadows:float=Form(18),whites:float=Form(5),blacks:float=Form(-5),
    temperature:float=Form(0),tint:float=Form(0),vibrance:float=Form(12),
    saturation:float=Form(3),clarity:float=Form(8),sharpening:float=Form(18)
):
    if not 1<=len(files)<=MAX_FILES: raise HTTPException(400,"Choisis entre 1 et 10 photos.")
    settings=locals().copy()
    settings.pop("files",None)
    items=[]
    for f in files:
        name=f.filename or "photo"
        data=await f.read()
        if len(data)>MAX_BYTES: raise HTTPException(413,f"Fichier trop volumineux : {name}")
        try: result=encode_jpeg(retouch_preview(open_photo(data,name),settings))
        except Exception as e: raise HTTPException(422,f"Traitement impossible pour {name}: {e}")
        ident=str(uuid.uuid4());jobs[ident]=result
        items.append({"id":ident,"filename":name,"preview":base64.b64encode(result).decode()})
    return {"items":items}

@app.post("/api/approve/{ident}")
def approve(ident:str,approval:Approval):
    data=jobs.get(ident)
    if data is None: raise HTTPException(404,"Aperçu introuvable.")
    if not approval.approved:
        jobs.pop(ident,None)
        return {"status":"discarded"}
    return Response(data,media_type="image/jpeg",headers={"Content-Disposition":'attachment; filename="retouched.jpg"'})
