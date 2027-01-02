"""Pipeline completo: PDF escaneado de braille -> PDF iluminado.
Uso: python herramientas/iluminar.py entrada.pdf salida.pdf [carpeta_trabajo]
Pasos: preparar (anillas) -> detectar (node) -> reglas de contexto (+) -> render -> PDF.
Imprime también el texto de cada página (la 1ª línea suele traer los números de página arriba a la derecha)."""
import json,os,subprocess,sys,tempfile
from PIL import Image
AQUI=os.path.dirname(os.path.abspath(__file__)); RAIZ=os.path.dirname(AQUI)
def run(c,**k): return subprocess.run(c,check=True,**k)
def main(pdf,salida,work=None):
    work=work or tempfile.mkdtemp(prefix='ilumina_'); os.makedirs(work,exist_ok=True)
    run([sys.executable,'-I',os.path.join(RAIZ,'fase1_puntos','preparar.py'),pdf,work])
    paginas=sorted(int(k) for k in json.load(open(os.path.join(work,'info.json'))))
    env=dict(os.environ,WORK=work)
    info=json.load(open(os.path.join(work,'info.json')))
    def detectar(i): return run(['node',os.path.join(RAIZ,'fase1_puntos','detectar_basico.js'),str(i)],env=env,capture_output=True,text=True)
    def dudosas(txt):
        t=txt.replace('\n','').replace(' ',''); return sum(c in '�●□' for c in t)/max(len(t),1) if len(t)>=12 else 1.0
    import numpy as np
    def poner(i,a):          # escribe la imagen de trabajo de la página y sus dimensiones
        H,W=a.shape; open(os.path.join(work,'n%d.raw'%i),'wb').write(np.ascontiguousarray(a).tobytes())
        json.dump([W,H],open(os.path.join(work,'n%d.dim'%i),'w')); info[str(i)]['w']=W; info[str(i)]['h']=H
    def leer_pie(i):
        """Lee la franja superior (pie en braille) sola: el relleno de puntos de las figuras distorsiona la medida del punto en la página completa."""
        W1,H1=json.load(open(os.path.join(work,'n%d.dim'%i))); a1=np.frombuffer(open(os.path.join(work,'n%d.raw'%i),'rb').read(),np.uint8).reshape(H1,W1).copy()
        fondo=int(np.median(a1[a1>200])) if (a1>200).any() else 250; a1[int(0.16*H1):,:]=fondo
        # agujeros negros de las anillas: su respuesta es enorme, sube el umbral relativo y el detector pierde puntos débiles del pie
        from scipy import ndimage as ndi
        lab,nl=ndi.label(a1<90)
        for sl,idx in zip(ndi.find_objects(lab),range(1,nl+1)):
            m=lab[sl]==idx; ar=int(m.sum()); hh,ww=m.shape
            if 500<ar<6000 and 0.6<ww/hh<1.7 and ar/(hh*ww)>0.6: a1[sl][m]=fondo
        cap=work.rstrip('/')+'_pie'; os.makedirs(cap,exist_ok=True)
        open(os.path.join(cap,'n%d.raw'%i),'wb').write(a1.tobytes()); json.dump([W1,H1],open(os.path.join(cap,'n%d.dim'%i),'w'))
        run(['node',os.path.join(RAIZ,'fase1_puntos','detectar_basico.js'),str(i)],env=dict(os.environ,WORK=cap),capture_output=True,text=True)
        f=os.path.join(work,'res%d.json'%i); d=json.load(open(f)); c=json.load(open(os.path.join(cap,'res%d.json'%i)))
        def mala(ls): 
            t=''.join(l['text'] for l in ls if l['y']<0.16*H1).replace(' ',''); return sum(c in '�●□' for c in t)/max(len(t),1) if len(t)>=8 else 1.0
        arriba=c['lines'] if mala(c['lines'])<mala(d['lines']) else d['lines']      # se queda con la lectura del pie que sale mejor
        arriba=[l for l in arriba if l['y']<0.16*H1 and sum(ch in '�●□' for ch in l['text'])<0.5*max(len(l['text'].replace(' ','')),1)]
        d['lines']=arriba+[l for l in d['lines'] if l['y']>=0.16*H1]; json.dump(d,open(f,'w'))
    ESPERADO=[('46',''),('123','L'),('12356','á'),('134','m'),('24','i'),('1345','n'),('1','a'),('',' '),('3456',''),('125','8'),('3','.')]   # "Lámina 8."
    def reparar_pie(l):
        """El pie de las láminas es siempre 'Lámina 8.N': si las celdas leídas solo tienen puntos de MENOS respecto a lo esperado, se completan."""
        c=l['cells']
        if len(c)<len(ESPERADO): return
        ok=0
        for x,(pat,ch) in zip(c,ESPERADO):
            if pat=='' : ok+= (x['pat']=='' ); continue
            if x['pat'] and set(x['pat'])<=set(pat): ok+=1
            else: return
        if ok<len(ESPERADO)-1: return
        for x,(pat,ch) in zip(c,ESPERADO):
            if pat: x['pat']=pat; x['ch']=ch; x['unsure']=False
        l['text']=''.join(x['ch'] for x in c)
    def filtrar_lamina(i):
        """En láminas (apaisadas) quita las 'líneas' que en realidad son el relleno de puntos de las figuras o ruido del borde."""
        f=os.path.join(work,'res%d.json'%i); d=json.load(open(f)); H1=info[str(i)]['h']; K=[]
        for l in d['lines']:
            if l['y']<0.16*H1: reparar_pie(l)
        for l in d['lines']:
            t=l['text'].replace(' ',''); 
            if not t: continue
            if l['y']<0.16*H1: K.append(l); continue            # pie / cabecera: se conserva
            if l['y']>0.93*H1: continue                           # borde inferior: ruido de la hoja de debajo
            palabras=[w for w in l['text'].split() if len(w)>=4 and w.isalpha() and any(c in 'aeiouáéíóúAEIOU' for c in w) and len(set(w.lower()))>=3 and 'cc' not in w.lower()]
            if not palabras: continue                              # relleno de figuras: no es texto
            K.append(l)
        d['lines']=K; json.dump(d,open(f,'w'))
    for i in paginas:
        r=detectar(i); sc=dudosas(r.stdout)
        # sin anillas detectadas, lectura mala o página apaisada: se prueba girada 180°, 90° y 270° y se queda con la mejor si la mejora es clara
        if info[str(i)].get('side')=='N' or sc>0.15 or info[str(i)]['w']>info[str(i)]['h']:
            W0,H0=json.load(open(os.path.join(work,'n%d.dim'%i))); a0=np.frombuffer(open(os.path.join(work,'n%d.raw'%i),'rb').read(),np.uint8).reshape(H0,W0)
            mejor=(sc,0,r)
            fm=os.path.join(work,'n%d.nomask.raw'%i)
            sin=np.frombuffer(open(fm,'rb').read(),np.uint8).reshape(H0,W0) if os.path.exists(fm) else a0   # sin franjas borradas: el pie de una lámina girada 90° queda en la franja de las anillas
            for k,nombre in ((2,'180°'),(1,'90° a la izquierda'),(3,'90° a la derecha')):
                poner(i,np.rot90(sin if k in (1,3) else a0,k)); r2=detectar(i); sc2=dudosas(r2.stdout)
                if sc2<mejor[0]: mejor=(sc2,k,r2)
            sc2,k,r2=mejor
            if k and sc2<0.5*sc and sc2<0.10:
                bb=np.rot90(sin if k in (1,3) else a0,k); poner(i,bb); Image.fromarray(np.ascontiguousarray(bb)).save(os.path.join(work,'n%d.png'%i)); r=detectar(i)
                print('pagina',i,'estaba girada: giro de',{2:'180°',1:'90° a la izquierda',3:'90° a la derecha'}[k],'(dudosas %.2f -> %.2f)'%(sc,sc2))
            else:
                poner(i,a0); r=detectar(i)
        # láminas apaisadas: el pie en braille debe quedar ARRIBA (los agujeros de las anillas arriba); si está abajo se gira 180°
        if info[str(i)]['w']>info[str(i)]['h']:
            W1,H1=json.load(open(os.path.join(work,'n%d.dim'%i))); d=json.load(open(os.path.join(work,'res%d.json'%i)))['dots']
            top=sum(1 for q in d if q[1]<0.16*H1); bot=sum(1 for q in d if q[1]>0.88*H1)
            if bot>=10 and bot>=2*top:
                a1=np.frombuffer(open(os.path.join(work,'n%d.raw'%i),'rb').read(),np.uint8).reshape(H1,W1); b1=np.rot90(a1,2)
                poner(i,b1); Image.fromarray(np.ascontiguousarray(b1)).save(os.path.join(work,'n%d.png'%i)); r=detectar(i)
                print('pagina',i,'lámina con el pie abajo: girada 180°')
            leer_pie(i)
            filtrar_lamina(i)
        print('--- pagina',i,r.stderr.strip()); print(r.stdout)
    json.dump(info,open(os.path.join(work,'info.json'),'w'))
    run([sys.executable,'-I',os.path.join(RAIZ,'fase3_contexto','reglas.py'),work])
    run([sys.executable,'-I',os.path.join(RAIZ,'fase3_contexto','numeracion.py'),work])
    ims=[]
    for i in paginas:
        jpg=os.path.join(work,'r%d.jpg'%i); run([sys.executable,'-I',os.path.join(RAIZ,'render','render.py'),work,str(i),jpg])
        im=Image.open(jpg).convert('RGB'); im.thumbnail((1700,2040)); ims.append(im)
    ims[0].save(salida,save_all=True,append_images=ims[1:],resolution=150); print('PDF:',salida)
if __name__=='__main__': main(*sys.argv[1:4])
