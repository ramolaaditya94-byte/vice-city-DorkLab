# DorkLab Dork Template Library (Playbooks)

24 playbooks in 15 categories: 3 Critical, 5 High, 8 Medium, 1 Low, 7 Info.

The library has two kinds of template:

* **18 exposure-awareness playbooks** (14 categories). Each uses `example.com`, a domain reserved for documentation (RFC 2606). In the app, an engagement's **Recon Pack** swaps `example.com` for the engagement's authorised domain, and the **Live Gate** opens a search only when that engagement's authorisation note is signed. Each one says what it finds, why it matters and how to fix it.
* **6 OSINT Research playbooks** (severity Info). They search public research platforms such as GitHub, OWASP, arXiv and HackerOne for learning material. They show what a dork can do that a normal search cannot, and each one says what you learn from it.

Every playbook has a **Use in Studio** button that loads it into the Query Studio fields for review before it is run.

## Quick index

| # | Playbook | Category | Severity |
|---|---|---|---|
| 1 | Environment and config files | Configuration Files | Critical |
| 2 | Private SSH keys in open folders | Credentials and Keys | Critical |
| 3 | Database dump files | Database Exports | Critical |
| 4 | Backup and old files | Backup Files | High |
| 5 | Passwords in text files | Credentials and Keys | High |
| 6 | Open directory listings | Directory Listings | High |
| 7 | Spreadsheets marked confidential | Exposed Documents | High |
| 8 | Exposed Git folders | Source Code Exposure | High |
| 9 | API documentation pages | API Documentation | Medium |
| 10 | Error and debug pages | Error Pages | Medium |
| 11 | PHP info pages | Error Pages | Medium |
| 12 | Public PDF documents | Exposed Documents | Medium |
| 13 | Log files | Log Files | Medium |
| 14 | Admin paths in URLs | Login Pages | Medium |
| 15 | Sensitive keywords in documents | Sensitive Keywords | Medium |
| 16 | Test and staging pages | Test and Staging | Medium |
| 17 | Login pages | Login Pages | Low |
| 18 | Subdomain discovery | Attack Surface | Info |
| 19 | Awesome OSINT lists | OSINT Research | Info |
| 20 | Disclosed bug reports | OSINT Research | Info |
| 21 | Dorking cheat sheets | OSINT Research | Info |
| 22 | Google Hacking Database | OSINT Research | Info |
| 23 | New web security research | OSINT Research | Info |
| 24 | OWASP Top 10 papers | OSINT Research | Info |

## Categories

| Category | Playbooks | What it teaches |
|---|---|---|
| API Documentation | 1 | Public API docs reveal endpoints and parameters an attacker could study. |
| Attack Surface | 1 | Subdomains and services that widen what an organisation exposes. |
| Backup Files | 1 | Old copies such as .bak files that still sit on a live server. |
| Configuration Files | 1 | Settings files that can hold database passwords and API keys. |
| Credentials and Keys | 2 | Passwords, tokens and private keys published by mistake. |
| Database Exports | 1 | SQL dumps that may contain whole tables of user data. |
| Directory Listings | 1 | Folders shown as an 'Index of' list because the server lets anyone browse them. |
| Error Pages | 2 | Stack traces and debug pages that reveal software versions and file paths. |
| Exposed Documents | 2 | Spreadsheets and documents that were meant to stay internal. |
| Log Files | 1 | Logs that record users, addresses and errors. |
| Login Pages | 2 | Admin and sign-in portals that should not be found by search engines. |
| OSINT Research | 6 | Learning searches on public platforms: tool lists, papers, guides and disclosed reports. |
| Sensitive Keywords | 1 | Pages marked confidential or internal that were indexed anyway. |
| Source Code Exposure | 1 | Version-control folders such as .git that can leak a site's source code. |
| Test and Staging | 1 | Test copies of a site that are usually weaker than the real one. |

## Operator reference

| Operator | What it does | Defender's view |
|---|---|---|
| `site:` | Limits results to one domain or subdomain. | Check what your own domain exposes: site:yourcompany.com |
| `filetype:` | Returns only files of one type, such as pdf, xlsx or env. | Documents and config files are often published by mistake. Remove them or block indexing. |
| `ext:` | Same as filetype: (also understood by Bing). | Treat it exactly like filetype:. |
| `intitle:` | The words must appear in the page title. | Default titles such as 'Index of' or 'Login' reveal software and open folders. |
| `allintitle:` | Every following word must appear in the title. | Use for precise title matches. |
| `inurl:` | The text must appear in the page address (URL). | Paths like /admin or /backup in URLs show where sensitive pages live. |
| `allinurl:` | Every following word must appear in the URL. | Use for precise URL matches. |
| `intext:` | The words must appear in the page body. | Error messages and keywords in page text can leak internal details. |
| `allintext:` | Every following word must appear in the page body. | Use for precise text matches. |
| `after:` | Only pages dated after this day (YYYY-MM-DD). | Find recently published exposure first. |
| `before:` | Only pages dated before this day (YYYY-MM-DD). | Find old pages that are still indexed. |
| `"..."` | Matches the exact phrase, word for word. | Use it for error messages and labels. |
| `OR` | Either side may match. Must be written in capitals. | Group alternatives in brackets: `(pdf OR docx)`. |
| `-word` | Excludes pages containing the word. | Remove noise such as test or demo pages. |
| `site:*.domain` | Any subdomain of the domain. | Find forgotten subdomains. |
| `(a OR b)` | Brackets group alternatives so OR applies only inside them. | `(site:imdb.com OR site:letterboxd.com)` |
| `-site:` / `-filetype:` | Removes a whole site or file type from the results. | Drop mirrors and copies. |
| `a..b` | Any number in the range, including prices such as `$50..$100`. | Narrow to years or prices. |
| `*` | Wildcard for one word inside a phrase. | `"how to * a dork"` |

Retired operators that the syntax checker flags: `cache:`, `daterange:`, `inanchor:`, `info:`, `link:`, `related:`.

## Playbooks by category

### API Documentation

**API documentation pages** (severity: Medium)

```
site:example.com (inurl:swagger OR intitle:"api documentation")
```

- **Finds:** Interactive API documentation that is publicly indexed.
- **Why it matters:** Shows every API endpoint, which helps attackers map the system.
- **How to fix:** Put internal API docs behind authentication or remove them from production.
- **Operators used:** `intitle:`, `inurl:`, `site:`

### Attack Surface

**Subdomain discovery** (severity: Info)

```
site:*.example.com -www
```

- **Finds:** Indexed subdomains of the domain, excluding the main www site.
- **Why it matters:** Forgotten subdomains are often old, unpatched and unmonitored.
- **How to fix:** Keep an inventory of subdomains and shut down or protect the ones nobody owns.
- **Operators used:** `site:`

### Backup Files

**Backup and old files** (severity: High)

```
site:example.com (filetype:bak OR filetype:old OR filetype:zip)
```

- **Finds:** Backup copies and archives left on the web server.
- **Why it matters:** Backups often contain full source code or database copies.
- **How to fix:** Store backups outside the web root and delete old copies from the server.
- **Operators used:** `filetype:`, `site:`

### Configuration Files

**Environment and config files** (severity: Critical)

```
site:example.com (filetype:env OR filetype:ini OR filetype:yml)
```

- **Finds:** Configuration files that may contain passwords or API keys.
- **Why it matters:** A single leaked .env file can expose database passwords and cloud keys.
- **How to fix:** Never place config files inside the web root; rotate any key that was exposed.
- **Operators used:** `filetype:`, `site:`

### Credentials and Keys

**Private SSH keys in open folders** (severity: Critical)

```
site:example.com intitle:"index of" (id_rsa OR id_ed25519)
```

- **Finds:** Open folders that list private SSH key files.
- **Why it matters:** A private key gives direct server access to anyone who downloads it.
- **How to fix:** Remove the key, revoke it on every server that trusts it, and turn off directory listing.
- **Operators used:** `intitle:`, `site:`

**Passwords in text files** (severity: High)

```
site:example.com filetype:txt intext:password
```

- **Finds:** Plain text files on the domain that mention a password.
- **Why it matters:** Notes and exports sometimes contain real passwords in clear text.
- **How to fix:** Delete the file, change every password it contained, and store secrets in a password manager.
- **Operators used:** `filetype:`, `intext:`, `site:`

### Database Exports

**Database dump files** (severity: Critical)

```
site:example.com filetype:sql "INSERT INTO"
```

- **Finds:** SQL dump files containing table data.
- **Why it matters:** A database dump can expose every user record at once.
- **How to fix:** Remove dumps from public folders immediately and treat the data as breached.
- **Operators used:** `filetype:`, `site:`

### Directory Listings

**Open directory listings** (severity: High)

```
site:example.com intitle:"index of"
```

- **Finds:** Server folders that show a raw file list instead of a web page.
- **Why it matters:** Open listings let anyone browse and download every file in the folder.
- **How to fix:** Turn off directory listing in the web server (Options -Indexes in Apache, autoindex off in Nginx).
- **Operators used:** `intitle:`, `site:`

### Error Pages

**Error and debug pages** (severity: Medium)

```
site:example.com intext:"stack trace" OR intext:"warning: mysql"
```

- **Finds:** Pages that show programming errors or database warnings.
- **Why it matters:** Error pages reveal software versions and file paths that help attackers.
- **How to fix:** Turn off debug mode in production and show a generic error page instead.
- **Operators used:** `intext:`, `site:`

**PHP info pages** (severity: Medium)

```
site:example.com inurl:phpinfo intitle:"phpinfo()"
```

- **Finds:** Diagnostic pages that print the full PHP configuration.
- **Why it matters:** They reveal software versions, file paths and sometimes environment secrets.
- **How to fix:** Delete phpinfo files from production servers.
- **Operators used:** `intitle:`, `inurl:`, `site:`

### Exposed Documents

**Spreadsheets marked confidential** (severity: High)

```
site:example.com (filetype:xlsx OR filetype:csv) "confidential"
```

- **Finds:** Finds spreadsheets on the domain that contain the word 'confidential'.
- **Why it matters:** Spreadsheets often hold contact lists, prices or staff data.
- **How to fix:** Move sensitive sheets behind a login and ask the search engine to remove cached copies.
- **Operators used:** `filetype:`, `site:`

**Public PDF documents** (severity: Medium)

```
site:example.com filetype:pdf
```

- **Finds:** Lists every PDF that search engines have indexed on the domain.
- **Why it matters:** Shows whether reports, invoices or internal documents were published by mistake.
- **How to fix:** Review the list, remove files that should be private, and add noindex headers to internal folders.
- **Operators used:** `filetype:`, `site:`

### Log Files

**Log files** (severity: Medium)

```
site:example.com filetype:log
```

- **Finds:** Application or server logs that were indexed.
- **Why it matters:** Logs can reveal internal paths, usernames, IP addresses and errors.
- **How to fix:** Write logs outside the web root and block the .log extension in the web server.
- **Operators used:** `filetype:`, `site:`

### Login Pages

**Admin paths in URLs** (severity: Medium)

```
site:example.com inurl:admin
```

- **Finds:** Indexed addresses on the domain that contain '/admin'.
- **Why it matters:** Reveals admin panels that search engines have found.
- **How to fix:** Restrict admin paths by IP or VPN and disallow them in robots.txt (robots.txt is not security on its own).
- **Operators used:** `inurl:`, `site:`

**Login pages** (severity: Low)

```
site:example.com intitle:"login"
```

- **Finds:** Pages on the domain whose title contains 'login'.
- **Why it matters:** Shows which sign-in pages are publicly visible and indexed.
- **How to fix:** Keep admin logins off the public internet or protect them with MFA and rate limits.
- **Operators used:** `intitle:`, `site:`

### OSINT Research

**Awesome OSINT lists** (severity: Info)

```
site:github.com inurl:awesome-osint
```

- **Finds:** Curated GitHub lists of OSINT tools and techniques.
- **Why it matters:** A normal search for "osint" returns news and ads; site: plus inurl: lands directly on the curated lists.
- **What you learn:** Bookmark the lists and study the tools in your lab.
- **Operators used:** `inurl:`, `site:`

**Disclosed bug reports** (severity: Info)

```
site:hackerone.com inurl:reports "information disclosure"
```

- **Finds:** Public bug bounty reports about information disclosure.
- **Why it matters:** Shows real cases where exposed data was reported responsibly and fixed.
- **What you learn:** Note how each report proves impact without abusing the data.
- **Operators used:** `inurl:`, `site:`

**Dorking cheat sheets** (severity: Info)

```
filetype:pdf "google dorking" (cheatsheet OR guide)
```

- **Finds:** Printable PDF guides to search operators.
- **Why it matters:** filetype:pdf removes every web page and keeps only documents.
- **What you learn:** Keep one next to you while practising.
- **Operators used:** `filetype:`

**Google Hacking Database** (severity: Info)

```
site:exploit-db.com intitle:"google hacking"
```

- **Finds:** Exploit-DB's public catalogue of known dorks.
- **Why it matters:** Shows how security researchers document dork patterns so defenders can test their own sites.
- **What you learn:** Compare its entries with the playbooks here.
- **Operators used:** `intitle:`, `site:`

**New web security research** (severity: Info)

```
site:arxiv.org "web vulnerability" after:2025-01-01
```

- **Finds:** Recent academic papers about web vulnerabilities.
- **Why it matters:** after: keeps only new work, something an ordinary search cannot guarantee.
- **What you learn:** Read the abstracts to see where research is heading.
- **Operators used:** `after:`, `site:`

**OWASP Top 10 papers** (severity: Info)

```
site:owasp.org filetype:pdf "top 10"
```

- **Finds:** Official OWASP Top 10 documents in PDF.
- **Why it matters:** filetype: and site: together return only the official papers, not blog copies.
- **What you learn:** The Top 10 lists the most common web application risks.
- **Operators used:** `filetype:`, `site:`

### Sensitive Keywords

**Sensitive keywords in documents** (severity: Medium)

```
site:example.com "internal use only" OR "not for distribution"
```

- **Finds:** Pages and files labelled as internal.
- **Why it matters:** Labels like these mark content that was never meant to be public.
- **How to fix:** Search your own domain regularly and remove anything labelled internal.
- **Operators used:** `site:`

### Source Code Exposure

**Exposed Git folders** (severity: High)

```
site:example.com inurl:".git" intitle:"index of"
```

- **Finds:** Version-control folders published with the website.
- **Why it matters:** A public .git folder can let anyone rebuild the full source code and its history.
- **How to fix:** Block access to /.git in the web server and deploy without the repository folder.
- **Operators used:** `intitle:`, `inurl:`, `site:`

### Test and Staging

**Test and staging pages** (severity: Medium)

```
site:example.com (inurl:test OR inurl:staging OR inurl:dev)
```

- **Finds:** Development or test versions of the site that are publicly reachable.
- **Why it matters:** Test sites are usually less protected than the live site.
- **How to fix:** Protect staging sites with a password or IP allow-list and block indexing.
- **Operators used:** `inurl:`, `site:`

## Severity scale

| Severity | Meaning |
|---|---|
| Critical | Secrets or full data exposed now: keys, passwords, database dumps |
| High | Sensitive files or folders anyone can download |
| Medium | Information that helps an attacker: versions, paths, admin pages |
| Low | Minor exposure with little direct impact |
| Info | Worth knowing, nothing to fix yet |

## Adding a playbook

Add an entry to `utils/playbooks_data.py` with `title`, `category`, `dork` (using `site:example.com` for an exposure check, or a public research platform for a research search), `description`, `purpose`, `remediation` and `severity`, then restart DorkLab. New titles are added to the database automatically at start-up.
