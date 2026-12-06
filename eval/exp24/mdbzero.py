"""Fast per-frame scan: times of mdb==0 frames following a frame with mdb>=T (encoder-restart signature), clustered."""
import sys, json
sys.path.insert(0, __file__.rsplit('/',1)[0]); import mp3probe as P
def frames(path):
    b=open(path,'rb').read(); o,_=P.skip_id3(b,0); t=0.0; out=[]; prev=None
    while o+4<len(b):
        h=P.parse_hdr(b,o)
        if not h:
            if b[o:o+3]==b'ID3': o,_=P.skip_id3(b,o); continue
            o+=1; continue
        hs=4+(2 if h['prot'] else 0); bb=b[o+hs:o+hs+2]
        mdb=((bb[0]<<1)|(bb[1]>>7)) if h['v']==1 else bb[0]
        out.append((t,mdb,h['br'],h['sr'],h['ch'])); t+=h['spf']/h['sr']; o+=h['flen']
    return out
def restarts(fr, T=100, gap=1.0):
    ev=[]
    for k in range(1,len(fr)):
        if fr[k][1]==0 and fr[k-1][1]>=T:
            if not ev or fr[k][0]-ev[-1]>gap: ev.append(round(fr[k][0],3))
    return ev
if __name__=='__main__':
    fr=frames(sys.argv[1]); ev=restarts(fr)
    print(json.dumps(dict(n_frames=len(fr),dur=fr[-1][0] if fr else 0,brs=sorted(set(f[2] for f in fr))[:6],restarts=ev)))
