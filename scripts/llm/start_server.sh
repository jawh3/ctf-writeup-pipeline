#!/bin/bash
# Qwen3-32B-AWQ - Reduced memory footprint
# Lowered gpu_memory_utilization to 0.85 and context to 24k to fit

export VLLM_WORKER_MULTIPROC_METHOD=spawn
export PYTORCH_ALLOC_CONF=expandable_segments:True

echo "Starting vLLM Server (Qwen3-32B-AWQ, 24k Context)..."

vllm serve Qwen/Qwen3-32B-AWQ \
  --tensor-parallel-size 2 \
  --max-model-len 24576 \
  --gpu-memory-utilization 0.85 \
  --max-num-seqs 4 \
  --trust-remote-code \
  --port 8000
