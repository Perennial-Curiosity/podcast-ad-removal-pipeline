import json, urllib.request, urllib.parse, re, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _paths import *  # noqa
import xml.etree.ElementTree as ET
SHOWS = {
 'indicator-is-it-time-to-reconsider-the-adjustable': 'The Indicator from Planet Money',
 'prof-g-markets-the-democrats-will-sweep-the-midterms-here-s-why': 'Prof G Markets',
 'the-daily-show-ears-edition-the-nvidia-honeypot-chinese-sexpionage-scandal-explained-kat': 'The Daily Show: Ears Edition',
 'science-vs-protein-maxxing-is-it-actually-bad-for-us': 'Science Vs',
 'throughline-why-does-everything-get-a-standing-ovation-now': 'Throughline',
 'radiolab-a-4-track-mind': 'Radiolab',
 'today_explained-elon-takes-the-l': 'Today, Explained',
 'up-first-from-npr-nvidia-s-future-trump-s-ties-to-huang-us-mediates-russia-ukr': 'Up First from NPR',
 'the-athletic-football-show-josh-allen-carson-wentz-wear-down-vikings-defense-bil': 'The Athletic Football Show',
 'crime-junkie-update-the-sodder-children': 'Crime Junkie',
}
gt = json.load(open(os.path.join(DAI, 'gt/gt.json')))
OUT = os.path.join(BUMPER, 'sibs'); os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': 'Mozilla/5.0 podcast-ad-eval'}
def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60).read()
N = int(sys.argv[1]) if len(sys.argv) > 1 else 2
res = {}
for slug, name in SHOWS.items():
    try:
        q = json.loads(get('https://itunes.apple.com/search?' + urllib.parse.urlencode({'term': name, 'media': 'podcast', 'limit': 3})))
        feed = q['results'][0]['feedUrl']
        root = ET.fromstring(get(feed))
        items = root.findall('./channel/item')
        title = gt[slug]['title'].lower()
        idx = next((i for i, it in enumerate(items) if (it.findtext('title') or '').strip().lower() == title.strip()), None)
        # neighbours of the target episode (closest in feed order), excluding it
        order = sorted([i for i in range(len(items)) if i != idx], key=lambda i: abs(i - (idx if idx is not None else 0)))
        got = []
        for i in order[:N]:
            it = items[i]; enc = it.find('enclosure')
            p = os.path.join(OUT, f'{slug}__sib{len(got)}.mp3')
            if not os.path.exists(p):
                subprocess.run(['curl', '-sSL', '-A', UA['User-Agent'], '-o', p, enc.get('url')], check=True, timeout=600)
            got.append({'path': p, 'title': it.findtext('title'), 'pub': it.findtext('pubDate')})
        res[slug] = {'feed': feed, 'collection': q['results'][0]['collectionName'], 'target_idx': idx, 'sibs': got}
        print(slug, res[slug]['collection'], idx, [g['title'] for g in got], flush=True)
    except Exception as e:
        print('FAIL', slug, e, flush=True)
json.dump(res, open(os.path.join(OUT, 'sibs.json'), 'w'), indent=1)
