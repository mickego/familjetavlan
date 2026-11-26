# Familjetavlan för Home Assistant

Egen version av en familjetavla (som FridgeBoard) som körs som **Home Assistant-tillägg** + **Android-app** (telefon, surfplatta, Google TV).

```
familjetavla/   ← Home Assistant-tillägget (server + webbgränssnitt)
android/        ← Android-appen (WebView), byggs av GitHub Actions
.github/workflows/android.yml
repository.yaml
```

## Installera tillägget
**Via GitHub (rekommenderas):** lägg repot i `mickego/ha-addons` (eller eget repo) → Home Assistant → Inställningar → Tillägg → Tilläggsbutik → ⋮ → *Databaser* → klistra in repo-adressen → installera **Familjetavlan**.

**Lokalt:** kopiera mappen `familjetavla/` till `/addons/familjetavla/` på Home Assistant (Samba/SSH) → Tilläggsbutik → ⋮ → *Sök efter uppdateringar* → *Lokala tillägg* → Installera → Starta.

Se `familjetavla/DOCS.md` för all användning (kalendrar, notiser, sensorer, rest_command).

## Android-appen
Pusha repot till GitHub. Actions bygger då en signerad APK och lägger den under **Releases** (inte som artifact, så lagringskvoten inte tar slut). Ladda ner `Familjetavlan.apk`, installera och ange `http://<HA-IP>:8765`.
Signeringsnyckeln (`android/app/release.jks`) ligger med i repot med flit så att nya versioner alltid kan installeras över gamla – byt den om repot ska vara publikt och du vill ha en egen.

## Lokal provkörning (utan Home Assistant)
```bash
pip install aiohttp
DATA_DIR=./data PORT=8765 python3 familjetavla/rootfs/app/server.py
# öppna http://localhost:8765
```

## Att veta
- Gränssnittet är på svenska.
- Kalendrar synkas **enkelriktat** (läs) via ICS; egna händelser skapas i tavlan.
- Inte med (än): Apple Reminders/Siri, tvåvägs Google-kalender, medicin/husdjurskort, rutiner med bildsteg, live-resultat, vårdnadsscheman, barnkonton med låsta inställningar.

## Android-bygge och signering (privat förråd)
Signeringsnyckeln ligger **inte** i repot utan i GitHub Secrets. Lägg in fyra secrets (Settings → Secrets and variables → Actions): `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_PASSWORD`, `KEY_ALIAS`. Utan dem stoppar bygget med ett tydligt fel. Samma nyckel måste användas hela tiden, annars kan appen inte uppdateras över den gamla.

### Uppdatering i appen från ett privat förråd
Skapa en *fine-grained personal access token* på GitHub med enbart läsrätt (*Contents: Read-only*) för just det här förrådet. Skriv in den i appens inställningar under *GitHub-token*, tillsammans med *GitHub-förråd* (`användare/repo`).
