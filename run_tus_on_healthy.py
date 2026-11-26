from dn_sca_tus.cli import main

raise SystemExit(main(["run", "--condition", "healthy-tus"] + __import__("sys").argv[1:]))

