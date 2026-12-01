# Responsible OSINT with DorkLab

## 1. What Google dorking is

Google dorking means using advanced search operators such as `site:`, `filetype:`, `intitle:` and `inurl:` to
narrow search results. The search engine has already crawled and indexed the pages. A dork does not break into
anything; it finds what is **already public by mistake**: open folders, leaked configuration files, old backups,
error pages and documents that were never meant to be indexed.

The same query can serve a defender or an attacker. The difference is **permission** and **what you do next**.
DorkLab is built so that the responsible way is the only easy way.

## 2. How DorkLab enforces responsible use

| Control | What it does |
|---|---|
| **Engagements** | Every real assessment starts as an engagement with a named owner and an explicit list of domains (the scope). |
| **Authorisation note** | The engagement must record who gave permission, a reference (e-mail, letter, ticket), the date, and a ticked declaration. A future date is rejected. |
| **Live Gate** | Every live search goes through the server route `/go`. A search aimed at a website is allowed only for the practice domain example.com, for domains of an engagement that is signed, active and inside its testing window, or for a public research platform (GitHub, arXiv, IMDb and others) when it looks for information rather than exposed data. A search without `site:` is allowed for research but blocked when it hunts for leaks on other people's sites. Anything else gets a "Blocked" page and nothing is sent. |
| **No open-web exposure hunting** | A query without `site:` may search for information (books, games, tutorials), but one that hunts for exposures on other people's sites (sensitive file types, open folders, logins, passwords, keys) is blocked. |
| **No piracy searches** | The AI assistant refuses to build searches for pirated films, games or books and offers legal searches instead. |
| **Scope changes need a new signature** | Adding a domain to an engagement removes the signature until it is signed again. |
| **Practice by default** | Every playbook and every assistant suggestion uses `example.com`, reserved by RFC 2606. |
| **No automation** | DorkLab opens one search when you click. It never scrapes or downloads results. |
| **Accountability** | Every copy, open and pin is logged with its engagement, and exported in the engagement report. |
| **Fix-first findings** | Every finding has a remediation field, and every playbook ships with its fix. |

## 3. Rules for the user

1. **Search only what you own or are authorised to assess**, and record that permission in an engagement.
2. **Look, do not touch.** If a result shows an exposed file, do not download it, open it repeatedly or share it.
   Record the URL in a finding, never the data itself.
3. **Report responsibly.** Give the PDF engagement report privately to the domain owner and your guide. Allow time
   for the fix before discussing it anywhere.
4. **Close the engagement** when testing ends. The Live Gate then locks its domains again.

## 4. The legal side (India)

* **Information Technology Act, 2000, Sections 43 and 66:** accessing or downloading data from a computer system
  without the owner's permission can be an offence, even if the file was easy to reach.
* **Digital Personal Data Protection Act, 2023:** personal data found by accident must not be collected, stored or shared.
* **Search engine terms of service:** automated querying and scraping are not allowed.

Finding that a file is indexed is not illegal. **Opening, downloading or using** someone else's exposed data without
permission can be. When in doubt, stop and ask the owner.

## 5. How defenders fix what dorks find

* Turn off directory listing (`autoindex off` in Nginx, `Options -Indexes` in Apache).
* Keep `.env`, `.git`, backups, keys and logs outside the public web root; rotate any secret that was exposed.
* Turn off debug mode and detailed error pages in production; delete `phpinfo` files.
* Put admin panels and staging sites behind a VPN, IP allow-list, password or MFA.
* Add `noindex` headers to internal pages and use the search engine's removal tool for content already indexed.
  `robots.txt` alone is not security: it is public and only asks crawlers to stay away.

## 6. Paper scope and authorisation note

DorkLab records the authorisation inside each engagement. If your guide also wants a signed paper copy, use this.

```
SCOPE AND AUTHORISATION NOTE

Student name:        ______________________________
Enrolment number:    ______________________________
Course / semester:   ______________________________
Guide:               ______________________________

Domains in scope (owned by me or with written permission from the owner):
  1. ____________________________   Owner / permission from: ____________________
  2. ____________________________   Owner / permission from: ____________________

Activities allowed:  Passive search-engine queries only (Google, Bing, DuckDuckGo).
                     No scanning, no logins, no downloading of exposed files.
Testing period:      From ____/____/______  to  ____/____/______

Findings will be reported only to the domain owner and my guide, and will not be shared publicly.

Student signature: ____________________   Date: ____/____/______
Guide signature:   ____________________   Date: ____/____/______
```
