import base64, uuid
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel
from .processor import open_photo, retouch_preview, encode_jpeg

app=FastAPI(title="AI Photoshop Studio Bot Pro", version="0.1.0")
jobs={}
MAX_FILES=10
MAX_BYTES=25*1024*1024

class Approval(BaseModel):
    approved: bool

@app.get("/", response_class=HTMLResponse)
def home():
    return """<!doctype html><html lang="fr"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI Photoshop Studio Bot Pro</title><body style="font:16px system-ui;max-width:760px;margin:25px auto;padding:16px;background:#10131a;color:#fff"><h1>AI PHOTOSHOP STUDIO BOT PRO</h1><p>Prototype : jusqu'à 10 photos, aperçu puis validation avant export.</p><input id="f" type="file" accept="image/*,.dng,.cr2,.cr3,.nef,.arw,.raf,.rw2,.orf" multiple><button onclick="go()">Retoucher</button><div id="out"></div><script>
async function go(){let fs=document.getElementById('f').files;if(!fs.length||fs.length>10){alert('Choisis 1 à 10 photos');return}let d=new FormData();for(let f of fs)d.append('files',f);let r=await fetch('/api/preview',{method:'POST',body:d}),j=await r.json();if(!r.ok){alert(j.detail||'Erreur');return}let out=document.getElementById('out');out.innerHTML='';for(let x of j.items){let s=document.createElement('section'),h=document.createElement('h3'),im=document.createElement('img'),b=document.createElement('button');h.textContent=x.filename;im.src='data:image/jpeg;base64,'+x.preview;im.style='max-width:100%';b.textContent='Valider et exporter';b.onclick=async()=>{let a=await fetch('/api/approve/'+x.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({approved:true})});if(!a.ok){alert('Export impossible');return}let blob=await a.blob(),u=URL.createObjectURL(blob),l=document.createElement('a');l.href=u;l.download='retouched.jpg';l.click();URL.revokeObjectURL(u)};s.append(h,im,b);out.append(s)}}
</script></body></html>"""

@app.get("/health")
def health():
    return {"status":"ok","version":"0.1.0"}

@app.post("/api/preview")
async def preview(files: list[UploadFile]=File(...)):
    if not 1<=len(files)<=MAX_FILES: raise HTTPException(400,"Choisis entre 1 et 10 photos.")
    items=[]
    for f in files:
        name=f.filename or "photo"
        data=await f.read()
        if len(data)>MAX_BYTES: raise HTTPException(413,f"Fichier trop volumineux : {name}")
        try: result=encode_jpeg(retouch_preview(open_photo(data,name)))
        except Exception as e: raise HTTPException(422,f"Traitement impossible pour {name}: {e}")
        ident=str(uuid.uuid4()); jobs[ident]=result
        items.append({"id":ident,"filename":name,"preview":base64.b64encode(result).decode()})
    return {"items":items}

@app.post("/api/approve/{ident}")
def approve(ident: str, approval: Approval):
    data=jobs.get(ident)
    if data is None: raise HTTPException(404,"Aperçu introuvable.")
    if not approval.approved:
        jobs.pop(ident,None)
        return {"status":"discarded"}
    return Response(data,media_type="image/jpeg",headers={"Content-Disposition":'attachment; filename="retouched.jpg"'})
