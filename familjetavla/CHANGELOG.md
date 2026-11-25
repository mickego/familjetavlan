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
