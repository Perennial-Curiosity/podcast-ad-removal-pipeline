"""Pipeline's _bumper_runs + _bumper_straddle_snap applied to mb-v3 DAI predictions."""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _paths import *  # noqa
import run_pipeline as rp
LIBMAP = sys.argv[1]; sys.argv = sys.argv[:1]
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snap_sim.py')).read().replace("\nrun_all()\n", "\n").replace("if __name__ == '__main__':", "if False:"))
os.environ['PAD_BUMPER_LIBRARY_MAP'] = LIBMAP
base = {sl: [(b[0], b[1]) for b in pred[sl]['blocks']] for sl in slugs}
sb = {}; cpu = dur = 0
for sl in slugs:
    t0 = os.times(); R = rp._bumper_runs(gtj[sl]["audio"]); t1 = os.times(); cpu += (t1.user + t1.system + t1.children_user + t1.children_system) - (t0.user + t0.system + t0.children_user + t0.children_system)
    dur += runs[sl]['dur']
    sb[sl] = [tuple(b[:2]) for b in rp._bumper_straddle_snap(base[sl], R)]
print(line('baseline', score(base, '')[0])); print(line('pipeline ' + os.path.basename(LIBMAP), score(sb, '')[0]))
print(f'CPU (target features + self + library match) {cpu:.1f}s for {dur/3600:.2f} h -> {cpu/(dur/3600):.1f} CPU-s/audio-h')
