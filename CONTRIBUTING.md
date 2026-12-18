# Contributing

* Run `make dev test lint` before opening a PR.
* A new capability = a new tool in `brain/tools.py` **plus** a gate rule in `safety.py`, a dispatcher case in `controller.py` and a test. PRs that add a tool without a gate rule will not be merged.
* Changes to limits defaults need a sentence in `docs/SAFETY.md` explaining why.
* Never wire stream chat or other untrusted text into the system prompt.
