from dn_sca_tus.cli import main

raise SystemExit(main(["run", "--condition", "sca"] + __import__("sys").argv[1:]))

