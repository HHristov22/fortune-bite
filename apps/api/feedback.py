"""Command-line entrypoint for queued feedback."""

from data.jobs.feedback import drain

if __name__ == "__main__":
    drain()
