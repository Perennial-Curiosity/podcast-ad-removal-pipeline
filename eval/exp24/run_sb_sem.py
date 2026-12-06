"""SB25 detector-path driver (mirrors harness/ab_detect.py baseline: sponsors=desc+Patreon,
silences min_dur 0.8, ID3 chapters if readable, no own_domains kwarg).
usage: run_sb.py PIPE LABEL [ep-substring ...]; writes out/LABEL/<ep>.json, logs to out/LABEL/<ep>.log"""
import os, sys, json, importlib.util, contextlib, io, time
os.environ['WHISPER_LOCAL_ONLY']='1'
pipe,label=sys.argv[1],sys.argv[2]; want=sys.argv[3:]
spec=importlib.util.spec_from_file_location('rp_sb',pipe); rp=importlib.util.module_from_spec(spec)
sys.modules['rp_sb']=rp; spec.loader.exec_module(rp)
ABL=set(filter(None,os.environ.get('ABL','').split(',')))
_id4=lambda w,nw,s,b,*a,**k:b
if 'nosplit' in ABL: rp._split_glued_midrolls=lambda w,nw,b,**k:b
if 'nogrow' in ABL: rp._grow_confirmed_fragments=lambda w,nw,s,b,**k:b
if 'nopod' in ABL: rp._merge_lexical_pods=lambda b,**k:b
if 'nosnap' in ABL: rp._snap_block_edges=lambda w,nw,s,b,sp:b
if 'noextlead' in ABL: rp._extend_edge_through_leading_gap=lambda b,w,nw:b
if 'norecheck' in ABL: rp._final_floor_recheck=lambda b,p,d:b
if 'noorphan' in ABL: rp._method_brand_orphan=lambda w,sp,si:[]
if 'noedge' in ABL: rp._method_edge_adlike=lambda w,si:[]
if 'edge30' in ABL: rp.EDGE_MIN_AD_LEN=30
if 'semout' in ABL:
    _se=rp._semantic_edges
    def _semout(blocks,*a,**k):
        new=_se(blocks,*a,**k)
        return [(min(b[0],n[0]),max(b[1],n[1]))+tuple(n[2:]) for b,n in zip(sorted(blocks),new)]
    rp._semantic_edges=_semout
E=json.load(open('harness/episodes.json')); out=f'out/{label}'; os.makedirs(out,exist_ok=True)
PAT={"label":"Patreon","variants":{"patreon","patreon.com"}}
ids=sorted(i for i in E if os.path.exists(f'ep/{i}/transcript.json'))
for i in ids:
    if want and not any(w in i for w in want): continue
    if os.path.exists(f'{out}/{i}.json'): continue
    if os.environ.get('SEM_HEADDIR'): os.environ['PAD_SEMANTIC_HEAD']=f"{os.environ['SEM_HEADDIR']}/head_{E[i]['show']}.json"
    t=json.load(open(f'ep/{i}/transcript.json')); words=[tuple(w[:3]) for w in t['words']]
    mp3=f'ep/{i}/original.mp3'; d=f'ep/{i}'
    sp=rp.extract_sponsors(E[i].get('description','')) + [dict(PAT)]
    with contextlib.redirect_stdout(io.StringIO()):
        sil=rp.find_silences(mp3,d,min_dur=0.8)
    try: ch=rp._merge_chapters([(ms/1000.0,tt) for ms,tt in rp.read_chapters(mp3)],[])
    except Exception: ch=[]
    buf=io.StringIO(); t0=time.time()
    with contextlib.redirect_stdout(buf):
        blocks,sus=rp.detect_ad_blocks(words,sp,sil,mp3,ch)
    open(f'{out}/{i}.log','w').write(buf.getvalue())
    json.dump({'episode':i,'duration':t['duration'],'blocks':[[float(b[0]),float(b[1]),b[2] if len(b)>2 else ''] for b in blocks]},open(f'{out}/{i}.json','w'))
    print(i[:40],len(blocks),round(time.time()-t0),flush=True)
