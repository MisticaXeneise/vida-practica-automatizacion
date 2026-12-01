#!/usr/bin/env python3
"""Publicador de la línea Amazon KDP. Solo reemplaza slots definidos en el calendario."""
import argparse, hashlib, json, os, subprocess, sys, time
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFont

from vida_practica_github_state import GitHubState
from vida_practica_state import mark_published

ROOT=Path(__file__).resolve().parents[1]
CONFIG=ROOT/"editorial/amazon-campaign-schedule.json"
TZ=ZoneInfo("America/Argentina/Buenos_Aires")
ACCOUNT_ID="17841474316669794"
USERNAME="vidapractica_hoy"
GRAPH=f"https://graph.facebook.com/{os.getenv('META_GRAPH_VERSION','v27.0')}"
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

def due(slot, day, cfg):
    c=cfg["cadence"]
    reels=[c["reel"], *c.get("additional_reels",[])]
    for reel in reels:
        if slot==reel["slot"]:
            return day.strftime("%A").lower()==reel["weekday"]
    stories=c.get("stories",[])
    if slot in [x["slot"] for x in stories]:
        return any(x["slot"]==slot and day.strftime("%A").lower()==x["weekday"] for x in stories)
    car=c.get("carousel")
    if car:
        delta=(day-date.fromisoformat(car["anchor_date"])).days
        if slot==car["slot"] and delta>=0 and delta%15==0:
            return True
    return False

def kind_for_slot(slot,cfg):
    cadence=cfg["cadence"]
    if slot in [x["slot"] for x in [cadence["reel"], *cadence.get("additional_reels",[])]]: return "reel"
    if any(x["slot"]==slot for x in cadence.get("stories",[])): return "story"
    carousel=cadence.get("carousel")
    if carousel and slot==carousel["slot"]: return "carousel"
    return None

def font(path,size): return ImageFont.truetype(path,size)

def fit_cover(canvas, cover, top=250, max_h=900):
    with Image.open(cover) as im:
        im=im.convert("RGB")
        im.thumbnail((700,max_h))
        x=(canvas.width-im.width)//2
        canvas.paste(im,(x,top))
    return im.size

def centered(draw, text, y, fnt, fill, width=980):
    words=text.split(); lines=[]; line=""
    for word in words:
        trial=(line+" "+word).strip()
        if draw.textbbox((0,0),trial,font=fnt)[2] <= width: line=trial
        else:
            if line: lines.append(line)
            line=word
    if line: lines.append(line)
    for ln in lines:
        box=draw.textbbox((0,0),ln,font=fnt)
        draw.text(((1080-(box[2]-box[0]))/2,y),ln,font=fnt,fill=fill)
        y += box[3]-box[1]+16
    return y

def make_graphic(book, kind, out, sequence=0):
    cover=ROOT/book["cover"]
    if not cover.is_file(): raise RuntimeError(f"No existe portada: {book['cover']}")
    if kind=="story": size=(1080,1920); bg=(248,246,239); top=350; cover_h=780
    else: size=(1080,1350); bg=(248,246,239); top=220; cover_h=680
    im=Image.new("RGB",size,bg); d=ImageDraw.Draw(im)
    navy=(25,43,60); gold=(207,155,38)
    d.rounded_rectangle((42,42,size[0]-42,size[1]-42),radius=38,outline=gold,width=5)
    if kind=="story":
        centered(d,"EL ARTE DE EMPRENDER",105,font(BOLD,44),navy)
        centered(d,book["title"],190,font(BOLD,40),navy)
        fit_cover(im,cover,top,cover_h)
        if sequence==0:
            centered(d,"¿PENSASTE EN CREAR ALGO PROPIO?",1190,font(BOLD,36),navy)
            centered(d,"Empezá por aprender una técnica.",1290,font(FONT,32),navy)
        else:
            centered(d,"UNA GUÍA PARA DAR LOS PRIMEROS PASOS",1190,font(BOLD,34),navy)
            centered(d,book["content_angle"],1290,font(FONT,29),navy)
        d.rounded_rectangle((90,1510,990,1690),radius=34,fill=(255,211,54))
        centered(d,"ENCONTRÁ EL LIBRO",1555,font(BOLD,42),navy)
        centered(d,"EN EL ENLACE DE LA BIO",1615,font(BOLD,36),navy)
        centered(d,"Publicidad / enlace de afiliado",1725,font(FONT,22),navy)
        centered(d,"@vidapractica_hoy",1780,font(FONT,26),navy)
    else:
        headings=[
          ("UNA IDEA PUEDE EMPEZAR COMO HOBBY","Aprendé una técnica y conocé los materiales."),
          ("APRENDÉ EL PROCESO","Organizá tus materiales, tiempos e higiene."),
          ("PENSÁ EN LOS COSTOS","Planificá antes de producir y ofrecer."),
          ("CONSTRUÍ PASO A PASO","Una marca se desarrolla con práctica y constancia."),
          ("EL ARTE DE EMPRENDER","Conocé esta guía y la colección completa.")
        ]
        h,sub=headings[sequence%len(headings)]
        centered(d,h,90,font(BOLD,38),navy)
        fit_cover(im,cover,top,cover_h)
        centered(d,sub,940,font(FONT,31),navy)
        centered(d,"Encontrá el libro en el enlace de la bio.",1120,font(BOLD,29),gold)
        centered(d,"@vidapractica_hoy",1240,font(FONT,23),navy)
    out.parent.mkdir(parents=True,exist_ok=True); im.save(out,"JPEG",quality=94,optimize=True)
    return out

def make_original_audio(out,duration=20):
    # Cortina instrumental original, sintetizada localmente: sin voces ni música comercial.
    import math, struct, wave
    sr=22050; total=int(sr*duration); samples=[0.0]*total
    progression=[(48,[60,64,67]),(43,[59,62,67]),(45,[57,60,64]),(41,[57,60,65])]
    for step in range(int(duration/0.5)):
        bar=(step//4)%len(progression); root,chord=progression[bar]
        note=chord[step%3] + (12 if step%4==3 else 0)
        freq=440.0*2**((note-69)/12)
        start=int(step*0.5*sr); length=min(int(0.44*sr),total-start)
        for j in range(length):
            t=j/sr; env=math.exp(-7*t)*(1-math.exp(-90*t))
            tone=math.sin(2*math.pi*freq*t)+0.28*math.sin(2*math.pi*freq*2*t)
            samples[start+j]+=0.15*env*tone
    for bar,(root,chord) in enumerate(progression*3):
        start=int(bar*2*sr)
        if start>=total: break
        freq=440.0*2**((root-12-69)/12); length=min(2*sr,total-start)
        for j in range(length):
            t=j/sr; env=math.exp(-2.8*t)
            samples[start+j]+=0.10*env*math.sin(2*math.pi*freq*t)
    peak=max(max(samples),-min(samples),1e-9); gain=min(1.0,0.88/peak)
    out.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(out),"wb") as wav:
        wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(sr)
        frames=bytearray()
        for i,x in enumerate(samples):
            fade=min(1.0,i/(sr*0.5),(total-1-i)/(sr*1.0))
            frames.extend(struct.pack("<h",int(max(-1,min(1,x*gain*max(0,fade)))*32767)))
        wav.writeframes(frames)
    return out

def make_reel(book,out):
    still=out.with_suffix(".jpg")
    audio=out.with_suffix(".wav")
    make_graphic(book,"story",still,0)
    make_original_audio(audio,20)
    # Zoom suave + cortina instrumental original; sin voces ni material comercial.
    subprocess.run(["ffmpeg","-y","-loop","1","-i",str(still),"-i",str(audio),"-t","20","-vf",
      "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,zoompan=z='min(zoom+0.0005,1.08)':d=500:s=1080x1920:fps=25,format=yuv420p",
      "-map","0:v:0","-map","1:a:0","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac","-b:a","128k","-shortest","-movflags","+faststart",str(out)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    return out

def upload(path,kind,slot,day):
    cloud,key,secret=(os.environ[x] for x in ["CLOUDINARY_CLOUD_NAME","CLOUDINARY_API_KEY","CLOUDINARY_API_SECRET"])
    resource="video" if kind=="reel" else "image"
    params={"folder":f"vida-practica/amazon/{kind}","public_id":f"{day}_{slot}","overwrite":"true","timestamp":str(int(time.time()))}
    base="&".join(f"{k}={params[k]}" for k in sorted(params))+secret
    sig=hashlib.sha1(base.encode()).hexdigest()
    with path.open("rb") as f:
        r=requests.post(f"https://api.cloudinary.com/v1_1/{cloud}/{resource}/upload",
          data={**params,"api_key":key,"signature":sig},files={"file":(path.name,f)},timeout=(30,900))
    data=r.json()
    if not r.ok or not data.get("secure_url"): raise RuntimeError("Cloudinary rechazó el material: "+str(data.get("error",{})))
    return data["secure_url"]

def wait_container(cid,label,attempts=30):
    headers={"Authorization":f"Bearer {os.environ['INSTAGRAM_TOKEN']}"}
    for _ in range(attempts):
        r=requests.get(f"{GRAPH}/{cid}",params={"fields":"status_code"},headers=headers,timeout=60)
        data=r.json()
        if not r.ok or "error" in data: raise RuntimeError(f"Meta: {data.get('error',{}).get('message','error de procesamiento')}")
        if data.get("status_code")=="FINISHED": return
        if data.get("status_code") in ("ERROR","EXPIRED"): raise RuntimeError(f"Meta no procesó {label}.")
        time.sleep(10)
    raise RuntimeError(f"Tiempo agotado procesando {label}.")

def publish(kind,urls,book,cfg):
    token=os.environ["INSTAGRAM_TOKEN"]; headers={"Authorization":f"Bearer {token}"}
    acc=requests.get(f"{GRAPH}/{ACCOUNT_ID}",params={"fields":"id,username"},headers=headers,timeout=60).json()
    if str(acc.get("id"))!=ACCOUNT_ID or acc.get("username","").lower()!=USERNAME:
        raise RuntimeError("El token no corresponde a @vidapractica_hoy.")
    cta=cfg["cta"]; disclosure=cfg["disclosure"]
    hashtag_sets={
      "velas":["#VelasArtesanales","#CandleMaking","#EmprendedoresMexico","#LatinosEnUSA","#SmallBusinessUSA"],
      "jabones":["#JabonesArtesanales","#SoapMaking","#EmprendedoresMexico","#LatinosEnUSA","#SmallBusinessUSA"],
      "cosmetica-natural":["#CosmeticaNatural","#NaturalSkincare","#EmprendedoresMexico","#LatinosEnUSA","#SmallBusinessUSA"],
      "cosmetica-natural-ii":["#FormulacionCosmetica","#SkincareBusiness","#EmprendedoresMexico","#LatinosEnUSA","#SmallBusinessUSA"]
    }
    tags=" ".join(hashtag_sets.get(book["id"],["#HechoAMano","#DIYBusiness","#EmprendedoresMexico","#LatinosEnUSA","#SmallBusinessUSA"]))
    caption=f"{book['title']}\n\n{book['content_angle']}\nIdeas y aprendizaje para emprender desde casa, en México y en la comunidad latina de Estados Unidos.\n\n{cta}\n{disclosure}\n\n{tags}"
    if kind=="reel": params={"media_type":"REELS","video_url":urls[0],"caption":caption,"share_to_feed":"true"}
    elif kind=="story": params={"media_type":"STORIES","image_url":urls[0]}
    else:
        child_ids=[]
        for url in urls:
            x=requests.post(f"{GRAPH}/{ACCOUNT_ID}/media",data={"image_url":url,"is_carousel_item":"true"},headers=headers,timeout=90).json()
            if not x.get("id"): raise RuntimeError("Meta no creó una lámina del carrusel: "+str(x.get("error",{})))
            wait_container(x["id"],"lámina"); child_ids.append(x["id"])
        params={"media_type":"CAROUSEL","children":",".join(child_ids),"caption":caption}
    created=requests.post(f"{GRAPH}/{ACCOUNT_ID}/media",data=params,headers=headers,timeout=120).json()
    if not created.get("id"): raise RuntimeError("Meta no creó el contenedor: "+str(created.get("error",{})))
    wait_container(created["id"],"publicación")
    result=requests.post(f"{GRAPH}/{ACCOUNT_ID}/media_publish",data={"creation_id":created["id"]},headers=headers,timeout=120).json()
    if not result.get("id"): raise RuntimeError("Meta no confirmó la publicación: "+str(result.get("error",{})))
    return str(result["id"])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--slot",required=True)
    p.add_argument("--date",default=datetime.now(TZ).date().isoformat())
    p.add_argument("--dry-run",action="store_true")
    p.add_argument("--publish-now",action="store_true",help="Publica el Reel Amazon ahora, fuera del día habitual; solo para ejecución manual confirmada.")
    p.add_argument("--state-slot",help="Clave exclusiva para el historial persistente; evita colisiones con slots de Hotmart.")
    a=p.parse_args()
    cfg=json.loads(CONFIG.read_text(encoding="utf-8"))
    day=date.fromisoformat(a.date)
    kind=kind_for_slot(a.slot,cfg)
    if a.publish_now and kind!="reel": raise RuntimeError("--publish-now solo permite publicar un Reel Amazon.")
    is_due=cfg.get("enabled") and (due(a.slot,day,cfg) or a.publish_now)
    output=os.getenv("GITHUB_OUTPUT")
    if output:
        with open(output,"a",encoding="utf-8") as f: f.write(f"due={'true' if is_due and not a.dry_run else 'false'}\n")
    if not is_due and not a.dry_run:
        print("AMAZON_NO_DUE: el slot queda para la línea habitual.")
        return
    if a.dry_run:
        kind=kind_for_slot(a.slot,cfg)
        if kind is None:
            print(f"DRY_RUN_SKIPPED: {a.slot} no es un formato Amazon habilitado; no se genera contenido.")
            return
        book=cfg["books"][0]
        work=ROOT/"build"/"amazon-preview"; work.mkdir(parents=True,exist_ok=True)
        if kind=="reel": files=[make_reel(book,work/f"{a.date}-{a.slot}.mp4")]
        elif kind=="story": files=[make_graphic(book,"story",work/f"{a.date}-{a.slot}.jpg")]
        else: files=[make_graphic(book,"carousel",work/f"{a.date}-{a.slot}-{i}.jpg",i) for i in range(5)]
        print(f"DRY_RUN_OK: {kind}; {len(files)} archivo(s) generado(s); sin Cloudinary, reservas ni publicación.")
        for f in files: print(f"ASSET: {f.relative_to(ROOT)} ({f.stat().st_size} bytes)")
        return
    required=["GITHUB_TOKEN","GITHUB_REPOSITORY","CLOUDINARY_CLOUD_NAME","CLOUDINARY_API_KEY","CLOUDINARY_API_SECRET","INSTAGRAM_TOKEN"]
    missing=[x for x in required if not os.getenv(x)]
    if missing: raise RuntimeError("Faltan secretos: "+", ".join(missing))
    store=GitHubState(os.environ["GITHUB_REPOSITORY"],os.environ["GITHUB_TOKEN"])
    state,sha=store.load()
    state_slot=a.state_slot or a.slot
    key=f"{a.date}:{state_slot}"
    if key in state.get("reservations",{}): raise RuntimeError(f"El slot ya tiene reserva; no se reintenta: {key}")
    # Rota libros usando únicamente publicaciones de la línea Amazon.
    previous=[x for x in state.get("publications",[]) if str(x.get("asset","")).startswith("amazon:")]
    book=cfg["books"][len(previous)%len(cfg["books"])]
    kind=kind_for_slot(a.slot,cfg)
    if kind is None:
        print("AMAZON_NO_DUE: el slot no corresponde a un formato Amazon habilitado.")
        return
    work=ROOT/"build"/"amazon"; work.mkdir(parents=True,exist_ok=True)
    if kind=="reel":
        files=[make_reel(book,work/f"{a.date}-{a.slot}.mp4")]
    elif kind=="story":
        story_items=cfg["cadence"]["stories"]
        story_index=next((i for i,x in enumerate(story_items) if x["slot"]==a.slot),0)
        files=[make_graphic(book,"story",work/f"{a.date}-{a.slot}.jpg",story_index)]
    else:
        files=[make_graphic(book,"carousel",work/f"{a.date}-{a.slot}-{i}.jpg",i) for i in range(5)]
    urls=[upload(f,kind,a.slot,a.date) for f in files]
    reservation={"key":key,"date":a.date,"slot":state_slot,"kind":kind,"asset_index":len(previous),"asset":"amazon:"+book["id"],"status":"reserved","media_id":None}
    state.setdefault("reservations",{})[key]=reservation
    # No tocar last_index: pertenece a la rotación diaria de Hotmart.
    store.save(state,sha)
    print("RESERVA AMAZON GUARDADA: "+reservation["key"])
    media_id=publish(kind,urls,book,cfg)
    fresh,fresh_sha=store.load(); mark_published(fresh,key,media_id); store.save(fresh,fresh_sha)
    print(f"PUBLICACION AMAZON CONFIRMADA: {kind} | {book['title']} | Instagram ID {media_id}")

if __name__=="__main__":
    try: main()
    except Exception as e:
        print("ERROR AMAZON: "+str(e),file=sys.stderr); sys.exit(1)
