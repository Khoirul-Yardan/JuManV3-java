#!/usr/bin/env python3
"""
risk_analysis.py

Estimate cryptographic and network risks and produce an easy-to-read bar chart and HTML summary.

What it does:
- Estimates brute-force time for passwords (given entropy or password length + charset assumptions) using provided attacker hash rate and PBKDF2 iterations.
- Scores several risk vectors (brute-force weak password, brute-force strong password, key theft from disk, MITM on public Wi-Fi, malware exfiltration) to produce a ranked bar chart.
- Outputs a PNG bar chart and an HTML report with the numeric results and explanations.

Usage:
  python tools/risk_analysis.py --output out --password-entropy 40 --hash-rate 1000000 --pbkdf2-iters 65536 --attacker-disk-access no --wifi-risk 0.3

Arguments:
  --password-entropy : estimated bits of entropy for the user password (default: 40)
  --hash-rate        : attacker raw hash rate (attempts per second) on their hardware (before PBKDF2 work factor) (default: 1e6)
  --pbkdf2-iters     : PBKDF2 iteration count used by system (default: 65536)
  --attacker-disk-access : yes/no — does attacker have direct access to the file system/master.key? (default: no)
  --wifi-risk        : probability (0-1) representing chance of compromise on public Wi-Fi (default: 0.2)
  --output           : output directory (default: 'risk_out')

Notes:
- This is an educational estimator. Numbers are heuristic and for planning/awareness only.
"""

import argparse
import math
from pathlib import Path
import datetime

try:
    import matplotlib.pyplot as plt
except Exception:
    plt = None


def seconds_to_years(s):
    return s / (3600 * 24 * 365)


def estimate_bruteforce_time_years(entropy_bits, hash_rate, pbkdf2_iters):
    # effective guesses per second after PBKDF2 cost
    guesses_per_sec = hash_rate / max(1, pbkdf2_iters)
    # number of possible passwords ~ 2^entropy
    total = 2 ** entropy_bits
    # assume attacker finds password after searching half the space on average
    avg_guesses = total / 2.0
    seconds = avg_guesses / max(1e-12, guesses_per_sec)
    years = seconds_to_years(seconds)
    return years


def score_from_years(years):
    # convert years to a risk score 0-100 (higher is worse)
    if years < (1.0/24):  # under an hour
        return 95
    if years < 1:
        return 85
    if years < 10:
        return 60
    if years < 100:
        return 30
    return 5


def compute_risks(entropy_bits, hash_rate, pbkdf2_iters, attacker_disk_access, wifi_risk):
    # Brute force weak/strong examples: user-supplied entropy is "typical" password
    brute_years = estimate_bruteforce_time_years(entropy_bits, hash_rate, pbkdf2_iters)
    brute_score = score_from_years(brute_years)

    # For a strong password (e.g., 80 bits entropy) low risk
    strong_years = estimate_bruteforce_time_years(80, hash_rate, pbkdf2_iters)
    strong_score = score_from_years(strong_years)

    # Key theft from disk: if attacker has disk access and master.key stored plaintext -> very high risk
    disk_score = 95 if attacker_disk_access else 10

    # Public Wi-Fi MITM risk: map wifi_risk 0..1 to score 0..90
    wifi_score = min(90, int(wifi_risk * 100))

    # Malware/exfiltration risk: assume proportional to wifi risk but slightly higher baseline
    exfil_score = min(95, int(wifi_risk * 120))

    # Combine results
    risks = {
        'brute_password_typical': {'score': brute_score, 'years': brute_years, 'desc': f'Brute-force time (typical password, {entropy_bits} bits)'},
        'brute_password_strong': {'score': strong_score, 'years': strong_years, 'desc': 'Brute-force time (strong password, 80 bits)'},
        'key_theft_disk': {'score': disk_score, 'years': None, 'desc': 'Master key theft if attacker has disk access'},
        'public_wifi_mitm': {'score': wifi_score, 'years': None, 'desc': 'MITM / session hijack risk on public Wi-Fi'},
        'malware_exfiltration': {'score': exfil_score, 'years': None, 'desc': 'Malware-based exfiltration risk (proxy via compromised Wi-Fi)'}
    }
    return risks


def plot_risks(risks, out_png):
    if plt is None:
        return None
    labels = []
    scores = []
    for k, v in risks.items():
        labels.append(v['desc'])
        scores.append(v['score'])
    fig, ax = plt.subplots(figsize=(10, 5))
    bars = ax.barh(labels, scores, color=['#e97451','#7fb77e','#d9534f','#f0ad4e','#c56cf0'])
    ax.set_xlim(0, 100)
    ax.set_xlabel('Risk score (0 = low, 100 = high)')
    ax.set_title('Estimated Security Risks')
    for bar, v in zip(bars, scores):
        ax.text(bar.get_width()+1, bar.get_y()+bar.get_height()/2, str(v), va='center')
    plt.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_png, dpi=150)
    plt.close()
    return out_png


def generate_html(risks, out_png, out_html, lang='en'):
    out_html.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    if lang == 'id':
        title = 'Analisis Risiko'
        generated_label = 'Dibuat'
        scores_label = 'Skor Risiko'
        chart_label = 'Diagram Batang'
        rec_title = 'Rekomendasi'
        recs = [
            'Gunakan kata sandi kuat (>= 80 bit entropi) atau passphrase, dan tinggikan iterasi PBKDF2 atau ganti ke KDF adaptif (argon2).',
            'JANGAN simpan master key dalam bentuk teks; lindungi dengan key yang diturunkan dari kata sandi pengguna.',
            'Hindari Wi‑Fi publik tanpa VPN; pertimbangkan multi-factor authentication dan proteksi endpoint.',
            'Simpan backup dalam bentuk terenkripsi dan pertimbangkan rotasi token recovery.'
        ]
    else:
        title = 'Risk Analysis'
        generated_label = 'Generated'
        scores_label = 'Risk Scores'
        chart_label = 'Bar chart'
        rec_title = 'Recommendations'
        recs = [
            'Use a strong password (>= 80 bits entropy) or a passphrase, and high PBKDF2 iteration count or an adaptive KDF (argon2).',
            'Do NOT store master keys unencrypted; protect them with a key derived from the user password.',
            'Avoid using public Wi-Fi without a VPN; consider multi-factor authentication and endpoint protection.',
            'Keep backups in encrypted form and consider rotating recovery tokens.'
        ]

    lines.append('<!doctype html>')
    lines.append(f'<html><head><meta charset="utf-8"><title>{title}</title>')
    lines.append('<style>body{font-family:Arial,Helvetica,sans-serif;background:#fff;color:#222;padding:20px} .card{background:#f7f7f7;padding:12px;border-radius:8px;margin-bottom:12px} h1{color:#333}</style>')
    lines.append('</head><body>')
    lines.append(f'<h1>{title}</h1>')
    lines.append(f'<p>{generated_label}: {datetime.datetime.utcnow().isoformat()} UTC</p>')
    lines.append('<div class="card">')
    lines.append(f'<h2>{scores_label}</h2><ul>')
    for k, v in risks.items():
        years_text = ''
        if v.get('years'):
            if lang == 'id':
                years_text = f'(estimasi {v["years"]:.2f} tahun untuk brute) '
            else:
                years_text = f'(est. {v["years"]:.2f} years to brute) '
        lines.append(f'<li><strong>{v["desc"]}</strong>: score {v["score"]} ' + years_text + '</li>')
    lines.append('</ul>')
    lines.append('</div>')
    if out_png and out_png.exists():
        lines.append(f'<div class="card"><h2>{chart_label}</h2>')
        lines.append(f'<img src="{out_png.name}" style="max-width:100%"></div>')
    lines.append(f'<div class="card"><h2>{rec_title}</h2>')
    lines.append('<ul>')
    for r in recs:
        lines.append(f'<li>{r}</li>')
    lines.append('</ul></div>')
    lines.append('</body></html>')
    with open(out_html, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    if out_png and out_png.exists():
        from shutil import copyfile
        copyfile(out_png, out_html.parent / out_png.name)
    return out_html


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--password-entropy', type=float, default=40.0, help='Estimated bits of entropy for user password')
    p.add_argument('--hash-rate', type=float, default=1e6, help='Attacker raw hash attempts per second (before PBKDF2 cost)')
    p.add_argument('--pbkdf2-iters', type=int, default=65536, help='PBKDF2 iteration count')
    p.add_argument('--attacker-disk-access', choices=['yes','no'], default='no')
    p.add_argument('--wifi-risk', type=float, default=0.2, help='Estimated probability (0-1) of compromise on public Wi-Fi')
    p.add_argument('--lang', choices=['en','id'], default='en', help='Output language: en (English) or id (Bahasa Indonesia)')
    p.add_argument('--output', default='risk_out')
    args = p.parse_args()

    attacker_disk = args.attacker_disk_access == 'yes'
    risks = compute_risks(args.password_entropy, args.hash_rate, args.pbkdf2_iters, attacker_disk, args.wifi_risk)
    # localize descriptions if requested
    def localize_risks(risks_map, lang, entropy_bits):
        if lang == 'id':
            mapping = {
                'brute_password_typical': f'Waktu brute-force (kata sandi tipikal, {entropy_bits} bit)',
                'brute_password_strong': 'Waktu brute-force (kata sandi kuat, 80 bit)',
                'key_theft_disk': 'Pencurian master key jika penyerang memiliki akses disk',
                'public_wifi_mitm': 'Risiko MITM / pembajakan sesi pada Wi‑Fi publik',
                'malware_exfiltration': 'Risiko eksfiltrasi oleh malware (via Wi‑Fi terkompromi)'
            }
            for k, v in risks_map.items():
                if k in mapping:
                    v['desc'] = mapping[k]
        return risks_map

    risks = localize_risks(risks, args.lang, args.password_entropy)
    out_dir = Path(args.output)
    png = out_dir / 'risk_barchart.png'
    gp = plot_risks(risks, png)
    out_html = out_dir / 'risk_report.html'
    generate_html(risks, gp, out_html, lang=args.lang)
    if args.lang == 'id':
        print('Laporan risiko dibuat di', out_html)
    else:
        print('Risk report generated at', out_html)


if __name__ == '__main__':
    main()
