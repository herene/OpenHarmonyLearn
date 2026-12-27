#!/usr/bin/env python3
"""Minimal protocol client used to verify flower-server from each VM."""
import json
import sys
import urllib.error
import urllib.request


def request(url, method="GET", payload=None):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")


def main():
    action = sys.argv[1]
    base = sys.argv[2].rstrip("/")
    if action == "state":
        code, body = request(base + "/state")
        print(code, body)
    elif action == "pass":
        session = sys.argv[3]
        round_number = int(sys.argv[4])
        code, body = request(base + "/pass", "POST",
                             {"session": session, "round": round_number})
        print(code, body)
    else:
        raise SystemExit("usage: test_client.py state URL | pass URL SESSION ROUND")


if __name__ == "__main__":
    main()
