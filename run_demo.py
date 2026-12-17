#!/usr/bin/env python3
"""Run the Sambung scenario against real Meko, or the offline simulator.

  python3 run_demo.py            # real Meko: local server, or Cloud if
                                 # MEKO_API_KEY is set
  python3 run_demo.py --offline  # labelled simulator, no install needed
  python3 run_demo.py --json out.json
"""
import argparse
import json
import sys
from dataclasses import asdict

from sambung.fake_meko import FakeMeko
from sambung.meko_client import MekoClient, MekoError
from sambung.scenario import metrics, run_scenario


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true",
                    help="use the labelled simulator instead of real Meko")
    ap.add_argument("--json", metavar="PATH", help="also write run as JSON")
    ap.add_argument("--fresh-datapack", action="store_true",
                    help="create a clean Meko datapack for this run and "
                         "upload data/runbook.md into it (real Meko only)")
    args = ap.parse_args()

    if args.offline:
        meko, label = FakeMeko(), "SIMULATOR (not Meko)"
    else:
        meko = MekoClient.from_env()
        label = f"real Meko at {meko.url}"
    print(f"Sambung demo - {label}\n")
    if args.fresh_datapack and not args.offline:
        import os, time
        meko.initialize()
        boot = meko.conversation_create("sambung:setup", "sambung-setup",
                                        "Sambung setup")
        cid = boot.get("conversation_id") or boot.get("id")
        pack = meko.datapack_create(f"sambung-demo-{int(time.time())}",
                                    conversation_id=cid)
        meko.datapack_id = (pack.get("id") or pack.get("datapack_id")
                            or (pack.get("datapack") or {}).get("id"))
        # knowledgebase_upload_file needs the local client token; the
        # official CLI carries it, so upload the runbook through it.
        import shutil, subprocess
        cli = shutil.which("meko-cli") or os.path.expanduser("~/.local/bin/meko-cli")
        subprocess.run([cli, "upload", "--datapack", str(meko.datapack_id),
                        "data/runbook.md"], check=True,
                       capture_output=True, text=True)
        print(f"fresh datapack {meko.datapack_id}, runbook uploaded\n")
    try:
        run = run_scenario(meko)
    except MekoError as exc:
        print(f"Cannot reach Meko: {exc}\n"
              "Start it with `meko start`, set MEKO_API_KEY for Meko "
              "Cloud, or run with --offline.", file=sys.stderr)
        return 1

    act = None
    for ev in run.events:
        if ev.act != act:
            act = ev.act
            print(f"\n== {act} ==")
        print(f"[{ev.kind:7}] {ev.text}")
        if ev.detail:
            print(f"          {ev.detail[:220]}")
    m = metrics(run)
    print("\n== Metrics ==")
    for key, value in m.items():
        print(f"{key}: {value}")
    if args.json:
        with open(args.json, "w") as fh:
            json.dump({"backend": label, "events": [asdict(e) for e in run.events],
                       "metrics": m}, fh, indent=2)
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
