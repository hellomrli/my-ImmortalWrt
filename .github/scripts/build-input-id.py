#!/usr/bin/env python3
"""Use the actual release pin, not unrelated changes in the package mirror."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


RETRYABLE_STATUS = {429, 500, 502, 503, 504}
RETRY_DELAYS = (5, 15, 30)


def fetch(url, timeout=30):
    retries = iter(RETRY_DELAYS)
    while True:
        try:
            with urlopen(url, timeout=timeout) as response:
                return response.read()
        except HTTPError as error:
            if error.code not in RETRYABLE_STATUS:
                raise
            delay = next(retries, None)
            if delay is None:
                raise
            reason = f'HTTP {error.code}: {error.reason}'
            error.close()
        except URLError as error:
            delay = next(retries, None)
            if delay is None:
                raise
            reason = str(error.reason)
        print(f'GET {url} failed ({reason}); retrying in {delay}s', file=sys.stderr)
        time.sleep(delay)


def mirror_pin(manifest):
    packages = json.loads(manifest.read_text())
    mirror = packages['mirror']
    slug = re.fullmatch(r'https://github\.com/([\w.-]+/[\w.-]+?)\.git', mirror['repo']).group(1)
    ref = os.environ.get('PKG_MIRROR_REF') or mirror['ref']
    path = next(pkg['mirror_path'] for pkg in packages['packages'] if pkg['name'] == 'honk' and pkg['mirror_only'])
    return fetch(f'https://raw.githubusercontent.com/{slug}/{ref}/{path}/honk-source.json')


def build_id(upstream, pin=None):
    if not re.fullmatch(r'[0-9a-f]{40}', upstream):
        raise ValueError('Missing upstream commit')
    if pin is None:
        return upstream
    if not re.fullmatch(r'[0-9a-f]{40}', json.loads(pin).get('wrapper_commit', '')):
        raise ValueError('Missing Honk release pin')
    return upstream + '-' + hashlib.sha256(pin).hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('upstream')
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument('--manifest', type=Path)
    inputs.add_argument('--pin', type=Path)
    args = parser.parse_args()
    pin = None
    if args.manifest:
        pin = mirror_pin(args.manifest)
    elif args.pin:
        pin = args.pin.read_bytes()
    print(build_id(args.upstream, pin))
