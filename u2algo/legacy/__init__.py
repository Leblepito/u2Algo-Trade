"""Vendored legacy evaluators — the reference the recipe engine must reproduce trade-by-trade.

Copied from Leblepito/efloud-bot @ 4b626ff (branch feat/pine-lab-mpa-wick-setup):
  scripts/ict_sweep_eval.py   -> ict_sweep_eval.py   (file last changed in ee1dd9e)
  scripts/ict_pin_fvg_eval.py -> ict_pin_fvg_eval.py (file last changed in d538c34)
Only the imports differ (``u2algo.smc.luxalgo`` / ``u2algo.legacy.ict_sweep_eval`` instead of ``engine.smc_v2.luxalgo`` /
``scripts.ict_sweep_eval``, ``sys.path`` hack removed); the logic is byte-identical. Do not edit — frozen by
``tests/golden`` (see ``scripts/make_golden.py``).
"""
