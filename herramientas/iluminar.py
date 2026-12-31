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
        t=txt.replace('\n','').replace(' ',''); return sum(c in '�●□' for c in t)/max(len(t),1) if len(t)>=20 else 1.0
    for i in paginas:
        r=detectar(i); sc=dudosas(r.stdout)
        # sin anillas detectadas (o lectura muy mala) la página puede estar del revés: se prueba girada 180° y se queda la que se lee mejor
        if info[str(i)].get('side')=='N' or sc>0.15:
            import numpy as np
            fr=os.path.join(work,'n%d.raw'%i); W,H=json.load(open(os.path.join(work,'n%d.dim'%i)))
            orig=open(fr,'rb').read(); a=np.frombuffer(orig,np.uint8).reshape(H,W)
            open(fr,'wb').write(np.ascontiguousarray(a[::-1,::-1]).tobytes())
            r2=detectar(i); sc2=dudosas(r2.stdout)
            if sc2<0.5*sc and sc2<0.10:
                Image.fromarray(np.ascontiguousarray(a[::-1,::-1])).save(os.path.join(work,'n%d.png'%i)); r=r2
                print('pagina',i,'estaba del revés: girada 180° (dudosas %.2f -> %.2f)'%(sc,sc2))
            else:
                open(fr,'wb').write(orig); r=detectar(i)
        print('--- pagina',i,r.stderr.strip()); print(r.stdout)
    run([sys.executable,'-I',os.path.join(RAIZ,'fase3_contexto','reglas.py'),work])
    run([sys.executable,'-I',os.path.join(RAIZ,'fase3_contexto','numeracion.py'),work])
    ims=[]
    for i in paginas:
        jpg=os.path.join(work,'r%d.jpg'%i); run([sys.executable,'-I',os.path.join(RAIZ,'render','render.py'),work,str(i),jpg])
        im=Image.open(jpg).convert('RGB'); im.thumbnail((1700,2040)); ims.append(im)
    ims[0].save(salida,save_all=True,append_images=ims[1:],resolution=150); print('PDF:',salida)
if __name__=='__main__': main(*sys.argv[1:4])
