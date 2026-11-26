# Docker status

`Dockerfile` defines the package and non-root runtime, but public release remains blocked until an image build installs and verifies NEST 3.9.0. The release script treats a missing or mismatched NEST version as a hard failure; it must not publish a tag based only on a successful Python dependency installation.

