# Itchy, the ugly sweater that itches until you do it

You tell an ugly Christmas sweater what you promised and by when. It falls asleep. It wakes up on time and itches,
louder and louder, until you have done the thing. Keep your word and it knits itself a reindeer. Break it and it knits
your failure across its chest, in capitals, in acid yellow. That row never comes off.

**Wear it:** https://itchy-cajux.sprites.app or [@ItchySweaterBot](https://t.me/ItchySweaterBot) in Telegram

Built for the [Fly.io Sprites Hack-mas](https://fly.io/hackmas). One [Sprite](https://sprites.dev), Python's standard
library, SQLite, a canvas. No framework, no image library, no build step, zero packages to install.

## Why a sweater needs a Sprite

A promise is mostly waiting. A normal server spends that time awake and billing. A sweater should hang in a closet.

| What it needs | What does it |
| --- | --- |
| To remember | One SQLite file on the Sprite's own disk |
| To sleep | The Sprite stops when nobody talks to it, and `/api/house` shows the measured share of its life spent asleep |
| To wake at the right minute | After every promise it moves one automation, `next-itch`, to the next moment something is due |
| To be woken by you | The public URL and the Telegram webhook start it again |
| To talk without holding keys | Two custom API connectors, `groq` and `telegram`. The keys stay at the Sprites gateway |

It sets its own alarm (`set_alarm` in [itchy.py](itchy.py)):

```
sprite-env automation update next-itch --cron "45 23 26 12 *" --exec --after sleep_if_woken -- curl localhost:8080/tick
```

If the next itch is under two and a half minutes away, it asks for `keep-awake` instead of dozing off.

## Pick my pocket

The page has a button that searches the Sprite for the keys of the two services it uses: every environment variable and
the files in the home directory. Then it calls the model twice, once directly and once through the gateway. The same machine gets
`401` from the front door and `200` through the gateway. The search is real and runs on the live Sprite.

## How a promise lives

| Share of the time used | What happens |
| --- | --- |
| 60% | A small itch |
| 85% | A bad one |
| 100% | "TIME." Then a little mercy: 20% of the promised time, 45 seconds at least and an hour at most |
| After that | Broken, and knitted in |

The model reads the sentence and writes the one-liners. It does not own the clock: plain code reads "in 2 hours" or
"friday at 9", and its answer wins over the model's. When the model is away or the daily limit is used up, promises
still work, with lines from a drawer.

Web visitors get an anonymous sweater tied to a cookie, whose hash is all that is stored. "Unravel" on the page or
`/unravel` in Telegram deletes the sweater and every promise.

## Knit your own

1. `fly sprites create itchy`
2. Add two custom API connectors and allow them for that Sprite:
   - `groq`: base URL `https://api.groq.com/openai/v1`, key in the `Authorization` header
   - `telegram`: base URL `https://api.telegram.org`, key in the URL path, template `/bot{token}` (optional)
3. `ITCHY_BOT` is the name shown on the page. Then `./deploy.sh itchy` and `fly sprites config update itchy --url-auth public`

On your own machine, without connectors: `python3 itchy.py`, then open http://localhost:8080

Tests: `python3 -m unittest discover -s tests`

## The files

- [knit.py](knit.py): the sweater as a grid of letters, and a PNG writer in about 20 lines
- [brain.py](brain.py): reads a sentence, returns a promise with a time
- [itchy.py](itchy.py): the itching, the alarm, the sleep diary, Telegram and HTTP
- [static/itchy.js](static/itchy.js): draws every stitch, parts them under your pointer, shakes when it itches

Written with Claude Code. MIT, fonts excepted, see [static/FONTS.txt](static/FONTS.txt).
