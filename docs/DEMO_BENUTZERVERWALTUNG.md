# Vorführung: Benutzerverwaltung

Dauer etwa 10 Minuten. Vorher: Benutzerverwaltung eingeschaltet
(`docs/BETRIEB.md`), Anmeldung als Admin, ein privates Browserfenster bereit.

1. **Anlegen:** Menüpunkt „Benutzer“, „Benutzer anlegen“. Demo-Konto mit
   Benutzername, E-Mail und Gruppe „Lesend“ eintragen.
2. **Startpasswort kopieren:** Im Dialog „Kopieren“ wählen. Das Passwort wird
   nur dieses eine Mal angezeigt.
3. **Erstlogin (privates Fenster):** Mit dem Demo-Konto und dem Startpasswort
   anmelden, neues Passwort setzen und den OTP-Authenticator einrichten.
4. **Gruppe ändern:** Im Hauptfenster in der Zeile des Demo-Kontos „⋯“, Gruppe
   auf „Redaktion“ ändern. Die Liste zeigt die neue Gruppe. Die Änderung
   widerruft den Zugriff und beendet die Keycloak-Sitzung: Das private Fenster
   ist danach abgemeldet. Dort erneut anmelden (Passwort und OTP): Jetzt sind
   die Rechte von „Redaktion“ sichtbar, z. B. der Bereich „Datenpflege“.
5. **Deaktivieren:** „⋯“, „Deaktivieren“, bestätigen. Im privaten Fenster die
   Seite neu laden oder eine Suche starten (ein Wechsel der Ansicht sendet
   keine Anfrage): Es erscheint die Login-Seite, und das Konto kommt nicht mehr
   hinein.
6. **Protokoll zeigen:** Unter der Tabelle stehen die letzten Aktionen
   (anlegen, Gruppe geändert, deaktiviert) mit Zeit und Akteur. „Weitere laden“
   zeigt ältere Einträge.
7. **Aufräumen:** „⋯“, „Löschen“, Demo-Konto bestätigen. Das Protokoll
   enthält nun auch den Löscheintrag.
