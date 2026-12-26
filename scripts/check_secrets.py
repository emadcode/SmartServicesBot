"""Fail closed on common secret literals or private files in a Git release.
Reports only rule/path/line (never a matching value). Not a history scanner.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PATTERNS = {
    'private-key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----'),
    'github-token': re.compile(rb'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b'),
    'telegram-token': re.compile(rb'(?<![0-9])[0-9]{7,12}:[A-Za-z0-9_-]{32,40}\b'),
    'google-api-key': re.compile(rb'\bAIza[0-9A-Za-z_-]{35}\b'),
    'openai-key': re.compile(rb'\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}\b'),
    'aws-access-key': re.compile(rb'\b(?:AKIA|ASIA)[0-9A-Z]{16}\b'),
}
PRIVATE_NAMES = {'noor_credentials.json','price_settings.json','users_db.json','user_orders.json',
                 'transactions.json','user_sessions.json','resellers.json','pending_payments.json',
                 'phone_notifications.json','wallet_ledger.json','processed_tx.json'}
def inspect(path, data):
    name=pathlib.PurePosixPath(path).name
    if (name in PRIVATE_NAMES or name=='.env' or (name.startswith('.env.') and name!='.env.example')
        or pathlib.PurePosixPath(path).suffix.lower() in {'.pem','.key','.p12','.pfx'}):
        yield ('private-file',path,1)
    # Skip binary image/media (credential container extensions are still flagged above).
    if b'\0' in data[:4096]:
        return
    for lineno,line in enumerate(data.splitlines(),1):
        for rule,pattern in PATTERNS.items():
            if pattern.search(line):
                yield (rule,path,lineno)

def main():
    tracked=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    hits=[]
    count=0
    for path in filter(None,tracked):
        p=ROOT/path
        if not p.is_file() or p.is_symlink():
            continue
        count+=1
        hits.extend(inspect(path,p.read_bytes()))
    for rule,path,line in hits:
        print(f'{rule}: {path}:{line} [value withheld]')
    print(f'{count} tracked files checked, {len(hits)} findings')
    return int(bool(hits))
if __name__=='__main__':
    sys.exit(main())
