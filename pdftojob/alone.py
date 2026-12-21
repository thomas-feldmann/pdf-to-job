"""Reads one CV for the public test page in a process of its own, with a limit for computing time and memory.

Takes the request as JSON from the standard input and prints {"draft": ...} or {"error": ...}."""
import json
import sys

from . import cv, cvimport, online, web

SECONDS, BYTES = 15, 400_000_000


def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))
        resource.setrlimit(resource.RLIMIT_AS, (BYTES, BYTES))
    except ImportError:  # Windows. The time limit of the caller still counts there.
        pass
    handler = online.OnlineHandler.__new__(online.OnlineHandler)  # Only for its method, without a connection
    try:
        found = {"draft": handler.read_cv(json.load(sys.stdin.buffer))}
    except (web.BadRequest, cvimport.ImportFailed, cv.CvError) as e:
        found = {"error": str(e)}
    except MemoryError:
        found = {"error": "this CV needs too much memory"}
    print(json.dumps(found))


if __name__ == "__main__":
    main()
