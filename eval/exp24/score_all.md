
### SB all-24
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 74/102 | 28 | 6.7 | 24.3% | 33.8% | 44.1 | +1.9/+2.5 |
| sem_off | 74/102 | 28 | 6.7 | 24.3% | 33.8% | 44.1 | +1.9/+2.5 |
| sem_p8 | 75/102 | 27 | 7.2 | 18.7% | 27.3% | 45.3 | +1.5/+1.8 |
| sem_ml | 74/102 | 28 | 6.7 | 22.3% | 32.4% | 56.9 | +2.9/+1.4 |
| sem_p8out | 75/102 | 27 | 8.2 | 19.3% | 27.3% | 45.3 | +0.7/+2.6 |
- sem_off: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (6.7, 25.7); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp
- sem_p8: moved-edge {'moved': 42, 'closer': 16, 'farther': 26, 'lost_w1': 10, 'gained_w1': 3}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (7.1, 20.9); bootstrap 95% CI (episodes) d_median (0.0, 4.95), d_within1s (-10.14, 0.0) pp
- sem_ml: moved-edge {'moved': 37, 'closer': 16, 'farther': 21, 'lost_w1': 5, 'gained_w1': 1}; shared-label rescore (72 labels) median/<=1s (5.75, 26.4) -> (6.7, 23.6); bootstrap 95% CI (episodes) d_median (-2.85, 2.7), d_within1s (-5.36, 1.47) pp
- sem_p8out: moved-edge {'moved': 29, 'closer': 10, 'farther': 19, 'lost_w1': 9, 'gained_w1': 2}; shared-label rescore (74 labels) median/<=1s (6.7, 25.7) -> (7.6, 20.9); bootstrap 95% CI (episodes) d_median (0.1, 5.4), d_within1s (-9.74, 0.0) pp

### stable-5
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
| sem_off | 17/23 | 6 | 5.2 | 11.8% | 20.6% | 32.6 | +0.2/-5.6 |
| sem_p8 | 17/23 | 6 | 4.8 | 17.6% | 26.5% | 32.6 | +0.0/-5.0 |
| sem_ml | 17/23 | 6 | 5.4 | 14.7% | 23.5% | 32.6 | +0.9/-5.8 |
| sem_p8out | 17/23 | 6 | 4.8 | 17.6% | 26.5% | 32.6 | +0.0/-5.0 |
- sem_off: moved-edge {'moved': 0, 'closer': 0, 'farther': 0, 'lost_w1': 0, 'gained_w1': 0}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (5.2, 17.6); bootstrap 95% CI (episodes) d_median (0.0, 0.0), d_within1s (0.0, 0.0) pp
- sem_p8: moved-edge {'moved': 4, 'closer': 4, 'farther': 0, 'lost_w1': 0, 'gained_w1': 2}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (4.8, 23.5); bootstrap 95% CI (episodes) d_median (-1.35, 0.0), d_within1s (0.0, 18.18) pp
- sem_ml: moved-edge {'moved': 5, 'closer': 3, 'farther': 2, 'lost_w1': 0, 'gained_w1': 1}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (5.45, 20.6); bootstrap 95% CI (episodes) d_median (-0.75, 3.0), d_within1s (0.0, 13.64) pp
- sem_p8out: moved-edge {'moved': 4, 'closer': 4, 'farther': 0, 'lost_w1': 0, 'gained_w1': 2}; shared-label rescore (17 labels) median/<=1s (5.2, 17.6) -> (4.8, 23.5); bootstrap 95% CI (episodes) d_median (-1.35, 0.0), d_within1s (0.0, 18.18) pp

### owner truth (17 ads)
| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |
|---|---|---|---|---|---|---|---|
| pr14_main | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| sem_off | 15/17 | 5 | 3.59 | 30.0% | 43.3% | 20.7 | -4.93/+5.34 |
| sem_p8 | 15/17 | 5 | 8.1 | 20.0% | 26.7% | 20.7 | -0.90/+3.97 |
| sem_ml | 15/17 | 5 | 5.96 | 16.7% | 26.7% | 20.7 | -2.32/+4.70 |
| sem_p8out | 15/17 | 5 | 4.07 | 30.0% | 40.0% | 20.7 | -4.97/+6.17 |
