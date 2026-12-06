# Candidate episodes for held-out marking

Scanned 2026-12-05 (CT). For each feed I read the newest item, then downloaded its audio twice (two different
User-Agents, a few seconds apart, no cookies) and compared audio-stream md5 (`ffmpeg -map 0:a -c copy -f md5`) and duration.
**Differs** = the two downloads were not byte-identical audio, which is evidence of dynamic ad insertion (DAI) or per-request stitching.
**Identical** = no evidence either way (static ads, host-read ads, or the same fill both times). Feed URLs and titles below
come from the scan itself; "newest" will have moved on, so pick a recent episode yourself. Nothing here was checked for ad content
beyond the download diff. Two feeds (Stuff You Should Know, Stuff You Missed in History Class) returned HTTP 404 and are left out.
Shows already in the DAI study (Up First, Radiolab, Crime Junkie, Throughline, Brains On, Wow in the World, etc.) are not repeated here.

| show | genre | newest at scan | durations of 2 downloads (s) | 2 downloads | feed |
|---|---|---|---|---|---|
| The Daily | news | Jesse Eisenberg Is Riddled With Jewish Guilt. He Wishes He’d Earned It | 3842.1 / 3841.0 | **differs** | https://feeds.simplecast.com/Sl5CSM3S |
| Conan O'Brien Needs a Friend | comedy | Breaking Down the James Bond News with the Chill Chums | 2000.6 / 2021.3 | **differs** | https://feeds.simplecast.com/dHoohVNH |
| My Brother, My Brother and Me | comedy | MBMBaM 842: Good Luck Catching a Mountain Mime! | 3679.4 / 3679.4 | identical | https://feeds.simplecast.com/wjQvYtdl |
| Casefile True Crime | true crime | Case 359: Helen Bailey | 6331.1 / 6340.6 | **differs** | https://feeds.acast.com/public/shows/679acff465f74095106abfaa |
| Dateline NBC | true crime | Tate brothers in court. NY Times executive allegedly killed by in-laws | 2265.1 / 2249.4 | **differs** | https://podcastfeeds.nbcnews.com/HL4TzgYC |
| Armchair Expert | interview | Armchair Anonymous: Tiny Decision | 4020.9 / 4017.7 | **differs** | https://rss.art19.com/armchair-expert |
| Fresh Air | interview | Best Of: Inside the U.S. Treasury / Cookbook author Carla Lalli | 3217.7 / 3224.3 | **differs** | https://feeds.npr.org/381444908/podcast.xml |
| Pardon My Take | sports | Week 13 Picks And Preview, Jeff Passan Talking MLB Lockout, Chiefs Win | 10422.5 / 10437.6 | **differs** | https://mcsorleys.barstoolsports.com/feed/pardon-my-take |
| The Bill Simmons Podcast | sports | Part 2: A Rams Funeral, Why Rodgers Lost, the Dumbass Kings, the Mailb | 7535.4 / 7540.0 | **differs** | https://feeds.megaphone.fm/the-bill-simmons-podcast |
| Hard Fork | tech | Can A.I. Help You Get a Second Date? | 3845.0 / 3855.2 | **differs** | https://feeds.simplecast.com/6HKOhNgS |
| Accidental Tech Podcast | tech | 720: Suppose You Were Naked | 6610.6 / 6610.6 | identical | https://cdn.atp.fm/rss/public?wtvryzdm |
| Darknet Diaries | tech | 183: S1REN | 4058.2 / 4058.2 | identical | https://podcast.darknetdiaries.com |
| Freakonomics Radio | education | 698. Is Happiness the Wrong Goal? | 4034.0 / 4160.0 | **differs** | https://feeds.simplecast.com/Y8lFbOT4 |
| Welcome to Night Vale | fiction | 299 - A Summit of the Gods | 1756.7 / 1696.3 | **differs** | https://feeds.simplecast.com/byk9wCEi |
| Lore | fiction | Deeper Lore: 320 (15, 142, & 287) | 231.3 / 234.6 | **differs** | https://rss.libsyn.com/shows/65267/destinations/259905.xml |
| Radio Ambulante | non-English (Spanish) | See You Later, Alligator | 3490.6 / 3469.6 | **differs** | https://www.omnycontent.com/d/playlist/e73c998e-6e60-432f-8610-ae210140c5b1/b3c9b6e7-72ba-45c4-aff9-b1e7012d213b/092b66a8-4329-4183-bb12-b1e7012d216f/podcast.rss |

Gaps: no verified kids/education feed this round (the existing DAI set already has Brains On and Wow in the World).
Fiction: Lore's newest item at scan time was a short "Deeper Lore" bonus, so choose a regular episode.
Pardon My Take runs ~2.9 h; marking cost scales with length, so start with the shorter ones.
