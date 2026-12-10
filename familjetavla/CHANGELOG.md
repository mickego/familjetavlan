## 1.26.4
- Navet Player: spellistan/panelen stängs inte längre när tavlan uppdateras (var 15:e sekund och vid ändringar). Kortet behålls nu mellan uppdateringar i stället för att byggas om.
- Spotify på "Den här enheten": kortet väljer inte längre Connect-enhet åt dig. Webbläsaren kan inte spela Spotify, så du får ett tydligt besked och UTGÅNG öppnas.

## 1.26.3
- Navet Player: med vald HA-spelare under UTGÅNG frågar kortet aldrig efter Connect-enhet. Det provar play_media (music), play_media (spotify-typ) och sist HA:s Spotify-spelare med källa=enheten, och visar det verkliga felet om alla misslyckas.

## 1.26.2
- Navet Player: spelar du Spotify utan aktiv Connect-enhet väljs nu automatiskt en tillgänglig (senast vald, annars första) i stället för att be dig välja.

## 1.26.1
- Navet Player: spelarlistan i kortets inställningar visar nu bara riktiga mediaspelare (kan spela media, ej vanliga TV/set-top). "Visa alla spelare" visar resten.
- Spotify: väljer du en HA-spelare under UTGÅNG skickas låten direkt dit (även enheter som Spotify Connect inte listar). Annars används vald Connect-enhet.

## 1.26.0
- Navet Player: riktig Spotify Connect via Spotify Web API direkt från tillägget. Inställningar → Spotify Connect: ange bara Client ID (ingen secret), logga in, klistra in adressen. Kortet väljer Connect-enhet, bläddrar spellistor/sparade/album/senast spelat, söker och styr uppspelning, volym, shuffle.
- Spelarlistan i Navet Player-formuläret visar nu bara relevanta spelare (Sonos, Spotify, Cast, Music Assistant) med knapp "Visa alla spelare".
- Sonos kan inte styras av Spotifys API: välj då HA-spelare under UTGÅNG så skickas låten direkt dit.
- Lovelace använder fortsatt HA:s Spotify-spelare.

## 1.25.1
- Navet Player: Spotify kan nu spela även när HA:s Spotify-spelare inte klarar det (t.ex. Sonos, som Spotify-API:et inte kan styra). Välj då en HA-högtalare under UTGÅNG så skickas Spotify-länken direkt dit. Tydligare felmeddelanden. Kontrollerar spelarens PLAY_MEDIA-stöd.

## 1.25.0
- Nytt kort **Navet Player** (🎛️): mediaspelare i hi-fi-mottagarens look med sex skins (Borstat stål, Svart glas, Retro trä, Neon, Ljus aluminium, Enkel). Källor: Webradio (Radio Browser), Sveriges Radio (kanaler med "spelas nu", program och avsnitt) och Spotify via HA (bläddra, sök, välj enhet). Favoriter, egna stationer, global sökning och val av utgång: den här enheten eller valfri HA-spelare.
- Kortet är en fristående webbkomponent och finns även som eget Lovelace-kort: se mappen `navet-player-card/` (installation i README.md). Tillägget serverar filen på `/navet-player-card.js`.
- Servern: `api/np/*` (radio-proxy, ström-proxy för http-strömmar, säkra media_player-anrop).

## 1.24.0
- Musikkortet: **teman** inspirerade av hifi-music-player-card: Standard, Streamer, VU Console, Helm och Reel Deck, alla i mörkt/ljust/auto-läge. Grundtema, läge, accentfärg, spektrumstil och märke/modell ställs in i kortets inställningar. 🎨 på kortet byter tema och läge bara på den enheten.
- Spektrum, nålar och rullar är animationer, inte riktiga ljudnivåer.

## 1.23.2
- Musikkortet: telefonen och andra nya Spotify-enheter försvann ur listan när man valt enheter. Nu väljer man i stället vilka enheter som ska **döljas**; nya enheter visas alltid (äldre urval nollställs).
- 📚 Välj lista har en ruta **Spela på** (Spotify), så listor kan väljas och startas även utan vald enhet.
- Gruppvyn: **📚 Lista** och **▶ Visa i kortet** per spelare, och spelare som startats därifrån visas som flik i huvudspelaren.

## 1.23.1
- Musikkortet: **📱 Spela här**. Ange en gång vilken Spotify Connect-enhet den här telefonen/surfplattan är; sedan startar en knapp uppspelning dit. Valet sparas per enhet.

## 1.23.0
- Musikkortet: ny vy **Högtalare & grupper** (🔗). Alla Sonos visas var för sig och i sina grupper, med eget volymreglage och ljud av per högtalare, spela/pausa/nästa för gruppen, "Ta ut" ur grupp, "Lägg till högtalare i gruppen", "Gruppera alla" och "Dela upp alla". Grupper uppdateras var 4:e sekund. Medlemmar som inte valts i kortet tas med automatiskt.
- Övriga enheter (TV, Cast, Spotify) visas och styrs separat; de kan inte läggas i Sonos-grupp via HA. Music Assistant-spelare kan grupperas med varandra.

## 1.22.1
- Musikkortet: spelarlistan visar bara Sonos, Spotify och Cast (som för Cast-valet), med ruta för att visa alla.
- Musikkortet: välj vilka Spotify Connect-enheter som ska finnas i listan "Källa / spela på".

## 1.22.0
- Nytt kort **Musik (Spotify/Sonos)**: styr valfria media_player i HA – av/på, paus/spela, nästa/föregående, volym, blanda, ljud av, val av källa/utenhet, bläddra och starta listor/favoriter (📚) och gruppera Sonos-högtalare med volym per högtalare (🔗). Omslag och titel uppdateras var 4:e sekund. Fungerar i kastad flik.

## 1.21.0
- Cast kan styras direkt från HA-automationer utan rest_command: skicka händelsen `familjetavla_cast` (data `entity`, `tab`) eller `familjetavla_cast_stop` (data `entity`).
- Nya sensorer i HA: `sensor.familjetavlan_cast` (på/av, vald flik, skärmar, senaste fel) och `sensor.familjetavlan_flikar` (lista med flikar).

## 1.20.1
- Cast kan styras från HA-automationer: `POST /api/cast/start` tar `entity` (en skärm) och `tab` (flikens namn eller id, tomt = hela tavlan). `POST /api/cast/stop` tar `entity`. Se DOCS.md för rest_command-exempel.

## 1.20.0
- HTML-flik: val **Dela sidans sparade data mellan alla enheter**. Det sidan sparar (localStorage) lagras på servern, så Nest/Cast och andra skärmar får samma inställningar.
- Val **Hämta befintlig data från den här webbläsaren** flyttar över det som redan är inställt (HA:s egna nycklar tas inte med).
- Sidans data i IndexedDB/cookies delas inte.

## 1.19.1
- Nest/Cast: tid- och datumfält är nu vanliga textfält så att skärmtangentbordet öppnas.
- Säkerhetskopia: ny "Återställ från adress" (hämtar en .json-kopia från en http-adress), för skärmar som saknar filväljare.

## 1.19.0
- **HTML-flik**: ny flik kan vara en egen HTML-sida (klistra in kod eller välj .html-fil) som enda innehåll. Sidan körs isolerat i en ram och behåller sitt tillstånd när tavlan ritas om.
- **Kasta fliken**: knapp i flikens ✏️-meny, eller val "Vad ska visas" i Nest-inställningarna. Fungerar för både HTML-flikar och vanliga flikar (adressen är /cast?tab=ID).

## 1.18.1
- Egna namn på Home Assistant-entiteter: i HA-kortet skriv `entity_id | Eget namn`, i valet för Hemmet finns ett namnfält per rad.

## 1.18.0
- Nytt kort **Diagram (HA-värde)**: linjediagram för en HA-entitet med valbar tidsperiod (1–720 timmar) och eget min/max på Y-axeln.

## 1.17.2
- Inställningar > Kort: byt flik direkt i listan, så syns och ändras korten (✏️) i alla flikar, inte bara den som senast var aktiv.

## 1.17.1
- Nattläge: välj vilka kort som visas mycket dämpade (egen lista, skild från vilolägets kort).

## 1.17.0
- **Nattläge**: skärmen blir svart (eller visar en dämpad klocka) en viss tid efter att vilolägesskärmen börjat och/eller vid bestämda klockslag. Tryck för att väcka.
- **Pixelskift** mot inbränning, valbart separat för tavlan, viloläge och nattläge (några pixlar ungefär varje minut).
- Nytt kort i Inställningar: Djupt viloläge, nattläge & pixelskift.

## 1.16.0
- Nytt kort **Kamera**: Home Assistant-kamera, MJPEG-ström, stillbild som uppdateras, RTSP (via ffmpeg i tillägget), HLS och webbsida. Tryck på bilden för helskärm.
- Bilden går via tillägget, så lösenord i kameraadressen syns inte i webbläsaren. Högst 6 öppna kamerabilder samtidigt.
- Tillägget innehåller nu ffmpeg (större image, bygg om tillägget).

# Changelog

## 1.0.0
- Första versionen: inköp (sorterade per avdelning), sysslor med mynt och belöningar, kalender (egna + ICS-synk), måltidsplan med receptimport, vanor, meddelanden (brådskande med upprepade notiser), egna listor, nedräkningar, beslutshjul, vilolägesskärm med bilder/klocka/väder, Home Assistant-sensorer och entiteter.

## 1.1.0
- Sysslor: klockslag, flera tider per dag, intervall efter utförd (min/tim/dag/vecka/månad), försenade ligger kvar, veckoschema (Gantt).
- Nya kort: flera RSS-kort med flera URL:er, TV-tablå (XMLTV), anteckning, fotoram, timer, världsklockor, webbsida, flera HA-kort, dagens info, schemakort.
- Android: länkar från nyhetskort öppnas i webbläsaren.

## 1.2.0
- Schemat: dra och släpp för att planera dagen (bara en gång / alltid framöver).
- Påminnelser Pro: påminnelser från `calendar.reminders_pro` visas i Kalendern och i nya kortet Agenda.

## 1.2.1
- Hemskärmen: dra och släpp för att ordna om kort, samt fäll ihop/ut kort via rubriken.

## 1.3.0
- Google TV / Android TV: styrning med fjärrkontroll (piltangenter, OK, Tillbaka), tydlig fokusram, större text och bredare kort. Android-appen känner av TV automatiskt.

## 1.3.1
- Fix: flyttade sysslor (dra och släpp) dubblerades för "När som helst"-sysslor och sysslor för flera personer.

## 1.3.2
- Fix: "Alltid framöver" på ett redan flyttat tillfälle la till en extra tid i schemat (dubbletter varje dag). Nu ändras den ursprungliga tiden i stället.

## 1.4.0
- Språkval: svenska, engelska, finska, norska, danska och tyska. Väljs per enhet under Inställningar → Den här skärmen; standard följer webbläsarens språk. Notiser och HA-sensorer följer inställningen Allmänt → Språk för notiser och sensorer.
- Inbyggd, sökbar hjälp (❓ Hjälp i menyn) på alla sex språk.
- Engelsk bruksanvisning som PDF (`Family-Board-Guide.pdf`) med skärmbilder: installation, uppsättning, alla funktioner, Android/Google TV, sensorer och felsökning.
- Översättningarna är maskinöversatta efter bästa förmåga – rapportera felaktiga texter.

## 1.4.1
- Radera sysslor: ✏️ Redigera (i Lista och Schema, eller högerklick) → välj *Ta bort bara den här*, *Ta bort hela serien* eller *Ändra syssla*. För "efter utförd"-sysslor finns *Hoppa över nästa gång*.
- Nytt API: `POST /api/chores/{id}/skip`.

## 1.4.2
- Ny sensor `sensor.familjetavla_senaste_syssla`: visar vilken syssla som senast utfördes (attribut: `by`, `at`, `coins`, `recent` med de 5 senaste). Ångra flyttar tillbaka till föregående.

## 1.5.0
- Notis före starttid för sysslor med klockslag: i sysslans formulär väljer du *🔔 Notis före starttid*, hur lång tid före (5 min – 1 dygn) och vem som får den (den som ska göra den / alla / valda personer). Skickas som push via personernas notifieringstjänst (eller standardtjänsten).
- Per tillfälle i Schemat: ✏️ Redigera → tryck på sysslan → *Stäng av / Slå på notis för det här tillfället*. Fungerar åt båda hållen (av om sysslan har notis, på om den inte har).
- Nytt API: `POST /api/chores/{id}/rem` (`date`, `slot`, `mode` = on/off/default).

## 1.6.0
- Notis när en syssla är utförd: *✅ Notis när den är klar* i sysslans formulär. Meddelandet visar vilken syssla, vilken tid och vem som gjorde den (t.ex. "✅ 🧹 Dammsuga – Klar av Anna kl 14:32"). Mottagare: alla, de som ska göra den, eller valda personer. Den som gjorde sysslan får ingen notis.
- Per tillfälle i Schemat: ✏️ Redigera → tryck på sysslan → *Notis när det här tillfället är klart* (av/på, oberoende av sysslans standard).
- `POST /api/chores/{id}/rem` har nu `kind`: `start` (standard) eller `done`.

## 1.7.0
- Startnotisen (före starttid) har nu knappar direkt i notisen: **✅ Klar** kvitterar sysslan som den som tryckte, och **👍 Fixar det** markerar att personen tar den (visas som 👍 Namn på sysslan i listan). Kräver Home Assistant-appen på telefonen (Android/iOS-åtgärdsknappar).
- "Klar" från notisen ger mynt och skickar vid behov klar-notis till andra, precis som vid kvittering i tavlan.

## 1.8.0
- Viloläge i helskärm: när vilolägesskärmen visas går enheten i helskärm (kan stängas av per enhet under *Den här skärmen*). I Android-appen döljs status- och navigeringsfält (kräver ny APK); i webbläsare begärs webbläsarens helskärm (vissa webbläsare kräver att du tidigare tryckt på ⛶ Helskärm).
- Välj vilka kort som visas ovanpå bakgrunden i viloläge: Inställningar → Viloläge & natt → *Kort som visas ovanpå bakgrunden*. Inget valt = som förut. Alla inbyggda kort och egna widgets kan väljas; korten uppdateras var 20:e sekund.
- Tidsintervall i händelselistor överlappar inte längre titeln.

## 1.9.0
- **Appnotiser utan Home Assistant-appen** (Android): Familjetavlans Android-app kan ta emot notiser direkt från servern via en egen bakgrundstjänst. Gäller brådskande meddelanden, startnotiser (med knapparna ✅ Klar / 👍 Fixar det) och klar-notiser, och "Uppfattat" i meddelanden.
- Inställning per person: **Notiskanal** = Home Assistant-appen (som förut, standard) / Familjetavlans Android-app / Båda. Ingen får dubbla notiser om du väljer en kanal.
- I Android-appen: Inställningar → *Notiser till den här telefonen* → välj person. Knapp för att tillåta bakgrundskörning (batterisparläge).
- Nya API:er: `GET /api/push/stream`, `POST /api/push/action`, `GET /api/push/status`.
- Kräver ny APK. Telefonen måste nå servern (hemma-wifi, VPN eller extern adress). Befintliga HA-notiser fungerar som förut.

## 1.9.1
- **🎲 Slumpa middagar** i Mat: plockar slumpmässigt ur Beslutshjulets alternativ och lägger in som middag. Startdatum (standard idag) och antal dagar (standard 14). Ingen rätt upprepas innan alla använts. Redan planerade dagar behålls om du inte kryssar i "Skriv över". Lunch påverkas inte.

## 1.9.2
- **🤖 Gemini AI-recept**: lägg in din Gemini API-nyckel under Inställningar → Gemini AI. Nyckeln sparas bara på servern (aldrig i tavlans data eller säkerhetskopian). I *Slumpa middagar* finns valet "Skapa recept med Gemini AI för varje dag" (portioner valfritt). Recepten skapas i bakgrunden och kopplas till dagens middag; samma rätt återanvänder befintligt recept. Knapp för att testa och ta bort nyckeln. Modellen kan ändras (standard gemini-2.5-flash).
- Nyckeln kan alternativt anges i tilläggets inställningar (`gemini_key`).

## 1.9.3
- **Radera recept:** i Receptboken finns ☑ Markera – välj flera recept och *Radera valda*, eller *Radera alla*. Kopplingar från middagar tas bort automatiskt.
- **Radera middagar:** i Mat finns *Ta bort alla slumpade* (bara de som slumpats fram, manuellt inlagda behålls) samt ☑ Markera för att välja dagar och ta bort valda. Du kan samtidigt ta bort de kopplade recepten (de som inte används av andra dagar).
- **Inköpslistan:** 🗑 Töm hela listan raderar allt (inte bara klara).
- Nya API:er: `POST /api/recipes/delete`, `POST /api/meals/clear`, `POST /api/shopping/clear_all`.

## 1.9.4
- **Recept för manuellt inlagda middagar:** 🤖 på middagsraden skapar recept med Gemini för just den rätten. *Skapa saknade recept (N)* gör det för alla kommande middagar utan recept, och i ☑ Markera finns *Recept för valda*. Finns redan ett recept med samma namn återanvänds det.
- **Namnge en rätt → recept:** Receptboken → 🤖 Skapa med AI (rätt + portioner) sparar receptet i receptboken.
- **Välj befintligt recept:** 📖 på middagsraden (och i redigeringsrutan) öppnar en sökbar receptlista; valet sätter både maträtt och koppling.
- **Öppna kopplat recept:** knappen *📖 Öppna recept* på middagsraden öppnar rätt recept direkt.
- Nytt API: `POST /api/gemini/recipe`.

## 1.9.5
- Fix: markerade recept och middagsdagar syns nu tydligt (grön bock + grön bakgrund) när du använder ☑ Markera / Markera alla.

## 1.10.0
- **🛍 Tradera-bevakning** och **🔎 Blocket-bevakning** (nya korttyper, lägg till via Ordna kort → Nytt kort). Sökord, högsta pris, sortering, antal träffar och uppdateringsintervall (min 10 min). Träffarna visas som i RSS-kortet med bild, pris, ort/slutdatum och klickbar länk. Nya träffar får märket NY och kan ge notis (HA och/eller appens push enligt personens Notiskanal).
- **Tradera** använder Traderas officiella API (REST v4) och kräver gratis AppId/AppKey (Inställningar → 🛍 Tradera API, eller i tilläggets inställningar). Visar pris/bud, antal bud, Köp nu och tid kvar.
- **Blocket** saknar officiellt API: kortet läser sökresultatssidan (flera format provas) och kan sluta fungera om Blocket ändrar sidan eller blockerar anropen. Du kan klistra in en egen Blocket-sökadress med dina filter (region, kategori). Vid fel visas orsaken i kortet.
- Knapp 🔎 Testa sökningen i kortets inställningar. Nya API:er: `GET /api/market/{id}`, `POST /api/market_test`, `PUT /api/tradera`.

## 1.10.1
- Blocket-kortet: mer tolerant läsning av pris, ort, bild och tid (hittas även när Blockets fältnamn avviker) samt kort beskrivning på raden.
- Ny knapp **🐞 Visa rådata** i Blocket-kortets inställningar: visar hur de två första annonserna ser ut i grunden, så att läsningen kan anpassas om uppgifter saknas. API: `GET /api/market_debug/{id}`.

## 1.10.2
- Blocket: läser nu fler format – Next.js-strömmen (`__next_f`), JSON var som helst i sidan och annonskort i HTML (via `<article>` eller runt varje annonslänk). Titeln hämtas från kortets text i stället för länkens "Gå till annonsen".
- 🐞 Visa rådata visar nu även sidans uppbyggnad (script-taggar och ett utdrag runt första annonslänken) för felsökning.

## 1.11.0
- **Flikar på hemskärmen:** gruppera korten i egna flikar (t.ex. Tavlan, Mat, Bevakning). ✥ Ordna kort → ＋ Flik. Varje flik har egna kort; ⇄ på ett kort flyttar det till annan flik; ✏️ byter namn, flyttar eller tar bort fliken (korten flyttas till första fliken). Lägg till kort och dra-och-släpp gäller aktuell flik. Efter viloläge återgår tavlan till första fliken. Flikarna sparas som standard för alla skärmar; en skärm med egen layout sparar sina flikar lokalt tills du väljer *Spara som standard*. Utan flikar fungerar tavlan som förut.

## 1.11.1
- Fix: flikar och kortens placering i flikar delas nu alltid av alla skärmar (i 1.11.0 sparades de lokalt i den webbläsare/app där de ändrades, så andra enheter såg dem inte). Flikar som redan sparats lokalt laddas automatiskt upp till servern första gången den enheten öppnar tavlan.

## 1.12.0
- **📈 Fondinnehav (Avanza)** – nytt kort (Ordna kort → Nytt kort). Läser sensorerna från Home Assistant-integrationen *Avanza Fonder*: totalt värde, värde per fond och förändring i procent för Dag, Vecka, Månad, 3 mån och 1 år. Totalens procent är värdeviktad (räknas om från varje fonds värde och förändring). Totalraden visar även förändringen i kronor.
- Val: visa/dölj enskilda fonder, och dölj belopp i kronor (bara procent) för tavlor som syns för andra. Inga fonder eller andelar sparas i Familjetavlan – allt hämtas live från Home Assistant. Nytt API: `GET /api/funds/{id}`.

## 1.12.1
- Fix: flikar som sparats lokalt på en enhet (från 1.11.0) skriver aldrig längre över de delade flikarna på servern; de används bara om inga delade flikar finns.

## 1.13.0
- **📺 Visa på Google Nest-skärm (Cast).** Inställningar → *Visa på Google Nest-skärm*: ange tavlans IP-adress, välj skärm och tryck *Visa nu*. Tavlan startas via DashCast och visas i ett kompakt läge (`/cast`) som byter flik och rullar av sig själv. Om skärmen går till fotoramen startas tavlan om automatiskt inom vald aktiv tid (hoppar över skärmar som spelar något annat). Nya API: `/api/cast/*`. Obs: inte provat mot riktig Nest; touch fungerar inte via Cast.

## 1.13.1
- Fix Cast: 1.13.0 startade fel app på Nest (play_media). Använder nu DashCast-integrationens tjänst `dash_cast.load_url`. **Kräver DashCast-integrationen i Home Assistant** (HACS: AlexxIT/DashCast, starta om HA). Saknas den visas ett tydligt fel.

## 1.13.2
- Fix Cast: listan visar nu bara skärmar från Google Cast-integrationen. Music Assistant-kopior av samma Nest (som saknar Cast-anslutning och gav fel i DashCast) döljs.

## 1.13.3
- Cast: autoscroll och automatiskt flikbyte borttaget (touch fungerar på Nest-skärmen). Nytt val *Tema på skärmen* (automatiskt/ljust/mörkt) i Cast-kortet – Nesten har ingen egen inställning, så temat sätts här.

## 1.13.4
- Cast: inbyggt skärmtangentbord (svenskt, med ⇧, 123, ⌫, ↵ och stäng) som visas när du trycker i ett textfält på Nest-skärmen, som saknar eget tangentbord.

## 1.13.5
- Cast: den smala menyn till vänster visas nu även på Nest-skärmen, så du kommer tillbaka till Tavlan (🏠) från andra vyer.

## 1.14.0
- **Android-widgets** (kräver ny APK – bygg om via GitHub Actions och installera över):
  - **Sysslor idag:** lista med dagens sysslor; tryck för att bocka av (samma som i appen, med poäng), tryck på en avbockad för att ångra. Försenade i rött.
  - **Meddelanden:** senaste meddelandena; tryck för att notera, ＋ för att skicka nytt (valfritt brådskande).
  - **Kort:** välj själv vilka kort som visas: Sysslor, Meddelanden, Inköpslista, Middag.
  - Vid placering väljer du vem du är (för avbockning/notering). Håll in widgeten → Inställningar för att ändra. ⟳ uppdaterar; widgeten uppdateras även när en notis kommer och var 30:e minut.
- Nytt API: `GET /api/widget` (kompakt översikt).

## 1.14.1
- **Android: sök uppdatering via GitHub.** Appens inställningar har fälten *GitHub-förråd (användare/repo)*, *Sök efter ny version automatiskt vid start* och knappen *Sök uppdatering nu*. Appen jämför sitt byggnummer med senaste release (taggen `familjetavlan-v<nummer>` som Actions-bygget skapar), hämtar APK:n och startar installationen. Vid första uppdateringen frågar Android om appen får installera appar. Fungerar för publika förråd. Kräver ny APK (installeras manuellt en gång).

## 1.14.2
- **Signeringsnyckeln flyttad ur repot till GitHub Secrets** (`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_PASSWORD`, `KEY_ALIAS`); repot kan hållas privat. Samma nyckel som förut.
- **Android: uppdatering från privat förråd.** Nytt fält *GitHub-token* (läsrätt). Appen hämtar nu APK:n själv och installerar via Android-installeraren (fungerar även för privata förråd).

## 1.14.3
- Bygget: signeringens sökväg sätts nu via GITHUB_ENV, nyckeltypen PKCS12 anges, och APK-filen hittas oavsett namn. Bygget stoppar med tydligt fel om APK:n blir osignerad.

## 1.14.4
- Android: texten vid kryssrutorna i appens inställningar var för ljus och syntes inte. Nu mörk text.

## 1.14.5
- Widgetens inställning visar nu varför personer inte kunde hämtas (fel adress, fel PIN eller att tillägget är för gammalt).

## 1.15.0
- **Widget Sysslor:** ‹ › för att bläddra mellan dagar (7 dagar bakåt, 14 framåt). Tryck på rubriken för att hoppa tillbaka till idag. Kommande dagar går att titta på; avbockning görs för idag och tidigare dagar.
- **Widget Kort:** fler valbara kort: Kommande händelser, Mynt, Egna listor och Viktiga nummer (tryck för att ringa), utöver Sysslor, Meddelanden, Inköp och Middag. Kort som är rent visuella på tavlan (klocka & väder, veckoschema, Home Assistant-kort, nyhetsflöden m.fl.) går inte att visa i en Android-widget.
- `/api/widget` tar `?date=` och returnerar även händelser, mynt, listor och nummer. Kräver ny APK och uppdaterat tillägg.

## 1.15.1
- Cast: tavlans eget viloläge (fotoram/mörkt efter inaktivitet) fungerar nu även på Nest-skärmen. Det var avstängt i Cast-läget. Tid styrs av samma inställning som övriga skärmar; tryck på skärmen väcker.
