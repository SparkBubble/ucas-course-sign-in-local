# Repository agent guide

- The application is Python 3.10+ with a dependency-free browser frontend in `static/`.
- Do not add a Node.js build step unless the maintainers explicitly approve it.
- Run `python -m unittest discover -s tests -v` before submitting changes.
- Build the native executable with `python scripts/build_local.py`.
- Never commit credentials, sessions, course identifiers, or other personal data.
