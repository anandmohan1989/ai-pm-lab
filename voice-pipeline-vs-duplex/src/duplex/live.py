"""Talk to Moshi live in your browser (Kyutai's own web UI), with our temperature.

    scripts/run_duplex.sh live [--quant 4|8] [--set duplex.temp=0.4]

moshi_mlx.local_web hard-codes randomness at 0.8. We swap in a Sampler with
duplex.temp from config.yaml. The patch sits at module top level on purpose:
local_web starts its model in a child process, and on macOS the child re-imports
this module, so the patch is applied there too.

On an M1 one 80 ms step takes ~100-200 ms, so live Moshi falls behind: expect
lag, choppy audio and replies that drift later as the chat goes on.
"""
import functools
import os
import sys

from moshi_mlx import utils

from common.config import load_config

_sets = [a.split("=", 1)[1] if a.startswith("--set=") else a for a in os.environ.get("DUPLEX_SET", "").split()]
TEMP = float(load_config(overrides=[s for s in _sets if s])["duplex"]["temp"])
utils.Sampler = functools.partial(utils.Sampler, temp=TEMP)

if __name__ == "__main__":
    from moshi_mlx import local_web
    print(f"Moshi live, temperature {TEMP}. Open the page it prints, allow the mic. Ctrl+C to stop.")
    sys.argv = ["moshi_mlx.local_web"] + sys.argv[1:]
    local_web.main()
