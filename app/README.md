# App – die Fachabteilung unseres Gebäudes

Die App ist die **Fachabteilung** des Pflegezentren-Finders. Hier wird die
eigentliche Arbeit erledigt: Pflege- und Beratungsstellen finden, ihre Daten
aktuell halten und Rundschreiben an sie vorbereiten.

Diese Seite erklärt das Prinzip. Wie die App technisch aufgebaut ist, steht
unter [Mehr Technik](#mehr-technik).

---

## Wo die Fachabteilung steht

```mermaid
flowchart LR
    P([👤 Mitarbeiterin]) --> E[🛎️ Empfang<br/>nginx]
    subgraph G["🏢 Unser Gebäude (Server)"]
        E --> F[🗂️ Fachabteilung<br/>App]
        F -.->|Ausweis prüfen| A[🪪 Ausweisstelle<br/>Keycloak]
        F <--> R[(🗄️ Archiv<br/>Pflegestellen, Historie)]
        L[📦 Lieferant<br/>wöchentlicher Import] --> R
    end
    F -->|Entwurf mit Adressen| M[✉️ eigenes<br/>Mailprogramm]
```

Die Fachabteilung arbeitet nur mit Personen, die einen gültigen Ausweis der
[Ausweisstelle](../keycloak/README.md) haben. Besucher kommen immer über den
[Empfang](../nginx/README.md).

---

## Was man in der Fachabteilung tun kann

| Bereich | Was man dort tut |
|---|---|
| ⌂ **Übersicht** | Auf einen Blick: wie viele Stellen im Verzeichnis sind, wie viele gerade ausgewählt sind, wie viele Rundschreiben dokumentiert sind – und eine kurze Anleitung |
| ▤ **Einrichtungen** | Pflege- und Beratungsstellen suchen und filtern, nach Name, Ort, Postleitzahl, Bundesland oder Angebot; Stellen für ein Rundschreiben auswählen |
| ＋ **Datenpflege** | Stellen anlegen, ändern oder deaktivieren |
| ✉ **E-Mail-Zentrale** | Ein Rundschreiben an die ausgewählten Stellen vorbereiten |
| ◷ **Versandhistorie** | Nachsehen, wer wann welches Rundschreiben vorbereitet hat, und festhalten, ob es wirklich verschickt wurde |
| ♙ **Benutzer** | Konten anlegen, sperren, einer Gruppe zuordnen *(optional – wird vom Betrieb eingeschaltet)* |

---

## Wer darf was?

Was jemand sieht, hängt von seinem Ausweis ab. Die Gruppen vergibt die
[Ausweisstelle](../keycloak/README.md#wer-darf-was).

| | Lesend | Redaktion | Admins |
|---|:-:|:-:|:-:|
| Übersicht, Einrichtungen suchen | ✅ | ✅ | ✅ |
| E-Mail-Zentrale, Versandhistorie | ✅ | ✅ | ✅ |
| Datenpflege | – | ✅ | ✅ |
| Benutzer verwalten (wenn eingeschaltet) | – | – | ✅ |

---

## Wie ein Rundschreiben entsteht

Die App verschickt **selbst keine E-Mails**. Sie bereitet alles vor und
übergibt es an das Mailprogramm auf dem eigenen Rechner (z. B. Outlook,
Apple Mail oder Thunderbird).

```mermaid
flowchart LR
    A[▤ Stellen<br/>auswählen] --> B[✉ Text<br/>schreiben]
    B --> C[📦 App packt die Adressen<br/>in Pakete à höchstens 20]
    C --> D[✉️ Pro Paket öffnet sich<br/>ein Entwurf im Mailprogramm]
    D --> E[📤 Person schickt<br/>selbst ab]
    C --> H[◷ Versandhistorie<br/>notiert die Übergabe]
    E -.->|von Hand bestätigen:<br/>„Versendet“| H
```

- Die Adressen stehen im **BCC**, sodass sich die Stellen gegenseitig nicht sehen.
- Große Auswahlen werden in mehrere Pakete geteilt, weil Mailprogramme nur
  eine begrenzte Zahl an Adressen auf einmal annehmen.
- Ob eine Mail wirklich abgeschickt wurde, sieht die App nicht. Deshalb
  bestätigt man das in der Versandhistorie von Hand.

---

## Woher die Daten kommen

- 📦 **Der Lieferant:** Einmal pro Woche kommt automatisch ein frischer
  Datenbestand aus einer öffentlichen Quelle und wird ins Archiv übernommen.
- ✍️ **Die Redaktion:** Stellen, die von Hand angelegt oder geändert wurden,
  sind als „manuell gepflegt“ markiert. Der wöchentliche Import überschreibt
  sie nicht.

---

## Was uns die Fachabteilung bringt

- **Ein gemeinsames Verzeichnis** statt verstreuter Listen und Tabellen.
- **Gezielte Rundschreiben** an genau die Stellen, die man braucht, in wenigen Klicks.
- **Keine Mail-Zugangsdaten auf dem Server:** Weil das eigene Mailprogramm
  verschickt, kann niemand die App zum Versenden von Spam missbrauchen.
- **Nachvollziehbarkeit:** Die Versandhistorie zeigt, wer wann wen angeschrieben hat.
- **Klare Rechte:** Wer nur lesen soll, kann nichts aus Versehen ändern.

---

## Zusammenspiel mit den anderen Räumen

| Raum | Wie die Fachabteilung mit ihm arbeitet |
|---|---|
| 🛎️ [Empfang (nginx)](../nginx/README.md) | bringt alle Besucher, verschlüsselt und gezählt |
| 🪪 [Ausweisstelle (Keycloak)](../keycloak/README.md) | stellt die Ausweise aus, die die Fachabteilung prüft; Admins verwalten über die App dort Konten |
| 🗄️ Archiv (Datenbank) | bewahrt Pflegestellen und Versandhistorie auf |
| 📦 Lieferant (Import) | füllt das Archiv jede Woche mit frischen Daten |

Das ganze Gebäude im Überblick: [README im Hauptverzeichnis](../README.md).

---

## Mehr Technik

Aufbau, Schnittstellen, Login im Code, Datenquelle:
[docs/APP.md](../docs/APP.md).
