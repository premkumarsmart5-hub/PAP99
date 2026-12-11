# Independent reference (written from the published formulas, not from the app code)
import json, math, random
random.seed(7)
c=[1.10000]; 
for _ in range(499): c.append(round(c[-1]+random.gauss(0,0.0002),5))
o=[c[0]]+c[:-1]
h=[round(max(a,b)+abs(random.gauss(0,0.0001)),5) for a,b in zip(o,c)]
l=[round(min(a,b)-abs(random.gauss(0,0.0001)),5) for a,b in zip(o,c)]
def alma(src,n,off,sig):
    m=math.floor(0)+off*(n-1); s=n/sig; out=[None]*len(src)
    for j in range(n-1,len(src)):
        win=src[j-n+1:j+1]   # oldest .. newest
        ws=[math.exp(-((k-m)**2)/(2*s*s)) for k in range(n)]
        out[j]=sum(w*x for w,x in zip(ws,win))/sum(ws)
    return out
def chop(h,l,c,n):
    out=[None]*len(c)
    for j in range(n,len(c)):
        trs=[max(h[q]-l[q],abs(h[q]-c[q-1]),abs(l[q]-c[q-1])) for q in range(j-n+1,j+1)]
        rng=max(h[j-n+1:j+1])-min(l[j-n+1:j+1])
        out[j]=100*math.log10(sum(trs)/rng)/math.log10(n) if rng>0 else None
    return out
json.dump({"o":o,"h":h,"l":l,"c":c,"f":alma(c,9,0.85,6),"s":alma(c,10,0.85,6),"ch":chop(h,l,c,2)},open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)),"alma_chop_ref.json"),"w"))
print("ref ok")
