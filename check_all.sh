#!/usr/bin/env bash
set -euo pipefail

cd /home/kali/Projects/fantasy
export TMPDIR="${TMPDIR:-$PWD}"

RUFF_TARGETS=(
  save_load.py
  slots_shop_save_patch.py
  shop_system.py
  shop_tab_gates_patch.py
  architecture_bridge.py
  combat_phase3_adapter.py
  world_quests_phase3.py
  phase5_scaling_affixes.py
  phase1_smoke.py
  phase4_adversarial_audit.py
  smoke_test.py
  farm/__init__.py
  modules/__init__.py
  modules/maze.py
  modules/game.py
  modules/train.py
)

existing_targets=()
for f in "${RUFF_TARGETS[@]}"; do
  if [ -e "$f" ]; then
    existing_targets+=("$f")
  fi
done

echo "==> Running ruff check (${#existing_targets[@]} files)"
ruff check "${existing_targets[@]}"

echo "==> Running smoke_test.py"
python3 smoke_test.py

echo "==> Running phase1_smoke.py"
python3 phase1_smoke.py

echo "==> Running phase4_adversarial_audit.py"
python3 phase4_adversarial_audit.py

echo "[PASS] All lint, smoke, and audit checks succeeded."
