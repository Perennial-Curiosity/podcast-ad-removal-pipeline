
### SB all-24
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 74/102 | 28 | 6.7 | 24.3% | 33.8% | 44.1 | +1.9/+2.5 |
| mp3_off | 74/102 | 28 | 6.7 | 24.3% | 33.8% | 44.1 | +1.9/+2.5 |
| mp3 | 74/102 | 28 | 4.8 | 29.1% | 39.9% | 39.1 | -0.2/+4.9 |
| mp3_single | 75/102 | 27 | 4.4 | 28.7% | 38.7% | 43.5 | +1.7/+5.8 |
| mp3_nogate | 73/102 | 29 | 5.0 | 29.5% | 39.7% | 43.5 | -1.3/+5.8 |
- mp3_off: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (6.7, 25.7); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp
- mp3: moved-edge {'moved': 12, 'closer': 10, 'farther': 2, 'lost_w1': 0, 'gained_w1': 8}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (4.8, 31.1); bootstrap 95% CI (episodes) d_median (-6.1, -0.2), d_within1s (1.89, 9.7) pp
- mp3_single: moved-edge {'moved': 22, 'closer': 15, 'farther': 7, 'lost_w1': 1, 'gained_w1': 9}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (3.9, 31.1); bootstrap 95% CI (episodes) d_median (-7.25, -0.3), d_within1s (0.63, 10.14) pp
- mp3_nogate: moved-edge {'moved': 17, 'closer': 10, 'farther': 7, 'lost_w1': 0, 'gained_w1': 8}; shared-label rescore (73 labels) median/<=1s (6.3, 26.0) -> (5.05, 31.5); bootstrap 95% CI (episodes) d_median (-6.15, 0.0), d_within1s (2.17, 10.16) pp

### stable-5
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
| mp3_off | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
| mp3 | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
| mp3_single | 17/23 | 6 | 4.4 | 8.8% | 17.6% | 30.8 | +3.1/-5.6 |
| mp3_nogate | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
- mp3_off: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (5.2, 17.6); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp
- mp3: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (5.2, 17.6); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp
- mp3_single: moved-edge {'moved': 3, 'closer': 2, 'farther': 1, 'lost_w1': 1, 'gained_w1': 0}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (4.35, 14.7); bootstrap 95% CI (episodes) d_median (-5.25, 0.0), d_within1s (-7.14, 0.0) pp
- mp3_nogate: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (5.2, 17.6); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp

### owner truth (17 ads)
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| mp3_off | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| mp3 | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| mp3_single | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| mp3_nogate | 15/17 | 5 | 5.63 | 30.0% | 36.7% | 27.0 | -9.45/+2.44 |

### SB all-24 per show (found/labels, FP, median, <=1s)
| show | pr14_main | mp3_off | mp3 | mp3_single | mp3_nogate |
|---|---|---|---|---|---|
| 99pi | 3/3, 0, 0.8, 83% | 3/3, 0, 0.8, 83% | 3/3, 0, 0.8, 83% | 3/3, 0, 0.8, 83% | 3/3, 0, 0.8, 83% |
| acquired | 1/4, 3, 29.6, 0% | 1/4, 3, 29.6, 0% | 1/4, 3, 29.6, 0% | 1/4, 3, 29.6, 0% | 1/4, 3, 29.6, 0% |
| huberman | 25/32, 8, 0.6, 58% | 25/32, 8, 0.6, 58% | 25/32, 8, 0.5, 74% | 25/32, 8, 0.5, 76% | 25/32, 8, 0.5, 74% |
| lex | 3/4, 1, 11.8, 0% | 3/4, 1, 11.8, 0% | 3/4, 1, 11.8, 0% | 3/4, 1, 11.8, 0% | 3/4, 1, 11.8, 0% |
| modern | 13/16, 3, 17.4, 4% | 13/16, 3, 17.4, 4% | 13/16, 3, 17.4, 4% | 13/16, 3, 17.4, 4% | 12/16, 4, 15.2, 4% |
| security | 21/26, 7, 10.8, 2% | 21/26, 7, 10.8, 2% | 21/26, 7, 10.8, 2% | 22/26, 6, 9.2, 0% | 21/26, 7, 10.8, 2% |
| unsubscribe | 4/5, 3, 4.8, 12% | 4/5, 3, 4.8, 12% | 4/5, 3, 4.8, 12% | 4/5, 3, 4.8, 12% | 4/5, 3, 19.1, 12% |
| vergecast | 4/12, 3, 33.8, 12% | 4/12, 3, 33.8, 12% | 4/12, 3, 36.3, 12% | 4/12, 3, 36.3, 12% | 4/12, 3, 36.3, 12% |

### owner by kind (recall, median, <=1s)
- inserted 7: pr14_main 5/7 11.17 40.0%; mp3_off 5/7 11.17 40.0%; mp3 5/7 11.17 40.0%; mp3_single 5/7 11.17 40.0%; mp3_nogate 5/7 6.13 40.0%
- host-read 10: pr14_main 10/10 3.0 25.0%; mp3_off 10/10 3.0 25.0%; mp3 10/10 3.0 25.0%; mp3_single 10/10 3.0 25.0%; mp3_nogate 10/10 5.34 25.0%
- owner mp3_off: moved 0; 
- owner mp3: moved 0; 
- owner mp3_single: moved 0; 
- owner mp3_nogate: moved 8; u286 dynamic e@1379.9: +16.63->+7.93; u286 dynamic s@1379.9: -0.42->+4.82; u286 host_read e@1966.8: -1.53->-39.56; u286 host_read s@1966.8: -6.87->-15.02; u286 dynamic e@2382.7: +11.04->+7.43; u286 dynamic s@2382.7: -11.31->-0.86; u286 host_read e@4011.8: +3.28->+10.09; u286 host_read s@4011.8: +1.16->-74.08
