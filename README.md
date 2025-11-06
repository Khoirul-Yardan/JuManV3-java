JuMan - JustManage (Final)
Java 25 + JavaFX 22.0.2 (Maven)
Storage: Documents/JuMan
Theme: Dark Elegant
Backup: single encrypted zip (.jumanbackup)

Run:
 - mvn clean javafx:run
 - or run.bat (Windows) / run.sh (Linux/Mac)

Important: This is a starter app. Backup file is encrypted with app MasterKey.

---

Security audit tool (new)
-------------------------

I've added a lightweight security audit tool in `tools/security_audit.py`. It can scan hosts for common open ports, fetch HTTP/TLS/SSH info, create/check a SHA256 baseline of a data directory (to detect missing/changed files), and generate an HTML report with a network diagram.

Files added:
- `tools/security_audit.py` — main script
- `tools/requirements.txt` — Python dependencies (requests, matplotlib, networkx)

See `tools/` for usage examples and the HTML report output location.

Notes:
- Use the audit tool only on systems/networks you are authorized to test.
- For production-grade scanning, use purpose-built scanners (nmap, openvas, etc.).
