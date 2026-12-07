# Tables generated from the CSV files

## Instances

| density | n | mean achieved density | mean conflict edges | instances | mean DSATUR slots |
|---|---|---|---|---|---|
| sparse | 20 | 0.0863 | 16.4 | 5 | 5 |
| sparse | 50 | 0.0784 | 96 | 5 | 5.2 |
| sparse | 100 | 0.0728 | 360.6 | 5 | 5 |
| sparse | 200 | 0.0613 | 1219.8 | 5 | 6 |
| sparse | 500 | 0.0527 | 6573 | 5 | 10.2 |
| sparse | 1000 | 0.0514 | 25671.2 | 4 | 16 |
| medium | 20 | 0.301 | 57.2 | 5 | 5.2 |
| medium | 50 | 0.237 | 290.2 | 5 | 6.2 |
| medium | 100 | 0.206 | 1020 | 5 | 9 |
| medium | 200 | 0.209 | 4165.4 | 5 | 14.4 |
| medium | 500 | 0.201 | 25125 | 5 | 27.2 |
| dense | 20 | 0.552 | 104.8 | 5 | 6.2 |
| dense | 50 | 0.514 | 630.2 | 5 | 11.2 |
| dense | 100 | 0.508 | 2516.6 | 5 | 18.8 |
| dense | 200 | 0.505 | 10041.6 | 5 | 32 |
| dense | 500 | 0.502 | 62664 | 2 | 65 |


### Median runtime, s (finished runs; * some timed out, T/O all timed out, skip = skip rule) - sparse (target density 0.05)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 4.72e-05 | 2.61e-05 | 0.000293 | 0.0456 | 0.000516 | 0.258 |
| 50 | 0.000168 | 5.25e-05 | 0.00178 | 0.093 | 0.00917 | 0.391 |
| 100 | 0.00055 | 0.00011 | 0.0315 | 8.41 | 9.04 | 0.638 |
| 200 | 0.00199 | 0.000263 | 1.55* | T/O | 28.2 | 1.12 |
| 500 | 0.02 | 0.001 | T/O | skip | 15 | 3.97 |
| 1000 | 0.0549 | 0.0035 | skip | skip | 37.3 | 7.14 |


### Median runtime, s (finished runs; * some timed out, T/O all timed out, skip = skip rule) - medium (target density 0.2)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 5.36e-05 | 3.29e-05 | 0.000787 | 0.07 | 2.66 | 0.271 |
| 50 | 0.000207 | 7.41e-05 | 0.00317 | 0.511 | 2.56 | 0.443 |
| 100 | 0.000734 | 0.000229 | T/O | T/O | 13.3 | 0.927 |
| 200 | 0.00269 | 0.000496 | skip | skip | 14.5 | 1.84 |
| 500 | 0.0147 | 0.00212 | skip | skip | 33.6 | 4.04 |


### Median runtime, s (finished runs; * some timed out, T/O all timed out, skip = skip rule) - dense (target density 0.5)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 6.24e-05 | 3.42e-05 | 0.000388 | 0.0538 | 1.49 | 0.274 |
| 50 | 0.000266 | 0.000101 | 0.0292 | 5.64 | 6.32 | 0.599 |
| 100 | 0.000939 | 0.000284 | T/O | T/O | 15.2 | 1.34 |
| 200 | 0.00577 | 0.000886 | skip | skip | 23.9 | 2.64 |
| 500 | 0.0258 | 0.0061 | skip | skip | 48.1* | 4.68 |


### Solved rate (exact: optimum proved in time; others: matched the best known slots) - sparse (target density 0.05)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 0 | 0 | 1 | 1 | 1 | 0.18 |
| 50 | 0 | 0 | 1 | 1 | 1 | 0 |
| 100 | 0 | 0 | 1 | 1 | 0 | 0 |
| 200 | 0 | 0 | 0.2 | 0 | 0.76 | 0.06 |
| 500 | 0 | 0 | 0 | 0 | 0.82 | 0.78 |
| 1000 | 0 | 0 | 0 | 0 | 0.975 | 0 |


### Solved rate (exact: optimum proved in time; others: matched the best known slots) - medium (target density 0.2)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 0.4 | 0.4 | 1 | 1 | 0.9 | 0.4 |
| 50 | 0.4 | 0.2 | 1 | 1 | 0.68 | 0.64 |
| 100 | 0 | 0 | 0 | 0 | 0.84 | 0.22 |
| 200 | 0 | 0 | 0 | 0 | 1 | 0.04 |
| 500 | 0 | 0 | 0 | 0 | 0.977 | 0 |


### Solved rate (exact: optimum proved in time; others: matched the best known slots) - dense (target density 0.5)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 0.8 | 0.4 | 1 | 1 | 1 | 1 |
| 50 | 0 | 0 | 1 | 1 | 1 | 0.52 |
| 100 | 0 | 0 | 0 | 0 | 0.82 | 0.06 |
| 200 | 0 | 0 | 0 | 0 | 0.54 | 0 |
| 500 | 0 | 0 | 0 | 0 | 0.385 | 0 |


### Mean gap to the best known slot count, % - sparse (target density 0.05)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 25 | 25 | 0 | 0 | 0 | 20.5 |
| 50 | 30 | 25 | 0 | 0 | 0 | 25 |
| 100 | 25 | 35 | 0 | 0 | 25 | 25 |
| 200 | 20 | 40 | 16 | 20 | 4.8 | 18.8 |
| 500 | 16.1 | 36.7 | 6.94 | - | 2.25 | 2.72 |
| 1000 | 14.3 | 30.4 | - | - | 0.179 | 7.14 |


### Mean gap to the best known slot count, % - medium (target density 0.2)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 20 | 15 | 0 | 0 | 2.5 | 15 |
| 50 | 11.3 | 14.7 | 0 | 0 | 6.4 | 7.2 |
| 100 | 25.4 | 36.8 | 11.4 | 25.4 | 2.29 | 11.1 |
| 200 | 20 | 30 | - | - | 0 | 8.17 |
| 500 | 18.3 | 30.4 | - | - | 0.101 | 12.5 |


### Mean gap to the best known slot count, % - dense (target density 0.5)

| n | dsatur | ldf | backtracking | milp | tabu | anneal |
|---|---|---|---|---|---|---|
| 20 | 3.33 | 10 | 0 | 0 | 0 | 0 |
| 50 | 16.7 | 26.9 | 0 | 0 | 0 | 5.02 |
| 100 | 23.8 | 31.6 | 11.9 | 23.8 | 1.2 | 8.07 |
| 200 | 27 | 34.2 | - | - | 1.84 | 14.5 |
| 500 | 22.6 | 27.4 | - | - | 1.31 | 19.2 |

## Ablation of the backtracking solver

| config | runs | finished | median_nodes | median_runtime_s | median_node_ratio | median_time_ratio |
|---|---|---|---|---|---|---|
| full | 21 | 21 | 242 | 0.0023 | 1 | 1 |
| bound_only | 21 | 12 | 1.142e+07 | 12.11 | 9623 | 1027 |
| no_branch_and_bound | 21 | 21 | 242 | 0.0029 | 1 | 0.9793 |
| no_degree_tiebreak | 21 | 21 | 552 | 0.0034 | 2.185 | 1.377 |
| no_forward_checking | 21 | 21 | 293 | 0.0052 | 1.11 | 1.645 |
| no_mrv | 21 | 21 | 628 | 0.0015 | 2.2 | 0.9643 |
| no_symmetry_breaking | 21 | 19 | 1053 | 0.0077 | 1 | 1.276 |
| with_ac3 | 21 | 21 | 194 | 0.0015 | 0.6892 | 0.8069 |


## Python vs C++ (medians over runs where both finished)

| algorithm | density | n | paired_runs | python_median_s | cpp_median_s | median_speedup | both_finished | python_timeouts | cpp_timeouts | same_slots_rate |
|---|---|---|---|---|---|---|---|---|---|---|
| backtracking | dense | 20 | 2 | 0.00042 | 0.00015 | 2.918 | 2 | 0 | 0 | 1 |
| backtracking | dense | 50 | 2 | 0.04383 | 0.0025 | 17.54 | 2 | 0 | 0 | 1 |
| backtracking | dense | 100 | 2 |  |  |  | 0 | 2 | 2 | 0 |
| backtracking | dense | 200 | 2 |  |  |  | 0 | 2 | 2 | 0 |
| backtracking | dense | 500 | 2 |  |  |  | 0 | 2 | 2 | 0 |
| backtracking | medium | 20 | 5 | 0.00079 | 0.00013 | 6.148 | 5 | 0 | 0 | 1 |
| backtracking | medium | 50 | 5 | 0.00317 | 0.00026 | 12.28 | 5 | 0 | 0 | 1 |
| backtracking | medium | 100 | 5 |  |  |  | 0 | 5 | 0 | 0.2 |
| backtracking | medium | 200 | 2 |  |  |  | 0 | 2 | 2 | 0 |
| backtracking | medium | 500 | 2 |  |  |  | 0 | 2 | 2 | 0 |
| backtracking | sparse | 20 | 5 | 0.00029 | 9e-05 | 2.934 | 5 | 0 | 0 | 1 |
| backtracking | sparse | 50 | 5 | 0.00178 | 0.00022 | 8.174 | 5 | 0 | 0 | 1 |
| backtracking | sparse | 100 | 5 | 0.0315 | 0.00141 | 22.33 | 5 | 0 | 0 | 1 |
| backtracking | sparse | 200 | 5 | 1.553 | 0.0514 | 30.21 | 1 | 4 | 2 | 0.6 |
| backtracking | sparse | 500 | 5 |  |  |  | 0 | 5 | 5 | 0.6 |
| backtracking | sparse | 1000 | 4 |  |  |  | 0 | 4 | 4 | 0 |
| tabu | dense | 20 | 20 | 1.766 | 0.04021 | 43.93 | 20 | 0 | 0 | 1 |
| tabu | dense | 50 | 20 | 3.148 | 0.04283 | 73.49 | 20 | 0 | 0 | 1 |
| tabu | dense | 100 | 20 | 18.08 | 0.1393 | 129.9 | 20 | 0 | 0 | 1 |
| tabu | dense | 200 | 20 | 26.21 | 0.1839 | 142.5 | 20 | 0 | 0 | 1 |
| tabu | dense | 500 | 13 | 48.11 | 0.4071 | 118.2 | 6 | 7 | 0 | 0.923 |
| tabu | medium | 20 | 50 | 2.662 | 0.05205 | 51.15 | 50 | 0 | 0 | 1 |
| tabu | medium | 50 | 50 | 2.563 | 0.04562 | 56.18 | 50 | 0 | 0 | 1 |
| tabu | medium | 100 | 50 | 13.26 | 0.123 | 107.9 | 50 | 0 | 0 | 1 |
| tabu | medium | 200 | 20 | 14.1 | 0.1158 | 121.8 | 20 | 0 | 0 | 1 |
| tabu | medium | 500 | 20 | 33.28 | 0.2797 | 119 | 20 | 0 | 0 | 1 |
| tabu | sparse | 20 | 50 | 0.00052 | 4e-05 | 5.157 | 50 | 0 | 0 | 1 |
| tabu | sparse | 50 | 50 | 0.00917 | 0.00023 | 40.05 | 50 | 0 | 0 | 1 |
| tabu | sparse | 100 | 50 | 9.043 | 0.1261 | 71.71 | 50 | 0 | 0 | 1 |
| tabu | sparse | 200 | 50 | 28.18 | 0.2689 | 104.8 | 50 | 0 | 0 | 1 |
| tabu | sparse | 500 | 50 | 14.97 | 0.1371 | 109.2 | 50 | 0 | 0 | 1 |
| tabu | sparse | 1000 | 40 | 37.27 | 0.3189 | 116.9 | 40 | 0 | 0 | 1 |


## Coloring instances with known optimum

| instance | known_optimum | solver | best_slots | worst_slots | median_runtime_s | statuses |
|---|---|---|---|---|---|---|
| myciel3 | 4 | anneal | 4 | 4 | 0.2652 | FEASIBLE |
| myciel3 | 4 | backtracking | 4 | 4 | 0.000209 | OPTIMAL |
| myciel3 | 4 | dsatur | 4 | 4 | 6.27e-05 | FEASIBLE |
| myciel3 | 4 | ldf | 4 | 4 | 2.4e-05 | FEASIBLE |
| myciel3 | 4 | milp | 4 | 4 | 0.05536 | OPTIMAL |
| myciel3 | 4 | tabu | 4 | 4 | 0.56 | FEASIBLE |
| myciel4 | 5 | anneal | 5 | 5 | 0.3062 | FEASIBLE |
| myciel4 | 5 | backtracking | 5 | 5 | 0.003687 | OPTIMAL |
| myciel4 | 5 | dsatur | 5 | 5 | 9.85e-05 | FEASIBLE |
| myciel4 | 5 | ldf | 5 | 5 | 3.24e-05 | FEASIBLE |
| myciel4 | 5 | milp | 5 | 5 | 0.9337 | OPTIMAL |
| myciel4 | 5 | tabu | 5 | 5 | 0.7347 | FEASIBLE |
| myciel5 | 6 | anneal | 6 | 6 | 0.4209 | FEASIBLE |
| myciel5 | 6 | backtracking | 6 | 6 | 3.12 | OPTIMAL |
| myciel5 | 6 | dsatur | 6 | 6 | 0.0002413 | FEASIBLE |
| myciel5 | 6 | ldf | 6 | 6 | 5.9e-05 | FEASIBLE |
| myciel5 | 6 | milp | 6 | 6 | 60.02 | TIMEOUT |
| myciel5 | 6 | tabu | 6 | 6 | 1.009 | FEASIBLE |
| myciel6 | 7 | anneal | 7 | 7 | 0.6274 | FEASIBLE |
| myciel6 | 7 | backtracking | 7 | 7 | 60 | TIMEOUT |
| myciel6 | 7 | dsatur | 7 | 7 | 0.0007172 | FEASIBLE |
| myciel6 | 7 | ldf | 7 | 7 | 0.000131 | FEASIBLE |
| myciel6 | 7 | milp | 7 | 7 | 59.87 | TIMEOUT |
| myciel6 | 7 | tabu | 7 | 7 | 1.394 | FEASIBLE |


## Density sweep: hardest density for backtracking

| n | density with the largest median node count | that median | timeouts | runs |
|---|---|---|---|---|
| 30 | 0.15 | 286 | 0 | 95 |
| 50 | 0.55 | 10038 | 0 | 95 |
