"""Fase 1 (preparación): PDF escaneado -> n{i}.raw/.dim/.png (gris) + info.json.
- Salta páginas que no son braille (fotos, etc.): demasiado oscuras/grises.
- Detecta de qué lado están las anillas (2 agujeros redondos). Deben estar a la IZQUIERDA; si están a la derecha
  la página está girada 180° (típico de la cara trasera en escáneres de alimentador a doble cara): se gira.
- BORRA la franja de las anillas (hasta 11,5 % del ancho, ajustada a donde están los agujeros): ahí no hay braille y es donde el detector inventaba puntos.
  Si no se ven anillas (escaneo recortado) no borra nada.
Uso: python preparar.py entrada.pdf CARPETA_TRABAJO   (necesita pdfimages de poppler)
"""
import glob,json,os,subprocess,sys
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
FRANJA=0.115
def lado_anillas(a):
    """Devuelve (lado, ancho_franja_px) o (None,0) si no se ven anillas (p. ej. escaneo recortado)."""
    h,w=a.shape; lab,_=ndi.label(a<130); L=[];R=[]
    for i,sl in enumerate(ndi.find_objects(lab),1):
        y0,y1,x0,x1=sl[0].start,sl[0].stop,sl[1].start,sl[1].stop; bw,bh=x1-x0,y1-y0
        if not(0.008*w<bw<0.04*w and 0.008*w<bh<0.05*w and 0.6<bw/bh<1.8): continue
        if y0<0.03*h or y1>0.97*h or (lab[sl]==i).sum()/(bw*bh)<0.35: continue
        cx=(x0+x1)/2
        if cx<0.1*w: L.append((x0,x1))
        elif cx>0.9*w: R.append((x0,x1))
    if not L and not R: return None,0
    if len(R)>len(L): return 'R',int(min(FRANJA*w,(w-min(x0 for x0,x1 in R))+0.05*w))
    return 'L',int(min(FRANJA*w,max(x1 for x0,x1 in L)+0.05*w))
def aplanar(a):
    """Quita el degradado de luz (fotos con luz lateral): resta el fondo local y lo lleva a ~245."""
    from PIL import ImageFilter
    h,w=a.shape; k=max(1,w//200)
    pq=Image.fromarray(a).resize((w//k,h//k),Image.BILINEAR).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(12))
    bg=np.array(pq.resize((w,h),Image.BILINEAR),dtype=np.float32)
    return np.clip(a.astype(np.float32)-bg+245,0,255).astype(np.uint8)
def es_braille(a):
    # imágenes pequeñas o muy oscuras/grises = no son páginas; las láminas apaisadas llevan figuras rellenas (mucho negro) y se admiten hasta el 30 %
    return a.shape[1]>=1200 and (a<140).mean()<(0.30 if a.shape[1]>a.shape[0] else 0.06)
def main(pdf,work):
    os.makedirs(work,exist_ok=True); subprocess.run(['pdfimages','-j',pdf,os.path.join(work,'raw')],check=True)
    info={}
    for k,f in enumerate(sorted(glob.glob(os.path.join(work,'raw-*.jpg')))):
        a=np.array(Image.open(f).convert('L'),dtype=np.uint8); h,w=a.shape
        if not es_braille(a):
            a2=aplanar(a)       # fotos con luz lateral: el degradado parece 'página oscura'
            if es_braille(a2): a=a2; print('pagina',k,'luz desigual: fondo aplanado')
            else: print('pagina',k,'no es braille: se salta'); continue
        side,m=lado_anillas(a); girada=side=='R'
        if girada: a=np.ascontiguousarray(a[::-1,::-1])   # giro de 180°
        fondo=int(np.median(a[a>200])) if (a>200).any() else 250
        open(os.path.join(work,'n%d.nomask.raw'%k),'wb').write(a.tobytes())   # copia sin borrar franjas (para láminas giradas 90°)
        b=int(0.025*w); a[:,:b]=fondo; a[:,w-b:]=fondo   # bordes laterales (sombras, manchas del escáner): nunca hay braille a menos del 2,5 %
        if side: a[:,:m]=fondo      # sin anillas visibles (escaneo recortado) no se borra nada: el texto puede llegar al borde
        open(os.path.join(work,'n%d.raw'%k),'wb').write(a.tobytes()); json.dump([w,h],open(os.path.join(work,'n%d.dim'%k),'w'))
        Image.fromarray(a).save(os.path.join(work,'n%d.png'%k)); info[k]=dict(side=side or 'N',girada=bool(girada),w=w,h=h); print('pagina',k,'anillas',side or 'no se ven (no se borra nada)','-> girada 180°' if girada else '')
    json.dump(info,open(os.path.join(work,'info.json'),'w'))
if __name__=='__main__': main(*sys.argv[1:3])
