cd /workspace/wt-pr9/eval/owner_ab
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 WHISPER_LOCAL_ONLY=1
O=/workspace/podcast-ad-removal-pipeline/eval_work/owner
E=/workspace/wt-sem-eval
P=$E/new_8017d26_run_pipeline.py
X=/workspace/podcast-ad-removal-pipeline/eval_work/exp24
r(){ lab=$1; shift; [ -f $O/ab_$lab.json ] || env "$@" /workspace/pad-venv/bin/python owner_ab.py $P $lab > $E/owner_$lab.log 2>&1; }
r sem_off X=1
r sem_p8 PAD_SEMANTIC_EDGE=1 PAD_SEMANTIC_MODEL=/workspace/models/potion-base-8M PAD_SEMANTIC_HEAD=$X/heads_potion8m/head_unsubscribe.json
[ -f $X/heads_minilm/head_unsubscribe.json ] && r sem_ml PAD_SEMANTIC_EDGE=1 PAD_SEMANTIC_MODEL=/workspace/models/minilm-l6 PAD_SEMANTIC_HEAD=$X/heads_minilm/head_unsubscribe.json
echo OWNERDONE > $E/owner_sem.done
