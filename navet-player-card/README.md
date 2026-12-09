# Navet Player

Ett mediaspelarkort för Home Assistant med hi-fi-mottagarens utseende, sex skins och tre källor:

- **Webradio** (Radio Browser: sök, genrer, land)
- **Sveriges Radio** (alla kanaler med "spelas nu", samt program och avsnitt)
- **Spotify** via HA:s Spotify-integration (bläddra i dina listor, sök, välj Spotify Connect-enhet). Inloggningen ligger i Home Assistant.

Dessutom favoriter, egna stationer och val av utgång: **den här enheten** (webbläsaren) eller valfri `media_player` i HA (Sonos, Cast, Nest, TV m.fl.).

Kortet är en fristående webbkomponent och används även i Familjetavlan (som widgeten "Navet Player").

## Installation (Lovelace)

1. Kopiera `navet-player-card.js` till `/config/www/`.
2. Inställningar → Dashboards → ⋮ → Resurser → **Lägg till resurs**: URL `/local/navet-player-card.js`, typ *JavaScript-modul*.
3. Lägg till kortet (YAML):

```yaml
type: custom:navet-player-card
skin: denon          # denon | glass | wood | neon | light | mono
brand: DENON         # text på frontplattan
model: AVR-X2500H
spotify: media_player.spotify      # valfritt, hittas annars automatiskt
players:                           # högtalare att spela på (tomt = alla)
  - media_player.sonos_kok
  - media_player.nest_hub
default_out: browser               # browser = den här enheten, eller en entity_id
country: SE                        # land för webbradio (ISO-kod, ALL = alla)
sources: [radio, sr, spotify, fav, search]
volume_step: 5
presets:                           # egna stationer
  - name: Min kanal
    url: https://exempel.se/stream.mp3
    img: https://exempel.se/logo.png
```

Knapparna **SKIN** och **UTGÅNG** på kortet byter skin och utgång på just den enheten.

## Att veta

- **Den här enheten** spelar strömmen i webbläsaren. Är dashboarden på https blockeras http-strömmar av webbläsaren; välj då en HA-högtalare som utgång (den hämtar strömmen själv).
- **Spotify** kräver en Spotify-spelare i HA och att en Spotify Connect-enhet är aktiv (välj under "Spela på…"). Sökning kräver att din HA-version och spelare stöder `media_player/search_media`; annars bläddrar du i listorna.
- Sveriges Radios och Radio Browsers API anropas direkt från webbläsaren. Blockeras det av CORS i din miljö fungerar kortet i Familjetavlan, som hämtar via tillägget.
- Favoriter sparas i webbläsaren (i Familjetavlan på servern).
- Inga animerade ljudnivåer: displayen visar riktiga uppgifter från spelaren.

MIT-licens.
