# Familjetavlan

En familjetavla för Home Assistant – inspirerad av FridgeBoard. Körs som tillägg hemma hos dig, ingen molntjänst, ingen prenumeration.
*A family board for Home Assistant. Runs locally as an add-on; web UI + Android app.*

## Notis före start (1.5)
Sysslor med klockslag kan ge en push-notis en viss tid före start (formuläret → *🔔 Notis före starttid*). Mottagare: den som ska göra den, alla, eller valda personer. Per tillfälle slår du av/på notisen i Schemat via ✏️ Redigera → tryck på sysslan.

## Appnotiser utan Home Assistant-appen (1.9)
1. Bygg och installera den nya Android-appen på personens telefon.
2. I appen: Inställningar → *Notiser till den här telefonen* → välj personen. Tillåt notiser och *Tillåt i bakgrunden*.
3. I tavlan: Inställningar → Personer → personen → **Notiskanal** = *Familjetavlans Android-app* (eller *Båda*).
Telefonen måste nå servern: hemma-wifi, VPN eller den externa adressen i appens inställningar. HA-notiser fungerar som förut för dem som har kanalen *Home Assistant-appen*. Ett litet permanent notisfält visas (Androids krav för bakgrundstjänster).

## Viloläge: helskärm och kort (1.8)
Inställningar → Viloläge & natt: välj vilka kort som ska synas ovanpå bakgrundsbilden. Helskärm vid viloläge slås av/på per enhet under *Den här skärmen*. Android-appen (ny APK) döljer status- och navigeringsfälten under viloläget.

## Knappar i startnotisen (1.7)
Notisen före starttid har knapparna **✅ Klar** (kvitterar sysslan åt dig) och **👍 Fixar det** (visas som 👍 Namn på sysslan). Kräver Home Assistant-appen och att add-onet når HA:s websocket (sker automatiskt).

## Notis när syssla är klar (1.6)
*✅ Notis när den är klar* skickar en push med syssla, klockslag och vem som gjorde den. Mottagare: alla, de som ska göra den eller valda personer (den som gjorde den får ingen). Av/på per tillfälle i Schemat via ✏️ Redigera.

## Språk och hjälp (1.4)
- **Språk:** Svenska, English, Suomi, Norsk, Dansk, Deutsch. Inställningar → *Den här skärmen* → Språk (per enhet). *Allmänt → Språk för notiser och sensorer* styr serverns texter (Uppfattat-knappen, sensornamn).
- **Hjälp:** ❓ i menyn – sökbar och på valt språk. En fullständig engelsk guide med skärmbilder finns som `Family-Board-Guide.pdf` i projektets rot.

## Öppna tavlan
- **Home Assistant:** sidopanelen **Familjetavlan** (fungerar även utanför hemmet via Nabu Casa + HA-appen).
- **Direkt:** `http://<HA-IP>:8765` – för väggskärm/surfplatta och Android-appen.
- Sätt en **PIN** i tilläggets inställningar om du vill skydda direktåtkomsten (rekommenderas).

## Kom igång (3 minuter)
1. **Inställningar → Personer:** lägg till familjemedlemmarna (färg, ikon, vuxen/barn).
2. **Inställningar → Kalendrar:** klistra in hemliga iCal/ICS-adresser (Google, Outlook, iCloud, skolan, klubben).
3. **Sysslor:** skapa sysslor (återkommande, turas om, "när som helst"-jobb) och belöningar. Barnen tjänar ⭐ mynt.
4. Öppna **Tavla** på väggskärmen. Välj kort och ordning under *Inställningar → Kort på tavlan* (varje skärm kan ha egen layout).
5. Lägg bilder under *Viloläge* – efter några minuter visas bildspel, klocka och väder. Mörkt läge på natten.

## Funktioner
| Del | Vad du kan göra |
|---|---|
| 🛒 Inköp | Auto-sorterad per avdelning (ordningen kan ändras), antal slås ihop, klistra in flera, receptingredienser |
| ✅ Sysslor | Mynt, belöningar, utbetalning, turordning dag/vecka, "när som helst"-jobb, "Vad ska jag göra nu?" |
| 📅 Kalender | Egna händelser (med upprepning) + ICS-kalendrar, vy månad/vecka/lista |
| 🍽️ Mat | Veckoplan, receptbok, **import av recept från länk**, ingredienser → inköpslistan |
| 💪 Vanor | Bock eller räknare, veckodiagram, valfria mynt |
| 💬 Meddelanden | **Brådskande** visas överst på alla skärmar och som notis tills någon trycker *Uppfattat* |
| 📝 Listor, ⏳ Nedräkning, 📞 Nummer, 🎡 Beslutshjul | Egna listor m.m. |
| 🏠 Home Assistant | Visa/styr valfria entiteter på tavlan; tavlans data som sensorer |
| 😴 Viloläge | Bildspel, klocka (digital/stor/analog), väder, nästa händelse, schemalagt mörkt läge |

Allt synkas live mellan alla skärmar och telefoner.

## Inställningar (tilläggets Konfiguration)
| Alternativ | Beskrivning |
|---|---|
| `pin` | PIN för direktåtkomst (port 8765). HA-sidopanelen kräver ingen PIN. |
| `notify_service` | T.ex. `notify.mobile_app_annas_telefon` (flera med komma). Brådskande meddelanden skickas hit och upprepas var `repeat_minutes` tills de är kvitterade – knappen **Uppfattat** i notisen kvitterar också. Per person kan egen notistjänst anges under Personer. |
| `repeat_minutes` | Hur ofta notisen upprepas (standard 10). |
| `publish_sensors` | Skapar sensorer i HA (standard på). |
| `timezone` | Tomt = HA:s tidszon. |

## Sysslor – tid, intervall och schema (1.1)

- **Klockslag**: skriv t.ex. `08:00, 18:00` – samma syssla flera gånger per dag, varje tillfälle kvitteras för sig. "Tar (min)" styr blockets längd i schemat.
- **Intervall efter utförd** (t.ex. städa toa var 7:e dag): görs den i förväg räknas nästa datum från kvitteringen. Görs den inte i tid ligger den kvar som *försenad* tills du kvitterar, då flyttas den fram. Enhet: minuter, timmar, dagar, veckor, månader. "Fast schema" = gamla var-N:e-dag.
- **Schema**: Sysslor → fliken *Schema* visar veckodagar lodrätt och klockslag vågrätt som block (färg = person, röd kant = försenad). Finns även som hemkort.

### Dra och släpp i schemat (1.2)
Dra ett block till en annan dag eller ett annat klockslag (snäpper till 15 min). På pekskärm: tryck och håll en stund, dra sedan. Du får välja *Bara den här gången* eller *Alltid framöver* (ändrar sysslans klockslag, och veckodag/dag i månaden om sysslan är veckovis/månadsvis). Intervall-sysslor ("efter utförd") får nytt nästa-datum. Sysslor utan klockslag kan dras in i tidsrutnätet.

### Ordna och fälla ihop kort på hemskärmen (1.2.1)
Tryck på ett korts rubrik för att fälla ihop/ut det (sparas per skärm). Tryck **✥ Ordna kort** uppe till höger, dra korten dit du vill ha dem (en linje visar var det landar) och tryck **✔ Klar**. Ordningen sparas för den här skärmen; vill du använda den på alla skärmar: Inställningar → Kort på tavlan → *Spara som standard för alla*.

## Påminnelser Pro (1.2)
Installera tillägget Påminnelser Pro och dess integration så att `calendar.reminders_pro` finns. Ange entiteten under Inställningar → Påminnelser Pro. Påminnelserna visas då i Kalendern (egen färg) och i hemkortet **Agenda**.

## Kort på hemskärmen (1.1)

Inställningar → Kort på tavlan → *Lägg till kort*. Du kan ha flera av varje typ:
nyhetsflöde (RSS, flera adresser per kort), TV-tablå (XMLTV-adress, välj kanaler; nu & nästa eller ikväll), anteckning, fotoram, timer, världsklockor, webbsida, Home Assistant-kort och "Dagen idag" (helgdag, flaggdag, namnsdag).

## Sensorer & händelser i Home Assistant
- `sensor.familjetavla_inkopslista` (antal + `items`)
- `sensor.familjetavla_sysslor_kvar` (antal kvar idag + `chores`)
- `sensor.familjetavla_senaste_syssla` (namnet på senast utförda syssla; attribut `by`, `at`, `coins` och `recent` = de 5 senaste)
- `sensor.familjetavla_meddelanden` (obekräftade brådskande)
- `sensor.familjetavla_nasta_handelse`, `sensor.familjetavla_middag_idag`
- `sensor.familjetavla_<namn>_mynt` per person
- Händelse `familjetavla_message_acked` när ett brådskande meddelande kvitteras

### Lägg till på inköpslistan från HA (rest_command)
```yaml
rest_command:
  familjetavla_inkop:
    url: "http://192.168.1.50:8765/api/shopping"   # byt till din HA-IP
    method: POST
    content_type: "application/json"
    headers:
      X-Pin: "1234"                                 # ta bort raden om du inte har PIN
    payload: '{"text": "{{ vara }}"}'
```
Anropa med `service: rest_command.familjetavla_inkop` + `data: {vara: "mjölk"}`.

Skicka ett brådskande meddelande från en automation:
```yaml
rest_command:
  familjetavla_meddelande:
    url: "http://192.168.1.50:8765/api/messages"
    method: POST
    content_type: "application/json"
    headers: { X-Pin: "1234" }
    payload: '{"kind":"urgent","text":"{{ text }}","to":[]}'
```

## Google TV / Android TV (1.3)
Android-appen startar från TV:ns startskärm (med banner) och känner själv av att den körs på en TV. Då gäller:
- **Fjärrkontroll:** piltangenterna flyttar markeringen mellan knappar och kort (en orange ram visar var du står), **OK** trycker, **Tillbaka** stänger rutor, väcker från viloläge och går sedan till Tavla innan appen stängs.
- Större text och marginaler, och kort i bredare kolumner. Skärmen hålls tänd.
- **Meny**-knappen öppnar appens inställningar (adress/PIN). Ange adressen första gången med en mus/tangentbord eller via en tangentbordsapp på TV:n.
- Du kan tvinga läget av/på under Inställningar → Den här skärmen → TV-läge, och även prova det i en webbläsare med `?tv=1` efter adressen.

## Android-appen
Hämta **Familjetavlan.apk** från GitHub → *Releases*, installera och ange `http://<HA-IP>:8765` (+ ev. extern adress och PIN).
Fungerar på telefon, surfplatta och Google TV (öppna app-inställningar med *Meny*-knappen på fjärrkontrollen). Appen provar lokal adress först, sedan extern.

## Utanför hemmet
1. **HA-appen** → sidopanelen *Familjetavlan* (enklast, fungerar med Nabu Casa).
2. **VPN** (Tailscale/WireGuard) och samma lokala adress i appen.
3. Egen port/tunnel mot port 8765 – använd då alltid PIN.

## Säkerhetskopia
Data ligger i tilläggets `/data` och tas med i Home Assistants säkerhetskopior. Du kan även ladda ner en JSON-kopia under *Inställningar → Säkerhetskopia*.

## Slumpa middagar
Mat → **🎲 Slumpa middagar**. Lägg först dina maträtter under Mer → Beslutshjul → Alternativ. Välj startdatum och antal dagar (standard: idag, 14 dagar). Rätterna slumpas utan upprepning tills alla använts; dagar som redan har middag behålls om inte "Skriv över" är ikryssad.

## Gemini AI-recept
Inställningar → 🤖 Gemini AI: klistra in API-nyckeln (aistudio.google.com) och spara; **Testa** kontrollerar den. I Mat → 🎲 Slumpa middagar kryssar du i *Skapa recept med Gemini AI* så skapas ett recept per rätt i receptboken och kopplas till dagen (ingredienser kan skickas till inköpslistan som vanligt). Recepten är AI-genererade (källa "Gemini AI") och bör ses som förslag. Kräver att servern når internet.

## Radera recept, middagar och inköpslista
- Mat → Receptbok → ☑ Markera: välj recept → Radera valda / Radera alla.
- Mat → ☑ Markera: välj dagar → Ta bort valda. *Ta bort alla slumpade* tar bara bort middagar som skapats med 🎲 Slumpa middagar. Valet *Ta även bort kopplade recept* rensar också receptboken på dem.
- Inköpslistan → 🗑 Töm hela listan.

## Recept från matlistan
På varje middagsrad: 🤖 skapar recept (Gemini), 📖 väljer befintligt recept, *📖 Öppna recept* visar det kopplade receptet. Receptboken → 🤖 Skapa med AI skapar ett recept från ett rättnamn.

## Tradera- och Blocket-bevakning
Ordna kort → Nytt kort → *Tradera-bevakning* / *Blocket-bevakning*. Tradera kräver AppId/AppKey (Inställningar → Tradera API). Blocket läser söksidan och är skör: klistra gärna in en sökadress från webbläsaren för att få med regionsfilter. Slå på 🔔 för notis vid nya träffar. Uppdateringsintervall minst 10 min för att vara snäll mot tjänsterna.

## Flikar på hemskärmen
✥ Ordna kort → ＋ Flik skapar en ny flik (första gången delas dina nuvarande kort upp i en flik "Tavlan" + den nya). Flikraden visas när det finns minst två flikar. ⇄ flyttar ett kort, ✏️ byter namn/ordning/tar bort. Inställningar-kortlistan gäller aktuell flik.

## Fondinnehav (Avanza)
Kräver integrationen Avanza Fonder i Home Assistant med antal andelar angivna (`id:antal`). Kortet hittar alla sensorer med attributet `fond_id` (Kurs-sensorerna). 3-månaderssiffran läses från attributet även om den separata 3-månaderssensorn är avstängd. Procent för totalen är värdeviktad.

## Nest-skärm (Cast)
Inställningar → Visa på Google Nest-skärm. Kräver Google Cast-integrationen och DashCast-integrationen (HACS: AlexxIT/DashCast) i Home Assistant. Ange tavlans adress som IP (t.ex. `http://192.168.1.20:8765`; Chromecast kan inte slå upp `.local`). Tavlan skickas via DashCast till vald mediaspelare och visas kompakt på `/cast`. Är PIN satt läggs den i adressen. Automatisk återstart sker inom aktiv tid om skärmen inte visar tavlan och inte spelar annat. ⏹ Stoppa avslutar visningen och slår av återstarten.

På Nest-skärmen (/cast) visas ett inbyggt skärmtangentbord när du trycker i ett textfält.

## Android-widgets
Håll in på startskärmen → Widgets → Familjetavlan. Tre widgets: *Sysslor idag* (bocka av direkt), *Meddelanden* (notera/skicka) och *Kort* (välj sysslor, meddelanden, inköp, middag). Kräver att adressen är ifylld i appen. Fungerar även utanför hemnätet via den reservadress som är ifylld i appens inställningar.

## Uppdatera Android-appen via GitHub
Inställningar i appen → GitHub-förråd (`användare/repo`) → Spara → *Sök uppdatering nu*. Appen kontrollerar även själv vid start (högst var 6:e timme). Förrådet måste vara publikt och bygget publicera releaser med taggen `familjetavlan-v<nummer>` (görs av den medföljande Actions-filen). Första gången måste du tillåta installation från appen.

För privat GitHub-förråd: skapa en fine-grained token med enbart läsrätt (Contents: Read-only) och skriv in den under *GitHub-token* i appens inställningar.

## Kamerakort
Lägg till kortet **Kamera** (＋ Nytt kort). Typer: Home Assistant-kamera, MJPEG-ström, stillbild (uppdateras var N sekund), RTSP (ffmpeg i tillägget omvandlar till rörlig bild), HLS och webbsida. Bilden hämtas via tillägget; adressen läses från sparade inställningar. Max 6 samtidiga bilder.

## Nattläge och pixelskift
Inställningar > Djupt viloläge, nattläge & pixelskift: nattläge efter N minuters viloläge och/eller mellan två klockslag; helt svart eller dämpad klocka. Pixelskift flyttar innehållet ett par pixlar varje minut och väljs separat för tavlan, viloläge och nattläge.

## Diagramkort
Kortet Diagram visar historiken för en numerisk HA-entitet. Välj antal timmar och valfritt min/max för Y-axeln.

## HTML-flik och kasta flik
Ny flik > Egen HTML-sida. Kasta fliken via ✏️ på fliken eller Inställningar > Visa på Google Nest-skärm > Vad ska visas.

## Dela HTML-sidans data mellan enheter
I HTML-flikens ✏️: kryssa i "Dela sidans sparade data mellan alla enheter". Kryssa dessutom i "Hämta även sidans befintliga data" en gång på den enhet där sidan redan är inställd. Data sparas i /data/htmlstore.json.

## Styra Cast från Home Assistant (automationer)
Tavlan har ett HTTP-API på port 8765. Lägg i `configuration.yaml`:

```yaml
rest_command:
  tavlan_cast:
    url: "http://<HA-IP>:8765/api/cast/start"
    method: post
    headers:
      Content-Type: application/json
      X-Pin: "1234"          # ta bort raden om du inte har PIN
    payload: '{"entity": "{{ entity }}", "tab": "{{ tab }}"}'
  tavlan_cast_stopp:
    url: "http://<HA-IP>:8765/api/cast/stop"
    method: post
    headers:
      Content-Type: application/json
      X-Pin: "1234"
    payload: '{"entity": "{{ entity }}"}'
```

Exempel i en automation (knapp, tid, närvaro m.m. som utlösare):

```yaml
action:
  - service: rest_command.tavlan_cast
    data:
      entity: media_player.koksdisplay   # Nest-skärmen (Google Cast-entiteten)
      tab: IPTV                          # flikens namn; tom text "" = hela tavlan
```

- Utan `entity` skickas till de skärmar som valts i Inställningar, och fliken blir även den som automatiska återstarter använder.
- Med `entity` är det en engångskastning till just den skärmen.
- Kräver att adress (IP) är ifylld under Inställningar > Visa på Google Nest-skärm och att DashCast är installerat.

## Cast via HA-händelser och sensorer (enklast)
Ingen YAML-konfiguration behövs. I en automation, lägg till åtgärden **Utlös händelse** (Fire event):

```yaml
action:
  - event: familjetavla_cast
    event_data:
      entity: media_player.koksdisplay   # valfri; utan den används skärmarna från Inställningar
      tab: IPTV                          # flikens namn, eller "" för hela tavlan
```
Stoppa: `event: familjetavla_cast_stop` med `entity` (valfri).

Sensorer: `sensor.familjetavlan_cast` (på/av; attribut flik, skarmar, senaste_fel) och `sensor.familjetavlan_flikar` (attributet flikar listar namnen). Händelserna fungerar när tillägget är anslutet till HA (Supervisor).

## Musikkort (Spotify, Sonos)
Lägg till kortet **Musik** och kryssa i de media_player-entiteter i HA du vill styra. Spotify-inloggningen ligger i HA:s Spotify-integration; "Källa / spela på" listar då Spotify Connect-enheter (Sonos, Nest m.fl.). Sonos: favoriter finns under Källa eller 📚 Välj lista, 🔗 Gruppera slår ihop högtalare (join/unjoin). Bläddringen använder HA:s media-browser och fungerar bara för spelare som stöder den.


## Navet Player (radio, Sveriges Radio, Spotify)
Lägg till kortet **Navet Player** på en flik. Välj skin, högtalare och Spotify-spelare i kortets inställningar. Webradio hämtas från Radio Browser, Sveriges Radio från deras öppna API, och Spotify styrs via Home Assistants Spotify-integration (inloggningen ligger i HA). Knapparna SKIN och UTGÅNG på kortet byter skin och utgång på den enheten. Favoriter sparas på servern.

Kortet finns också som eget Lovelace-kort för vanliga dashboards: kopiera `navet-player-card/navet-player-card.js` till `/config/www/`, lägg till som resurs (`/local/navet-player-card.js`, JavaScript-modul) och använd `type: custom:navet-player-card`. Alla alternativ står i `navet-player-card/README.md`.


## Spotify Connect (Navet Player)
1. Skapa en app på developer.spotify.com/dashboard (Web API).
2. Lägg till Redirect URI exakt: `http://127.0.0.1:8888/callback`.
3. I tavlan: Inställningar → Spotify Connect → klistra in Client ID → Nästa → öppna inloggningen → godkänn.
4. Webbläsaren visar en sida som inte laddas. Kopiera hela adressen och klistra in → Slutför.

Ingen secret behövs (PKCE). Token sparas bara på servern. Spotify kräver Premium för appens ägare, utvecklarläge når högst fem användare, sökning ger max 10 träffar. Sonos styrs inte av Spotifys API.
