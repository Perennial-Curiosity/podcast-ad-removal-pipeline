# Exp 25 eval driver. <=4 concurrent jobs, 1 BLAS thread each, no Whisper (cached transcripts).
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 WHISPER_LOCAL_ONLY=1
E=/workspace/wt-mp3-eval; P=$E/new_68b99f6_run_pipeline.py; O=/workspace/podcast-ad-removal-pipeline/eval_work/owner
sb(){ lab=$1; shift; (cd /workspace/sb25 && env "$@" /workspace/pad-venv/bin/python run_sb.py $P $lab > $E/sb_$lab.txt 2>&1); }
own(){ lab=$1; shift; [ -f $O/ab_$lab.json ] || (cd /workspace/wt-pr9/eval/owner_ab && env "$@" /workspace/pad-venv/bin/python owner_ab.py $P $lab > $E/owner_$lab.log 2>&1); }
( own mp3_off X=1; own mp3 PAD_MP3_SPLICE_SNAP=1; own mp3_single PAD_MP3_SPLICE_SNAP=1 PAD_MP3_SPLICE_SINGLE_W=30; own mp3_nogate PAD_MP3_SPLICE_SNAP=1 PAD_MP3_SPLICE_MAX_PER_H=1e9; echo done > $E/owner.done ) &
( sb mp3_off X=1; sb mp3_nogate PAD_MP3_SPLICE_SNAP=1 PAD_MP3_SPLICE_MAX_PER_H=1e9 ) &
sb mp3 PAD_MP3_SPLICE_SNAP=1 &
sb mp3_single PAD_MP3_SPLICE_SNAP=1 PAD_MP3_SPLICE_SINGLE_W=30 &
wait; echo done > $E/all.done
