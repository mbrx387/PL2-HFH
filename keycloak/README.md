# Keycloak – die Ausweisstelle unseres Gebäudes

Keycloak ist die **Ausweisstelle** des Pflegezentren-Finders. Hier ist jede
Person registriert, hier wird das Passwort geprüft, und hier gibt es den
Ausweis, auf dem steht, was jemand in der App darf.

Diese Seite erklärt das Prinzip, auch ohne technisches Vorwissen. Wie Keycloak
eingerichtet ist und betrieben wird, steht unter [Mehr Technik](#mehr-technik).

---

## Wo die Ausweisstelle steht

```mermaid
flowchart LR
    P([👤 Person]) -->|1. möchte zur Liste| E[🛎️ Empfang<br/>nginx]
    E --> F[🗂️ Fachabteilung<br/>App]
    F -->|2. „Kein Ausweis?<br/>Bitte zur Ausweisstelle.“| P
    P -->|3. Benutzername,<br/>Passwort, Einmalcode| A[🪪 Ausweisstelle<br/>Keycloak]
    A -->|4. stellt Ausweis aus| P
    P -->|5. zeigt Ausweis| F
    F -->|6. lässt hinein| L[📋 Liste der<br/>Pflegestellen]
```

Die Fachabteilung kennt **keine Passwörter**. Sie lässt nur hinein, wer einen
gültigen, gestempelten Ausweis der Ausweisstelle vorzeigt. Wer ohne Ausweis
kommt, wird freundlich zur Ausweisstelle geschickt und kommt mit Ausweis zurück.

---

## Was uns die Ausweisstelle bringt

Passwörter sicher speichern, Konten nach zu vielen Fehlversuchen sperren,
Zwei-Faktor-Anmeldung, Passwort zurücksetzen: Genau an diesen Stellen
entstehen sonst die meisten Sicherheitslücken. Keycloak ist eine bewährte,
kostenlose Open-Source-Software, die das alles fertig mitbringt.

- **Keine Passwort-Logik in der App:** Die Fachabteilung muss keine einzige
  Zeile dafür enthalten.
- **Das Passwort sieht nur Keycloak**, niemals die App.
- **Rechte an einer Stelle:** Wer was darf, wird zentral über Gruppen geregelt.
- **Offen für später:** Ein Login mit dem HFH-Konto lässt sich anschließen,
  ohne die App umzubauen.

---

## Das Bildwörterbuch

Keycloak benutzt englische Fachbegriffe. So lassen sie sich übersetzen:

| Begriff in Keycloak | Im Bild | Bei uns |
|---|---|---|
| **Realm** | Eine eigenständige Ausweisstelle mit eigenen Akten und Regeln | eine für die App, eine nur zur Verwaltung von Keycloak |
| **Client** | Eine Abteilung, die die Ausweise dieser Stelle akzeptiert | unsere App |
| **User** (Benutzer) | Eine registrierte Person | jede Mitarbeiterin, jeder Mitarbeiter |
| **Group** (Gruppe) | Ein Team; alle Mitglieder bekommen dieselben Rechte | Lesend, Redaktion, Admins |
| **Role** (Rolle) | Eine Berechtigung, die auf dem Ausweis steht | lesen, bearbeiten, verwalten |
| **Token** | Der gestempelte Ausweis selbst | wird nach jedem Login ausgestellt |
| **Session** (Sitzung) | Wie lange der Ausweis gilt | höchstens 8 Stunden |
| **Identity Provider** | Eine Partner-Ausweisstelle, deren Ausweise anerkannt werden | geplant: Login mit HFH-Konto |

---

## Wie die Ausweisstelle aufgebaut ist

```mermaid
flowchart TB
    subgraph KC["🪪 Ausweisstelle (Keycloak)"]
        direction TB
        subgraph M["Verwaltungsbereich"]
            ADM["🔑 Verwalter-Konto<br/>pflegt die Ausweisstelle"]
        end
        subgraph H["Bereich für unsere App"]
            direction LR
            U["👤 Person"] -->|ist Mitglied| G["👥 Gruppe<br/>Lesend · Redaktion · Admins"]
            G -->|trägt| R["🎫 Rolle<br/>lesen · bearbeiten · verwalten"]
            R -->|gilt in der| C["🗂️ Fachabteilung<br/>App"]
        end
        ADM -.->|verwaltet| H
    end
    DB[("🗄️ Archiv<br/>eigene Akten der Ausweisstelle")]
    KC --- DB
```

- **Rechte werden über Gruppen vergeben**, nicht an jede Person einzeln. Neue
  Kolleginnen und Kollegen kommen einfach in die passende Gruppe.
- **Der Verwaltungsbereich** ist nur für die Pflege der Ausweisstelle da.
  Normale Nutzerinnen und Nutzer gehören nicht hinein.
- **Die Akten der Ausweisstelle** liegen in einem eigenen Archiv, getrennt von
  den Daten der Pflegestellen.

---

## Der Login Schritt für Schritt

```mermaid
sequenceDiagram
    autonumber
    actor P as 👤 Person
    participant F as 🗂️ Fachabteilung (App)
    participant A as 🪪 Ausweisstelle (Keycloak)
    P->>F: Seite aufrufen
    F-->>P: Kein Ausweis – bitte zur Ausweisstelle
    P->>A: Benutzername + Passwort (+ Einmalcode)
    A-->>P: Abholschein
    P->>F: Abholschein abgeben
    F->>A: Abholschein + eigenes Geheimnis eintauschen
    A-->>F: Ausweis
    F-->>P: Willkommen – die Liste wird angezeigt
```

Das Besondere an diesem Ablauf:

- Der Browser bekommt nur einen **wertlosen Abholschein**. Den echten Ausweis
  holt die App selbst ab, mit einem Geheimnis, das nur sie kennt.
- Zusätzlich gibt es bei jedem Login ein **Einmal-Geheimnis**. Selbst ein
  abgefangener Abholschein ist damit nutzlos.
- Der Ausweis ist **digital unterschrieben**. Die App erkennt sofort, ob er
  wirklich von unserer Ausweisstelle stammt.

---

## Wer darf was?

| Gruppe | Darf in der App |
|---|---|
| **Lesend** | Liste ansehen und filtern, E-Mails vorbereiten, Versandhistorie ansehen |
| **Redaktion** | zusätzlich Pflegestellen anlegen, ändern und deaktivieren |
| **Admins** | wie Redaktion; dazu Benutzer verwalten, sofern diese Funktion eingeschaltet ist |

- Wer in **keiner** Gruppe ist, kann sich zwar anmelden, sieht aber keine Daten.
- „Admin“ in der App ist **nicht** dasselbe wie ein Verwalter-Konto der
  Ausweisstelle.
- Ändert sich die Gruppe einer Person, wirkt das spätestens nach erneutem
  Anmelden.

---

## Die Schutzmechanismen

| Schutz | Was er tut | Im Bild |
|---|---|---|
| **Sperre nach Fehlversuchen** | Nach 5 falschen Passwörtern wird das Konto vorübergehend gesperrt | Der Schalter schließt nach zu vielen Fehlversuchen |
| **Passwort-Regeln** | Mindestens 12 Zeichen, nicht der Benutzername, keins der letzten 3 Passwörter | Keine Schlüssel, die jeder nachmachen kann |
| **Einmalcode (Zwei-Faktor)** | Neue Konten richten beim ersten Login eine Authenticator-App ein | Ein zweites Schloss: Passwort allein reicht nicht |
| **Begrenzte Sitzungen** | Nach 30 Minuten Untätigkeit oder spätestens 8 Stunden ist eine neue Anmeldung nötig | Der Ausweis läuft ab |
| **Besucherbuch** | Anmeldungen, Fehlversuche und Änderungen werden 30 Tage protokolliert | Wer war wann da? |
| **Keine Selbstregistrierung** | Konten legen nur Admins an | Kein Ausweis ohne Antrag |
| **Verwaltung nur intern** | Der Verwaltungsbereich ist aus dem Internet nicht erreichbar | Die Chef-Etage hat keinen Publikumseingang |

„Passwort vergessen“ ist ausgeschaltet, solange kein E-Mail-Versand
eingerichtet ist. Bis dahin setzt ein Admin das Passwort zurück.

---

## Zusammenspiel mit den anderen Räumen

| Raum | Wie die Ausweisstelle mit ihm arbeitet |
|---|---|
| 🛎️ [Empfang (nginx)](../nginx/README.md) | schickt alle, die sich anmelden wollen, zur Ausweisstelle und schirmt ihren Verwaltungsbereich ab |
| 🗂️ [Fachabteilung (App)](../app/README.md) | prüft die Ausweise und richtet sich nach den Rollen darauf; Admins können dort Benutzer verwalten |
| 🗄️ Archiv | die Ausweisstelle hat ihr eigenes Archiv, getrennt von den Pflegestellen |

Das ganze Gebäude im Überblick: [README im Hauptverzeichnis](../README.md).

---

## Kleines Wörterbuch

| Begriff | Bedeutung |
|---|---|
| **OpenID Connect** | Die gemeinsame Sprache, in der App und Keycloak miteinander sprechen |
| **SSO (Single Sign-On)** | Einmal anmelden, in mehreren Anwendungen angemeldet sein |
| **MFA / OTP** | Anmeldung mit mehreren Faktoren; OTP ist ein 6-stelliger Einmalcode aus einer App |
| **PKCE** | Ein Einmal-Geheimnis pro Login, das abgefangene Abholscheine wertlos macht |
| **Admin-Konsole** | Die Verwaltungsoberfläche von Keycloak |
| **Theme** | Das Aussehen der Login-Seite; bei uns in den Farben der App |

---

## Mehr Technik

Einrichtung, Einstellungen, Aufgaben in der Admin-Konsole, Updates und
Fehlersuche: [docs/KEYCLOAK.md](../docs/KEYCLOAK.md).
