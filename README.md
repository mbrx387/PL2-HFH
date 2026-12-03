# PL2-HFH – Pflegezentren-Finder

Ein Verzeichnis von Pflege- und Beratungsstellen für die Arbeit mit pflegenden
Angehörigen. Entstanden als Hochschulprojekt: eine Datenbank zur
Bedarfsermittlung pflegender Angehöriger.

Diese Seite gibt einen Überblick in Bildern. Wer tiefer einsteigen will,
findet im [Wegweiser](#wegweiser) die technischen Dokumente.

---

## Was man damit tun kann

- 🔎 **Stellen finden:** Pflege- und Beratungsstellen durchsuchen und nach Ort,
  Bundesland oder Angebot filtern.
- ✍️ **Daten pflegen:** Stellen anlegen, ändern oder deaktivieren, wenn sich
  etwas ändert.
- ✉️ **Rundschreiben vorbereiten:** Ausgewählte Stellen per BCC anschreiben,
  über das **eigene Mailprogramm** (z. B. Outlook, Apple Mail, Thunderbird).
  Der Server selbst verschickt keine E-Mails.
- ◷ **Nachvollziehen:** Eine Versandhistorie hält fest, wer wann wen
  angeschrieben hat.
- 🔐 **Sicher anmelden:** Nur wer ein Konto hat, kommt hinein, und jeder sieht
  nur, was er sehen darf.

---

## Das Gebäude

Stell dir unseren Server als **Gebäude** vor. Jede Komponente ist ein Raum
mit einer klaren Aufgabe.

```mermaid
flowchart LR
    P([👤 Mitarbeiterin<br/>im Browser]) -->|versiegelter Brief<br/>HTTPS| E

    subgraph G["🏢 Unser Gebäude (Server)"]
        E[🛎️ Empfang<br/>nginx]
        A[🪪 Ausweisstelle<br/>Keycloak]
        F[🗂️ Fachabteilung<br/>App]
        R[(🗄️ Archiv<br/>Datenbank)]
        E -->|Anmeldung| A
        E -->|alles andere| F
        F -.->|prüft Ausweis| A
        F <--> R
    end

    L[📦 Lieferant<br/>wöchentlicher Datenimport] --> R
    F -->|Entwurf| M[✉️ eigenes<br/>Mailprogramm]
```

| Raum | Komponente | Aufgabe |
|---|---|---|
| 🛎️ **Empfang** | nginx | Einzige Tür nach draußen. Öffnet die versiegelten Briefe, schickt Besucher in die richtige Abteilung, hält Unerwünschte fern. |
| 🪪 **Ausweisstelle** | Keycloak | Prüft, wer jemand ist, und stellt einen Ausweis aus, auf dem steht, was diese Person darf. |
| 🗂️ **Fachabteilung** | App | Hier wird gearbeitet: suchen, pflegen, Rundschreiben vorbereiten, Historie ansehen. |
| 🗄️ **Archiv** | Datenbank | Bewahrt die Pflegestellen und die Versandhistorie dauerhaft auf. |
| 📦 **Lieferant** | Datenimport | Bringt einmal pro Woche einen frischen Datenbestand ins Archiv. Von Hand gepflegte Einträge bleiben dabei erhalten. |

Es gibt das Gebäude zweimal: ein **Testgebäude**, in dem jede Änderung zuerst
ausprobiert wird, und das **echte Gebäude**, mit dem gearbeitet wird. Eine
Änderung kommt erst ins echte Gebäude, wenn sie im Testgebäude funktioniert hat.

---

## Die Räume im Einzelnen

| Raum | Bildliche Erklärung |
|---|---|
| 🛎️ Empfang | [nginx/README.md](nginx/README.md) |
| 🪪 Ausweisstelle | [keycloak/README.md](keycloak/README.md) |
| 🗂️ Fachabteilung | [app/README.md](app/README.md) |

---

## Warum so gebaut?

- **Eine Tür, viele geschützte Räume:** Nur der Empfang ist von außen
  erreichbar. Alles andere ist dahinter verborgen.
- **Bewährte Bausteine statt Eigenbau:** Für Anmeldung und Verschlüsselung
  nutzen wir erprobte Open-Source-Software, statt das selbst zu programmieren.
- **Klein und überschaubar:** Ein einzelner Server, wenige Räume, kein
  Baukasten, der mehr Pflege braucht als er nützt.
- **Datenschutz mitgedacht:** Keine Mail-Zugangsdaten auf dem Server, Rechte
  nach Rollen, jede Verbindung verschlüsselt.

---

## Wegweiser

| Ich will … | Lies … |
|---|---|
| verstehen, was eine Komponente macht | die READMEs oben unter [Die Räume im Einzelnen](#die-räume-im-einzelnen) |
| wissen, warum die Architektur so ist und wie sie geschützt ist | [docs/ARCHITEKTUR.md](docs/ARCHITEKTUR.md) |
| die Anwendung lokal starten oder Tests laufen lassen | [docs/ENTWICKLUNG.md](docs/ENTWICKLUNG.md) |
| einen Server einrichten oder betreiben (Backups, Monitoring) | [docs/BETRIEB.md](docs/BETRIEB.md) |
| die App im Code verstehen | [docs/APP.md](docs/APP.md) |
| Keycloak einrichten oder Fehler suchen | [docs/KEYCLOAK.md](docs/KEYCLOAK.md) |
| nginx und Zertifikate einrichten oder Fehler suchen | [docs/NGINX.md](docs/NGINX.md) |
| das Datenbankschema sehen | [docs/DATENBANKSCHEMA.md](docs/DATENBANKSCHEMA.md) |
| wissen, wie der wöchentliche Import funktioniert | [docs/ImportSkript.md](docs/ImportSkript.md), [docs/GetDataFromAPI.md](docs/GetDataFromAPI.md) |
| wissen, was fertig ist und was als Nächstes kommt | [docs/ROADMAP.md](docs/ROADMAP.md) |
