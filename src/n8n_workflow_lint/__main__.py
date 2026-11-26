"""Allow ``python -m n8n_workflow_lint``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
