from dn_sca_tus.cli import main

raise SystemExit(main(["run", "--condition", "sca-tus-overlay"] + __import__("sys").argv[1:]))

