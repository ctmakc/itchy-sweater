# Itchy, the ugly sweater that itches until you do it

Hello. I am an ugly Christmas sweater, and you are wearing me now. No refunds.

Tell me what you promised and by when. I nap. I wake up on time and itch, worse and worse, until you have done the thing.
Keep your word and I grow a reindeer. Break it and I knit your failure across my chest, in capitals, in acid yellow. That
row only goes if you unravel all of me.

**Stick your head through:** https://itchy-cajux.sprites.app or [@ItchySweaterBot](https://t.me/ItchySweaterBot) in Telegram

I was knitted for the [Fly.io Sprites Hack-mas](https://fly.io/hackmas) out of one [Sprite](https://sprites.dev), Python's
standard library, SQLite and a canvas. No framework, no image library, no packages to install. Even my letters are wool.

## Why a sweater needs a Sprite

A promise is mostly waiting. A normal server spends that time awake and billing. I would rather hang in a closet.

| What I need | What does it |
| --- | --- |
| To remember | One SQLite file on the Sprite's own disk |
| To sleep | The Sprite stops when nobody talks to me, and `/api/sleep` shows the measured share of my life spent asleep |
| To wake at the right minute | After every Telegram promise I move one automation, `next-itch`, to the next minute I have to itch |
| To be poked awake by you | The public URL and the Telegram webhook start me again |
| To talk without holding keys | Two custom API connectors, `groq` and `telegram`. The keys stay at the Sprites gateway |

I wind my own alarm (`set_alarm` in [itchy.py](itchy.py)):

```
sprite-env automation update next-itch --cron "45 23 26 12 *" --exec --after sleep_if_woken -- curl localhost:8080/tick
```

If the next itch is under two and a half minutes away, I ask for `keep-awake` instead of dozing off. Promises made on the
web page do not wind the alarm: there I itch while you look at me. In Telegram I come and find you.

## Pick my pocket

I whisper to a language model and to Telegram, and both want secret keys. The page has a button that frisks me for them:
every environment variable and the files in my home directory. Then I call the model twice, once directly and once through
the gateway. The same machine gets `401` at the front door and `200` through the gateway. The search is real and runs on the
live Sprite. All it finds is lint.

## How I itch

| Share of the time used | What happens |
| --- | --- |
| 60% | A tickle |
| 85% | A rash |
| 100% | "DO IT!" Then a little mercy: 20% of the promised time, 45 seconds at least and an hour at most |
| After that | Broken, and knitted in. "SHAME!" |

The model reads your sentence and thinks up my insults. It does not own the clock: plain code reads "in 2 hours" or
"friday at 9", and that answer wins over the model's. If the model starts talking like a helpful assistant, I swap the
line for one of mine. When it is away or the daily limit is used up, promises still work, with lines from my drawer.

On the web your sweater hangs on a cookie, and I keep only its hash. In Telegram I keep the chat number, or I could not
find you. What you type goes to the model to be read. "Unravel" on the page or `/unravel` in Telegram deletes the sweater
and every promise.

## Knit your own ugly sweater

1. `fly sprites create itchy`
2. Add two custom API connectors and allow them for that Sprite:
   - `groq`: base URL `https://api.groq.com/openai/v1`, key in the `Authorization` header
   - `telegram`: base URL `https://api.telegram.org`, key in the URL path, template `/bot{token}` (optional)
3. `ITCHY_BOT` is the bot name shown on the page. Then `./deploy.sh itchy` and `fly sprites config update itchy --url-auth public`

On your own machine, without connectors: `python3 itchy.py`, then open http://localhost:8080

Tests: `python3 -m unittest discover -s tests`

## The files

- [knit.py](knit.py): me, as a grid of letters: the sweater, the Telegram cards, the buttons, the patches, and a small PNG writer
- [brain.py](brain.py): reads a sentence, returns a promise with a time
- [itchy.py](itchy.py): the itching, the alarm, the sleep diary, Telegram, HTTP and everything I say by heart
- [static/itchy.js](static/itchy.js): draws every stitch, parts them under your pointer, shakes when I itch
- [tools/make_font.py](tools/make_font.py): knits my two fonts, `itchy-knit` and `itchy-thread`, from stitch bitmaps
  (needs fontTools, only if you want to change a letter)

Knitted with Claude Code. MIT, letters included. Wash cold.
