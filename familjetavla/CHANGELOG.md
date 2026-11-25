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
