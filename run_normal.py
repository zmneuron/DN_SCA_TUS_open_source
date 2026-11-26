from dn_sca_tus.cli import main

raise SystemExit(main(["run", "--condition", "normal"] + __import__("sys").argv[1:]))

