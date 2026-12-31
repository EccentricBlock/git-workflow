# Setup maintenance context

- Runtime setup, authentication and example commands live in [environment](../references/environment.md).
- `scripts/install.sh --check-local` checks Linux, Python 3.12+ and Git without requiring GitLab tooling.
- `--check` adds glab and jq. Python helpers use no pip dependencies; jq supports literal JSON construction in the command examples.
- `--install-system` is an explicit Debian/Ubuntu apt operation. It uses configured package sources; it does not add repositories, log in or install a skill into a harness.
- If distribution packages are unavailable or too old, use organization-approved packages. Do not add unreviewed curl-pipe installers or disable TLS verification.
- Tests use stub executables to verify dependency selection without changing system packages. Actual apt installation and live authentication remain deployment checks.
