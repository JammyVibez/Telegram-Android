#!/usr/bin/env python3
"""Points the Snapgram Android client at our own MTProto server.

Two things tie the client to a backend: the datacenter address table in
jni/tgnet/ConnectionsManager.cpp and the pinned server RSA key in
jni/tgnet/Handshake.cpp. This script rewrites both, keeps a backup so the
change can be reverted, and prints a diff in dry-run mode.

    python3 server/point_client_at_snapgram.py --host chat.snapgram.app --port 443
    python3 server/point_client_at_snapgram.py --host chat.snapgram.app --port 443 --apply
    python3 server/point_client_at_snapgram.py --revert
"""

import argparse
import difflib
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'server'))

from snapgram_mtproto import keys  # noqa: E402

CONNECTIONS = ROOT / 'TMessagesProj/jni/tgnet/ConnectionsManager.cpp'
HANDSHAKE = ROOT / 'TMessagesProj/jni/tgnet/Handshake.cpp'
BACKUP = ROOT / 'server/keys/client_patch_backup.json'

ADDRESS_CALL = re.compile(r'^(\s*)datacenter->addAddressAndPort\("[^"]*", 443, ([01]), ""\);$')
PRODUCTION_KEY = re.compile(
    r'serverPublicKeys\.emplace_back\("-----BEGIN RSA PUBLIC KEY-----\\n".*?'
    r'-----END RSA PUBLIC KEY-----"\);\n\s*serverPublicKeysFingerprints\.push_back\(0x([0-9a-f]+)\);',
    re.S)


def cpp_string_lines(pem):
    body = pem.decode().strip().splitlines()[1:-1]
    indent = ' ' * 46
    chunks = ['serverPublicKeys.emplace_back("-----BEGIN RSA PUBLIC KEY-----\\n"']
    for line in body:
        chunks.append('%s"%s\\n"' % (indent, line))
    chunks.append('%s"-----END RSA PUBLIC KEY-----");' % indent)
    return '\n'.join(chunks)


def patch_addresses(text, host, port):
    lines = text.splitlines(keepends=True)
    in_production = False
    changed = []
    for index, line in enumerate(lines):
        if line.startswith('void ConnectionsManager::initDatacenters()'):
            in_production = False
            continue
        if line.strip() == 'if (!testBackend) {':
            in_production = True
            continue
        if in_production and line.strip() == '} else {':
            in_production = False
        if not in_production:
            continue
        match = ADDRESS_CALL.match(line.rstrip('\n'))
        if not match:
            continue
        indent = match.group(1)
        if match.group(2) == '1':
            lines[index] = '%s// snapgram: IPv6 endpoint removed\n' % indent
        else:
            lines[index] = '%sdatacenter->addAddressAndPort("%s", %d, 0, "");\n' % (indent, host, port)
        changed.append((line, lines[index]))
    return ''.join(lines), changed


TEST_KEY_FINGERPRINT = 'b25898df208d2603'


def patch_key(text, pem, fingerprint):
    """Replaces the production key block, leaving the test backend key alone."""
    replacement = '%s\n            serverPublicKeysFingerprints.push_back(0x%016x);' % (
        cpp_string_lines(pem), fingerprint & 0xFFFFFFFFFFFFFFFF)
    matches = [m for m in PRODUCTION_KEY.finditer(text) if m.group(1) != TEST_KEY_FINGERPRINT]
    if len(matches) != 1:
        raise SystemExit('expected exactly one production server key, found %d' % len(matches))
    match = matches[0]
    return text[:match.start()] + replacement + text[match.end():], 1


def show_diff(path, old, new):
    diff = difflib.unified_diff(old.splitlines(), new.splitlines(),
                                fromfile=str(path.relative_to(ROOT)),
                                tofile=str(path.relative_to(ROOT)), lineterm='', n=1)
    print('\n'.join(diff))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', help='Snapgram MTProto host the client should use')
    parser.add_argument('--port', type=int, default=443)
    parser.add_argument('--key', default=str(keys.KEY_PATH), help='server RSA key (PEM)')
    parser.add_argument('--apply', action='store_true', help='write the changes')
    parser.add_argument('--revert', action='store_true', help='restore the original sources')
    args = parser.parse_args()

    if args.revert:
        revert()
        return
    if not args.host:
        parser.error('--host is required unless --revert is used')

    key = keys.load_or_create(args.key)
    fingerprint = keys.key_fingerprint(key)
    plan = {}

    for path in (CONNECTIONS, HANDSHAKE):
        original = path.read_text()

        if path is CONNECTIONS:
            patched, changes = patch_addresses(original, args.host, args.port)
            if not changes:
                raise SystemExit('no datacenter addresses matched in %s' % path)
        else:
            patched, _ = patch_key(original, keys.public_pem(key), fingerprint)

        if patched != original:
            show_diff(path, original, patched)
            plan[str(path.relative_to(ROOT))] = original
        if args.apply and patched != original:
            path.write_text(patched)

    if not plan:
        print('client already points at Snapgram; nothing to do')
        return

    print('\nfingerprint: 0x%016x' % (fingerprint & 0xFFFFFFFFFFFFFFFF))
    if args.apply:
        BACKUP.parent.mkdir(parents=True, exist_ok=True)
        BACKUP.write_text(json.dumps(plan, indent=2))
        print('applied. originals saved to %s' % BACKUP.relative_to(ROOT))
    else:
        print('dry run, re-run with --apply to write these changes')


def revert():
    if not BACKUP.exists():
        raise SystemExit('nothing to revert: %s is missing' % BACKUP)
    for name, original in json.loads(BACKUP.read_text()).items():
        (ROOT / name).write_text(original)
        print('reverted %s' % name)
    BACKUP.unlink()


if __name__ == '__main__':
    main()
