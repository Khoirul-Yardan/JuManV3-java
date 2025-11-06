#!/usr/bin/env python3
"""
security_audit.py

Simple network & file-integrity security audit tool.
- Scans common TCP ports on target hosts
- Fetches HTTP headers and (optionally) TLS certificate PEM
- Builds a network diagram (PNG) showing hosts and open services
- Can snapshot a data directory (SHA256) as a baseline and later check for missing/changed files (possible exfiltration)
- Produces an HTML report summarizing findings and embedding the diagram

Usage examples:
  # scan hosts and create baseline for /path/to/data
  python tools/security_audit.py --targets 192.168.1.10,example.com --data-dir "C:/Users/user/Documents/Important" --baseline baseline.json --output out

  # run check against baseline and produce report
  python tools/security_audit.py --targets targets.txt --data-dir "C:/Users/user/Documents/Important" --check baseline.json --output out

Dependencies: requests, networkx, matplotlib
Install: pip install -r tools/requirements.txt
"""

import argparse
import concurrent.futures
import json
import os
import socket
import ssl
import hashlib
import time
from datetime import datetime
from pathlib import Path
import mimetypes

# Optional imports
try:
    import requests
except Exception:
    requests = None
try:
    import networkx as nx
    import matplotlib.pyplot as plt
except Exception:
    nx = None
    plt = None

# common ports to scan
COMMON_PORTS = {
    21: 'ftp', 22: 'ssh', 23: 'telnet', 25: 'smtp', 53: 'dns', 80: 'http', 110: 'pop3',
    123: 'ntp', 139: 'smb-netbios', 143: 'imap', 443: 'https', 445: 'smb', 3389: 'rdp',
    3306: 'mysql', 5432: 'postgresql', 5900: 'vnc', 8080: 'http-alt'
}

SOCKET_TIMEOUT = 1.0


def scan_host_ports(host, ports=None):
    if ports is None:
        ports = list(COMMON_PORTS.keys())
    open_ports = []
    for port in ports:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(SOCKET_TIMEOUT)
                res = s.connect_ex((host, port))
                if res == 0:
                    open_ports.append(port)
        except Exception:
            pass
    return open_ports


def fetch_http_info(host, port=80, use_https=False):
    info = {}
    if requests is None:
        info['note'] = 'requests not installed; skipping HTTP details'
        return info
    try:
        proto = 'https' if use_https else 'http'
        url = f"{proto}://{host}:{port}/"
        resp = requests.get(url, timeout=3, verify=False)
        info['status_code'] = resp.status_code
        info['server'] = resp.headers.get('Server')
        info['headers'] = dict(resp.headers)
    except Exception as e:
        info['error'] = str(e)
    # TLS cert fetch if https
    if use_https:
        try:
            pem = ssl.get_server_certificate((host, port))
            info['tls_pem'] = pem
        except Exception as e:
            info['tls_error'] = str(e)
    return info


def get_ssh_banner(host, port=22):
    try:
        with socket.create_connection((host, port), timeout=3) as s:
            s.settimeout(3)
            banner = s.recv(256)
            return banner.decode(errors='ignore').strip()
    except Exception:
        return None


def sha256_of_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b''):
            h.update(chunk)
    return h.hexdigest()


def create_baseline(data_dir: Path, baseline_path: Path):
    data_dir = Path(data_dir)
    baseline = {}
    for root, _, files in os.walk(data_dir):
        for fn in files:
            fp = Path(root) / fn
            try:
                baseline[str(fp)] = sha256_of_file(fp)
            except Exception as e:
                baseline[str(fp)] = f"ERROR:{e}"
    baseline_path.parent.mkdir(parents=True, exist_ok=True)
    with open(baseline_path, 'w', encoding='utf-8') as f:
        json.dump({'created': datetime.utcnow().isoformat(), 'data_dir': str(data_dir), 'files': baseline}, f, indent=2)
    return baseline_path


def check_baseline(data_dir: Path, baseline_path: Path):
    with open(baseline_path, 'r', encoding='utf-8') as f:
        baseline = json.load(f)
    base_files = baseline.get('files', {})
    current = {}
    data_dir = Path(data_dir)
    for root, _, files in os.walk(data_dir):
        for fn in files:
            fp = Path(root) / fn
            try:
                current[str(fp)] = sha256_of_file(fp)
            except Exception as e:
                current[str(fp)] = f"ERROR:{e}"
    missing = [p for p in base_files.keys() if p not in current]
    new = [p for p in current.keys() if p not in base_files]
    changed = [p for p in base_files.keys() if p in current and base_files[p] != current[p]]
    return {
        'baseline_info': {'created': baseline.get('created'), 'data_dir': baseline.get('data_dir')},
        'missing': missing,
        'new': new,
        'changed': changed,
        'baseline_count': len(base_files),
        'current_count': len(current)
    }


def build_graph_and_save(host_results, out_png):
    if nx is None or plt is None:
        return None
    G = nx.Graph()
    for host, res in host_results.items():
        hn = str(host)
        G.add_node(hn, type='host')
        for p in res.get('open_ports', []):
            svc = COMMON_PORTS.get(p, str(p))
            node = f"{svc}:{p}"
            G.add_node(node, type='service')
            G.add_edge(hn, node)
    plt.figure(figsize=(10, 6))
    pos = nx.spring_layout(G, k=0.5)
    host_nodes = [n for n, attr in G.nodes(data=True) if attr.get('type') == 'host']
    svc_nodes = [n for n, attr in G.nodes(data=True) if attr.get('type') == 'service']
    nx.draw_networkx_nodes(G, pos, nodelist=host_nodes, node_color='#58b8ff', node_size=800)
    nx.draw_networkx_nodes(G, pos, nodelist=svc_nodes, node_color='#7ef3c1', node_size=600)
    nx.draw_networkx_edges(G, pos)
    nx.draw_networkx_labels(G, pos, font_size=8)
    plt.axis('off')
    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_png, bbox_inches='tight', dpi=150)
    plt.close()
    return out_png


def score_security(host_results, file_check):
    # heuristics-based scoring: start 100, subtract for risky things
    score = 100
    reasons = []
    for host, res in host_results.items():
        for p in res.get('open_ports', []):
            if p in (21, 23, 139, 445):
                score -= 10
                reasons.append(f"{host} has risky open port {p} ({COMMON_PORTS.get(p)})")
            if p == 22 and res.get('ssh_banner') and 'OpenSSH' in res.get('ssh_banner'):
                # good, small penalty for outdated versions could be added
                pass
    if file_check:
        if file_check.get('missing'):
            score -= 40
            reasons.append(f"{len(file_check.get('missing'))} files missing from baseline (possible exfiltration)")
        if file_check.get('changed'):
            score -= 20
            reasons.append(f"{len(file_check.get('changed'))} files changed since baseline")
    if score < 0: score = 0
    return score, reasons


def generate_html_report(host_results, graph_png, file_check, score, reasons, out_html):
    out_html.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    lines.append('<!doctype html>')
    lines.append('<html><head><meta charset="utf-8"><title>Security Audit Report</title>')
    lines.append('<style>body{font-family:Arial,Helvetica,sans-serif;background:#0c1320;color:#dceefc;padding:20px} .card{background:#071018;padding:12px;border-radius:8px;margin-bottom:12px} h1{color:#7ef3c1}</style>')
    lines.append('</head><body>')
    lines.append(f'<h1>Security Audit Report</h1>')
    lines.append(f'<p>Generated: {datetime.utcnow().isoformat()} UTC</p>')
    lines.append(f'<div class="card"><h2>Overall score: {score}/100</h2>')
    if reasons:
        lines.append('<ul>')
        for r in reasons:
            lines.append(f'<li>{r}</li>')
        lines.append('</ul>')
    lines.append('</div>')
    if graph_png and graph_png.exists():
        lines.append(f'<div class="card"><h2>Network Diagram</h2><img src="{graph_png.name}" style="max-width:100%"></div>')
    lines.append('<div class="card"><h2>Host Details</h2>')
    for host, res in host_results.items():
        lines.append(f'<h3>{host}</h3>')
        lines.append('<table border="0" cellpadding="4">')
        lines.append(f'<tr><td>Open ports</td><td>{res.get("open_ports")}</td></tr>')
        if res.get('http'):
            lines.append(f'<tr><td>HTTP</td><td>{res.get("http")}</td></tr>')
        if res.get('ssh_banner'):
            lines.append(f'<tr><td>SSH banner</td><td>{res.get("ssh_banner")}</td></tr>')
        lines.append('</table>')
    lines.append('</div>')
    if file_check:
        lines.append('<div class="card"><h2>File integrity / exfiltration check</h2>')
        lines.append(f'<p>Baseline created: {file_check.get("baseline_info")}</p>')
        lines.append(f'<p>Missing: {len(file_check.get("missing"))}, New: {len(file_check.get("new"))}, Changed: {len(file_check.get("changed"))}</p>')
        if file_check.get('missing'):
            lines.append('<h4>Missing files</h4><ul>')
            for p in file_check.get('missing'):
                lines.append(f'<li>{p}</li>')
            lines.append('</ul>')
        lines.append('</div>')
    lines.append('</body></html>')
    with open(out_html, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    # copy graph next to html
    if graph_png and graph_png.exists():
        dest = out_html.parent / graph_png.name
        if graph_png.resolve() != dest.resolve():
            from shutil import copyfile
            copyfile(graph_png, dest)
    return out_html


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--targets', help='Comma separated hosts or file with hosts (one per line)', required=True)
    p.add_argument('--data-dir', help='Directory to snapshot/check for file exfiltration', required=False)
    p.add_argument('--baseline', help='Create baseline file path (JSON)')
    p.add_argument('--check', help='Check against baseline file path (JSON)')
    p.add_argument('--output', help='Output directory for report', default='audit_out')
    args = p.parse_args()

    # parse targets
    tgt = args.targets
    hosts = []
    if os.path.exists(tgt):
        with open(tgt, 'r', encoding='utf-8') as f:
            hosts = [l.strip() for l in f if l.strip()]
    else:
        hosts = [h.strip() for h in tgt.split(',') if h.strip()]

    host_results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(scan_host_ports, h): h for h in hosts}
        for fut in concurrent.futures.as_completed(futs):
            h = futs[fut]
            try:
                open_ports = fut.result()
            except Exception as e:
                open_ports = []
            host_results[h] = {'open_ports': open_ports}

    # fetch extra info for HTTP/SSH
    for h, res in host_results.items():
        if 80 in res['open_ports'] or 8080 in res['open_ports']:
            res['http'] = fetch_http_info(h, 80, use_https=False)
        if 443 in res['open_ports']:
            res['http'] = fetch_http_info(h, 443, use_https=True)
        if 22 in res['open_ports']:
            res['ssh_banner'] = get_ssh_banner(h, 22)

    # file baseline operations
    file_check = None
    out_dir = Path(args.output)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.baseline and args.data_dir:
        baseline_path = create_baseline(Path(args.data_dir), Path(args.baseline))
        print('Baseline created at', baseline_path)
    if args.check and args.data_dir:
        file_check = check_baseline(Path(args.data_dir), Path(args.check))
        print('Baseline check done')

    # create diagram
    graph_png = out_dir / 'network_diagram.png'
    gp = build_graph_and_save(host_results, graph_png)

    # score
    score, reasons = score_security(host_results, file_check)

    # create report
    out_html = out_dir / 'security_report.html'
    generate_html_report(host_results, gp, file_check, score, reasons, out_html)
    print('Report generated at', out_html)


if __name__ == '__main__':
    main()
