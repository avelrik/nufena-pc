"""Opens a free HTTPS tunnel to the relay on port 8080 and keeps one open.

Tries several account-less providers in turn, because any single free tunnel
service refuses or drops connections now and then. Whenever a tunnel comes up
its address is written to C:\\srv\\url.txt so the workflow can publish it; if
that tunnel dies the helper moves to the next provider and rewrites the file.
"""
import os
import queue
import re
import subprocess
import sys
import threading
import time

URLF = r'C:\srv\url.txt'
LOGF = r'C:\srv\tun.log'
PORT = '8080'
LOCAL = 'http://localhost:8080'

SSH_OPTS = ['-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=NUL',
            '-o', 'ServerAliveInterval=20', '-o', 'ExitOnForwardFailure=yes',
            '-o', 'ConnectTimeout=15']

PROVIDERS = [
    {
        'name': 'cloudflared',
        'cmd': [r'C:\srv\cloudflared.exe', 'tunnel', '--url', LOCAL, '--no-autoupdate'],
        're': r'https://[a-z0-9-]+\.trycloudflare\.com',
        'wait': 60,
    },
    {
        'name': 'localhost.run',
        'cmd': ['ssh'] + SSH_OPTS + ['-R', '80:localhost:' + PORT, 'nokey@localhost.run'],
        're': r'https://[a-z0-9]+\.app\.lhr\.life',
        'wait': 90,
    },
    {
        'name': 'tunnelmole',
        'cmd': ['npx.cmd', '--yes', 'tunnelmole', PORT],
        're': r'https://[a-z0-9-]+\.tunnelmole\.net',
        'wait': 120,
    },
    {
        'name': 'serveo',
        'cmd': ['ssh'] + SSH_OPTS + ['-R', '80:localhost:' + PORT, 'serveo.net'],
        're': r'https://[a-z0-9-]+\.serveousercontent\.com',
        'wait': 90,
    },
]


def log(msg):
    line = '%s %s' % (time.strftime('%H:%M:%S'), msg)
    print(line, flush=True)
    try:
        with open(LOGF, 'a', encoding='utf-8', errors='replace') as f:
            f.write(line + '\n')
    except Exception:
        pass


def write_url(url):
    try:
        with open(URLF, 'w', encoding='utf-8') as f:
            f.write(url + '\n')
    except Exception as e:
        log('url write failed %s' % e)


def pump(proc, q):
    try:
        for line in proc.stdout:
            q.put(line.rstrip())
    except Exception:
        pass
    q.put(None)


def run_provider(prov):
    """Returns the URL it published, or None if it never came up."""
    cmd = prov['cmd']
    if cmd[0].endswith('.exe') and not os.path.exists(cmd[0]):
        log('%s: no binary' % prov['name'])
        return None
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors='replace', bufsize=1)
    except Exception as e:
        log('%s: could not start %s' % (prov['name'], e))
        return None
    q = queue.Queue()
    threading.Thread(target=pump, args=(proc, q), daemon=True).start()
    url = None
    deadline = time.time() + prov['wait']
    while True:
        try:
            line = q.get(timeout=1)
        except queue.Empty:
            if proc.poll() is not None:
                log('%s: exited before a URL' % prov['name'])
                return None
            if url is None and time.time() > deadline:
                log('%s: no URL in %ds' % (prov['name'], prov['wait']))
                try:
                    proc.kill()
                except Exception:
                    pass
                return None
            continue
        if line is None:
            if url is None:
                log('%s: stream ended before a URL' % prov['name'])
            else:
                log('%s: tunnel ended' % prov['name'])
            return url
        if line.strip():
            log('%s: %s' % (prov['name'], line[:300]))
        if url is None:
            m = re.search(prov['re'], line)
            if m:
                url = m.group(0)
                write_url(url)
                print('LIVEURL %s' % url, flush=True)


def main():
    os.makedirs(os.path.dirname(URLF), exist_ok=True)
    while True:
        for prov in PROVIDERS:
            url = run_provider(prov)
            if url:
                write_url('')
        log('every provider failed; waiting 30s')
        time.sleep(30)


if __name__ == '__main__':
    main()
