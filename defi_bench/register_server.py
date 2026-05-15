"""Backwards-compat shim — the register endpoint now lives inside the
unified server in defi_bench.server. Old invocations like
`python -m defi_bench.register_server --port 8080 --db data/bench.sqlite`
keep working and will additionally serve the static frontend and /api/data.
"""
from .server import main

if __name__ == "__main__":
    main()
