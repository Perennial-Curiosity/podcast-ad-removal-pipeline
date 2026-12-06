"""Exp 24 step 0: MP3 container/codec structure probe (no decode).
Parses MPEG audio frame headers + Layer III side info; reports structural events with times.
usage: mp3probe.py file.mp3 -> json to stdout"""
import sys, json, struct
BR = {(1,3):[0,32,40,48,56,64,80,96,112,128,160,192,224,256,320],
      (2,3):[0,8,16,24,32,40,48,56,64,80,96,112,128,144,160]}
SR = {3:[44100,48000,32000], 2:[22050,24000,16000], 0:[11025,12000,8000]}
def skip_id3(b, o):
    if b[o:o+3]==b'ID3':
        sz=(b[o+6]&127)<<21|(b[o+7]&127)<<14|(b[o+8]&127)<<7|(b[o+9]&127)
        return o+10+sz+(10 if b[o+5]&0x10 else 0), sz
    return o, 0
class Bits:
    def __init__(s,b,o): s.b=b; s.p=o*8
    def get(s,n):
        v=0
        for _ in range(n):
            v=(v<<1)|((s.b[s.p>>3]>>(7-(s.p&7)))&1); s.p+=1
        return v
def parse_hdr(b,o):
    if o+4>len(b) or b[o]!=0xFF or (b[o+1]&0xE0)!=0xE0: return None
    ver=(b[o+1]>>3)&3; lay=(b[o+1]>>1)&3; prot=not(b[o+1]&1)
    bri=(b[o+2]>>4)&15; sri=(b[o+2]>>2)&3; pad=(b[o+2]>>1)&1; ch=(b[o+3]>>6)&3
    if ver==1 or lay!=1 or bri in (0,15) or sri==3: return None
    v=1 if ver==3 else 2
    br=BR[(v,3)][bri]*1000; sr=SR[ver][sri]
    spf=1152 if v==1 else 576
    flen=(144 if v==1 else 72)*br//sr+pad
    return dict(ver=ver,v=v,br=br,sr=sr,pad=pad,ch=ch,prot=prot,flen=flen,spf=spf)
def probe(path):
    b=open(path,'rb').read(); o,_=skip_id3(b,0)
    ev=[]; t=0.0; prev=None; pos=0; end_prev=0; nfr=0; mdbs=[]; first=True
    while o+4<=len(b):
        h=parse_hdr(b,o)
        if h is None or (o+h['flen']<len(b)-4 and parse_hdr(b,o+h['flen']) is None and o+h['flen']<len(b)-128):
            # resync
            if b[o:o+3]==b'ID3':
                o2,sz=skip_id3(b,o); ev.append(dict(t=round(t,3),kind='mid_id3',bytes=sz)); o=o2; continue
            if b[o:o+3]==b'TAG' and len(b)-o==128: break
            j=o+1
            while j+4<=len(b):
                hh=parse_hdr(b,j)
                if hh and j+hh['flen']+4<=len(b) and parse_hdr(b,j+hh['flen']): break
                j+=1
            if j+4>len(b): break
            ev.append(dict(t=round(t,3),kind='resync',junk_bytes=j-o)); o=j; continue
        mono=h['ch']==3; si=(17 if mono else 32) if h['v']==1 else (9 if mono else 17)
        hs=4+(2 if h['prot'] else 0)
        bs=Bits(b,o+hs)
        if h['v']==1:
            mdb=bs.get(9); bs.get(5 if mono else 3); bs.get(4*(1 if mono else 2)); ngr=2
        else:
            mdb=bs.get(8); bs.get(1 if mono else 2); ngr=1
        nch=1 if mono else 2; p23=0
        for g in range(ngr):
            for c in range(nch):
                p23+=bs.get(12); bs.get(9); bs.get(8); bs.get(4 if h['v']==1 else 9)
                ws=bs.get(1)
                if ws: bs.get(2); bs.get(1); bs.get(10); bs.get(9)
                else: bs.get(15); bs.get(4); bs.get(3)
                if h['v']==1: bs.get(3)
                else: bs.get(2)
        payload=h['flen']-hs-si
        # Xing/Info/LAME tag frame
        tag=b[o+hs+si:o+hs+si+4]
        if tag in (b'Xing',b'Info') and nfr>0: ev.append(dict(t=round(t,3),kind='mid_xing_info',tag=tag.decode()))
        if prev is not None:
            for k in ('sr','ch','ver'):
                if h[k]!=prev[k]: ev.append(dict(t=round(t,3),kind='hdr_change',field=k,a=prev[k],b=h[k]))
            if h['br']!=prev['br']: ev.append(dict(t=round(t,3),kind='br_change',a=prev['br'],b=h['br']))
        start=pos-mdb; used=(p23+7)//8
        if nfr>0 and start<end_prev and tag not in (b'Xing',b'Info'):
            ev.append(dict(t=round(t,3),kind='reservoir_overlap',over=end_prev-start,mdb=mdb))
        if mdb==0 and nfr>0 and len(mdbs)>=20 and sum(mdbs[-20:])/20>40:
            ev.append(dict(t=round(t,3),kind='mdb_reset',prev_mean=round(sum(mdbs[-20:])/20,1)))
        if p23==0 and tag not in (b'Xing',b'Info'): ev.append(dict(t=round(t,3),kind='empty_frame'))
        if tag not in (b'Xing',b'Info'): end_prev=max(end_prev,start+used)
        mdbs.append(mdb); pos+=payload; prev=h; nfr+=1
        t+=h['spf']/h['sr']; o+=h['flen']
    return dict(file=path,frames=nfr,duration=round(t,3),sr=prev['sr'] if prev else None,events=ev)
if __name__=='__main__':
    r=probe(sys.argv[1]); json.dump(r,sys.stdout)
