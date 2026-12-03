# nginx – der Empfang unseres Gebäudes

nginx (gesprochen „Engine-X“) ist der **Empfang** des Pflegezentren-Finders.
Jeder Besuch aus dem Internet kommt zuerst hier an. Der Empfang prüft,
entschlüsselt und schickt die Besucher in die richtige Abteilung.

Diese Seite erklärt das Prinzip. Wie nginx eingerichtet ist und betrieben
wird, steht unter [Mehr Technik](#mehr-technik).

---

## Wo der Empfang steht

Unser Server ist ein **Gebäude** mit mehreren Räumen. Der Empfang ist der
einzige Raum mit einer Tür nach draußen.

```mermaid
flowchart LR
    B([🌐 Besucher<br/>im Browser]) -->|versiegelter Brief<br/>HTTPS| E

    subgraph G["🏢 Unser Gebäude (Server)"]
        E[🛎️ Empfang<br/>nginx]
        F[🗂️ Fachabteilung<br/>App]
        A[🪪 Ausweisstelle<br/>Keycloak]
        R[(🗄️ Archiv<br/>Datenbanken)]
        E -->|Pflegestellen, Suche, E-Mail| F
        E -->|Anmeldung| A
        F --- R
        A --- R
    end
```

Die Fachabteilung, die Ausweisstelle und das Archiv haben **keine eigene Tür
nach draußen**. Wer zu ihnen will, muss am Empfang vorbei.

---

## Der Empfang im Vergleich

| Im Gebäude | Bei uns |
|---|---|
| 🚪 Es gibt **genau eine Eingangstür** | Nur nginx ist aus dem Internet erreichbar |
| ✉️ Besucher bringen **versiegelte Briefe** mit | Der Browser schickt alles verschlüsselt (HTTPS) |
| 🔓 Der Empfang **öffnet das Siegel** und zeigt dabei seinen **Dienstausweis** | nginx entschlüsselt die Verbindung und weist sich mit einem Zertifikat aus |
| 🔁 Der Dienstausweis wird **automatisch erneuert** | Ein kleiner Helfer (certbot) holt alle paar Wochen ein neues Zertifikat |
| 🗺️ Der Empfang **schickt Besucher in die richtige Abteilung** | Anmeldung → Ausweisstelle, alles andere → Fachabteilung |
| 🚷 Die **Chef-Etage ist abgeschlossen** | Die Verwaltung der Ausweisstelle ist von außen gesperrt |
| 🧮 Der Empfang **zählt, wie oft jemand klingelt** | Wer in kurzer Zeit sehr oft anfragt, muss kurz warten |
| ↪️ Wer durch die **Hintertür** kommt, wird zur Vordertür gebracht | Unverschlüsselte Aufrufe werden auf die sichere Adresse umgeleitet |
| 🙅 Wer nach einer **fremden Firma** fragt, bekommt keine Antwort | Aufrufe mit unbekannter Adresse werden abgewiesen |

---

## Was der Empfang macht

So läuft ein Besuch ab, wenn jemand die Seite aufruft:

```mermaid
sequenceDiagram
    autonumber
    actor B as 🌐 Besucher
    participant E as 🛎️ Empfang (nginx)
    participant F as 🗂️ Fachabteilung (App)
    B->>E: klopft an (versiegelter Brief)
    E-->>B: zeigt Dienstausweis (Zertifikat)
    Note over B,E: Beide vereinbaren ein gemeinsames Siegel
    E->>E: Zu oft geklingelt? Dann kurz warten lassen
    E->>E: Welche Abteilung ist zuständig?
    E->>F: reicht die Anfrage weiter, mit Notiz<br/>„kam sicher verschlüsselt an“
    F-->>E: Antwort
    E-->>B: Antwort, wieder versiegelt
```

Wohin der Empfang schickt:

| Wer kommt? | Wohin? |
|---|---|
| Jemand will sich anmelden | 🪪 Ausweisstelle (Keycloak) |
| Jemand will Pflegestellen sehen, pflegen oder E-Mails vorbereiten | 🗂️ Fachabteilung (App) |
| Jemand will in die Verwaltung der Ausweisstelle | 🚷 gesperrt – nur intern über einen gesicherten Zugang |
| Der Ausweis-Helfer muss beweisen, dass uns die Adresse gehört | ein kleiner Ablageordner am Empfang |

---

## Was uns der Empfang bringt

- **Eine Tür statt vieler:** Nur ein Raum muss gegen Angriffe von außen
  gesichert werden. Die Abteilungen dahinter bleiben unsichtbar.
- **Verschlüsselung an einer Stelle:** Die Fachabteilung muss sich nicht um
  Zertifikate kümmern. Der Empfang erledigt das für alle.
- **Schutz vor Überlastung und Datenabgriff:** Das Zählen der Klingeln bremst
  Programme, die massenhaft Daten abfragen wollen.
- **Gesperrte Chef-Etage:** Die Verwaltung der Ausweisstelle ist aus dem
  Internet gar nicht erreichbar.
- **Immer gültiger Ausweis:** Das Zertifikat wird automatisch erneuert. Ein
  täglicher Check warnt, falls das einmal nicht klappt.

---

## Zusammenspiel mit den anderen Räumen

| Raum | Wie der Empfang mit ihm arbeitet |
|---|---|
| 🗂️ [Fachabteilung (App)](../app/README.md) | bekommt fast alle Besucher; erfährt vom Empfang, dass die Verbindung verschlüsselt war |
| 🪪 [Ausweisstelle (Keycloak)](../keycloak/README.md) | bekommt alle, die sich anmelden; ihre Verwaltung schirmt der Empfang ab |
| 🗄️ Archiv (Datenbanken) | hat mit dem Empfang nichts zu tun; nur die Abteilungen dürfen hinein |

Fällt der Empfang aus, ist die Seite von außen nicht erreichbar, auch wenn
alle Abteilungen dahinter noch arbeiten.

Das ganze Gebäude im Überblick: [README im Hauptverzeichnis](../README.md).

---

## Kleines Wörterbuch

| Begriff | Bedeutung |
|---|---|
| **Reverse Proxy** | Ein Empfang vor den eigentlichen Diensten, der Anfragen annimmt und weitergibt |
| **HTTPS / TLS** | Die Verschlüsselung zwischen Browser und Server – der versiegelte Brief |
| **Zertifikat** | Der Dienstausweis des Servers, ausgestellt von einer vertrauenswürdigen Stelle |
| **Let's Encrypt** | Eine kostenlose Stelle, die solche Ausweise ausstellt |
| **certbot** | Der Helfer, der den Ausweis abholt und rechtzeitig erneuert |
| **Rate-Limit** | Die Obergrenze, wie oft jemand in kurzer Zeit klingeln darf |

---

## Mehr Technik

Einrichtung, Dateien, certbot, Deployment und Fehlersuche:
[docs/NGINX.md](../docs/NGINX.md).
