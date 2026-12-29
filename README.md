# Streamantix

Twitch chat bot to play a Cemantix-like semantic word guessing game.

Players guess a secret word by submitting words in chat. The bot uses word embeddings
(via Gensim) to score each guess based on its semantic similarity to the target word.

## Requirements

- Python 3.12+
- [Poetry](https://python-poetry.org/) for dependency management
- A Twitch account (with either a manually generated OAuth token **or** a
  registered Twitch Developer application for the full OAuth flow)

## Setup

1. **Install dependencies**

   ```bash
   poetry install
   ```

2. **Configure environment variables**

   Copy the example environment file and fill in your values:

   ```bash
   cp .env.example .env
   ```

   | Variable | Description | Default |
   | -------- | ----------- | ------- |
   | `TWITCH_TOKEN` | Manual OAuth token (`oauth:…`) — optional if using OAuth flow | — |
   | `TWITCH_CHANNEL` | Twitch channel name to join — **required** | — |
   | `TWITCH_CLIENT_ID` | Twitch app client ID (OAuth flow) | — |
   | `TWITCH_CLIENT_SECRET` | Twitch app client secret (OAuth flow) | — |
   | `TWITCH_REDIRECT_URI` | OAuth redirect URI | `http://localhost:4343/callback` |
   | `TWITCH_SCOPES` | Space-separated OAuth scopes | `chat:read chat:edit` |
   | `TWITCH_TOKEN_PATH` | Path to the JSON token storage file | `.secrets/twitch_tokens.json` |
   | `COMMAND_PREFIX` | Prefix for bot commands | `!sx` |
   | `COOLDOWN` | Cooldown between guesses (seconds) | `5` |
   | `DIFFICULTY` | Game difficulty (`easy`=facile, `hard`=difficile) | `easy` |
   | `MODEL_PATH` | Path to the Word2Vec binary model file | `models/frWac_no_postag_no_phrase_700_skip_cut50.bin` |
   | `OVERLAY_ENABLED` | Start the web overlay server | `false` |
   | `OVERLAY_PORT` | TCP port for the overlay server | `8080` |

## Twitch Authentication

There are two ways to authenticate the bot with Twitch.

### Option A — Manual token (quick start)

Set `TWITCH_TOKEN` to an OAuth token you generate manually:

```env
TWITCH_TOKEN=oauth:xxxxxxxxxx
```

The bot will use this token directly, skipping the OAuth flow entirely.

### Option B — OAuth Authorization Code flow (recommended)

This approach lets the bot obtain and automatically refresh tokens without
you ever copying a token manually.

#### 1. Create a Twitch Developer application

1. Go to <https://dev.twitch.tv/console/apps> and click **Register Your Application**.
2. Fill in a name (e.g. `streamantix-bot`) and set the **OAuth Redirect URL** to
   `http://localhost:4343/callback` (or whatever you set `TWITCH_REDIRECT_URI` to).
3. Choose **Chat Bot** as the category, then click **Create**.
4. Copy the **Client ID** and generate a **Client Secret**.

#### 2. Configure your `.env`

```env
# Leave TWITCH_TOKEN unset (or remove it entirely)
TWITCH_CLIENT_ID=<your_client_id>
TWITCH_CLIENT_SECRET=<your_client_secret>
TWITCH_REDIRECT_URI=http://localhost:4343/callback
TWITCH_SCOPES=chat:read chat:edit
TWITCH_TOKEN_PATH=.secrets/twitch_tokens.json
TWITCH_CHANNEL=your_channel_name
```

#### 3. First-time login

Run the dedicated login command once:

```bash
poetry run python main.py auth-login
```

This will:

1. Print an authorization URL — open it in your browser.
2. Start a temporary local HTTP server on port 4343.
3. After you click **Authorize** on the Twitch page, capture the code and
   exchange it for an `access_token` + `refresh_token`.
4. Save the tokens to `.secrets/twitch_tokens.json` (automatically gitignored).

#### 4. Normal startup

```bash
poetry run python main.py
```

On each start the bot:

- Loads the stored token.
- Uses it if still valid (more than 5 minutes remaining).
- Refreshes it automatically if it is near expiry or expired.
- Falls back to the full login flow only if the refresh token is also invalid.

The `.secrets/` directory is gitignored to prevent accidentally committing tokens.

1. **Download the word embedding model**

   ```bash
   poetry run python download_model.py
   ```

   This downloads the required French Word2Vec model into the `models/`
   directory (which is not versioned).

   ### Model details

   | Property | Value |
   | -------- | ----- |
   | Filename | `frWac_no_postag_no_phrase_700_skip_cut50.bin` |
   | Source | <https://embeddings.net/embeddings/frWac_no_postag_no_phrase_700_skip_cut50.bin> |
   | Format | Binary Word2Vec (gensim `KeyedVectors`) |
   | Approx. size | ~1 GB |
   | Licence | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) — please attribute *ATILF / CNRS & Université de Lorraine* |

   To use a different model, set the `MODEL_PATH` environment variable before
   starting the bot:

   ```bash
   MODEL_PATH=/path/to/your/model.bin poetry run python main.py
   ```

## Comparing word embedding models

The benchmark compares the current 700-dimensional skip-gram model with
Fauconnier's 500-dimensional CBOW `cut100` model. Run the following commands
from the repository root; the model files and datasets remain untracked:

```bash
mkdir -p models
curl -fL -o models/frWac_no_postag_no_phrase_700_skip_cut50.bin \
  https://huggingface.co/Word2vec/fauconnier_frWac_no_postag_no_phrase_700_skip_cut50/resolve/21dec8bc26c968ae2955d4f2a2cce0c422686fef/frWac_no_postag_no_phrase_700_skip_cut50.bin
curl -fL -o models/frWac_no_postag_no_phrase_500_cbow_cut100.bin \
  https://huggingface.co/Word2vec/fauconnier_frWac_no_postag_no_phrase_500_cbow_cut100/resolve/4ddd670492087ed599301811c74ef2bc82ac08e1/frWac_no_postag_no_phrase_500_cbow_cut100.bin
curl -fL -o models/fr-ws353.dataset \
  https://raw.githubusercontent.com/siabar/Multilingual_Wordpairs/c16e559f64d7c8447c415092ea66c25917b5b81c/Gold_Standards/fr-ws353.dataset
curl -fL -o models/fr-simlex.dataset \
  https://raw.githubusercontent.com/siabar/Multilingual_Wordpairs/c16e559f64d7c8447c415092ea66c25917b5b81c/Gold_Standards/fr-simlex.dataset
OPENBLAS_NUM_THREADS=1 poetry run python benchmark_models.py \
  --models models/frWac_no_postag_no_phrase_700_skip_cut50.bin \
           models/frWac_no_postag_no_phrase_500_cbow_cut100.bin \
  --ws353 models/fr-ws353.dataset --simlex models/fr-simlex.dataset
```

The JSON report lists the models in command-line order. For each dataset it
reports coverage, Spearman correlation with the reference scores, and the
fraction of correctly ordered guesses sharing a target. Quality metrics use
only pairs known by **both** models. Tied reference scores are excluded from
the ordering metric; tied model predictions count as incorrect. The report
also includes the coverage of each game difficulty list, model file size,
loading time, and median `score_guess` latency for up to five fixed pairs.
Timings depend on the machine, BLAS settings, and filesystem cache.

The [Indra translated datasets](https://github.com/siabar/Multilingual_Wordpairs)
translate and review the original English WordSim-353 and SimLex-999 pairs;
their scores are not new French judgments. WordSim measures relatedness, while
SimLex emphasizes similarity. Multi-word, hyphenated, and identical pairs are
excluded because they do not represent distinct single-word guesses. These
datasets are imperfect proxies for actual gameplay: inspect neighbors and
play-test before changing the default model.

### Recorded comparison and recommendation

On 2026-12-29, using Python 3.12.13, Gensim 4.4.0, SciPy 1.17.1 and
one OpenBLAS thread on an Intel Core i7-5600U:

| Metric | 700 skip-gram (current) | 500 CBOW cut100 |
| ------ | ----------------------- | --------------- |
| WordSim-353 Spearman (330 common pairs) | 0.547 | 0.513 |
| WordSim shared-target ordering (637 comparisons) | 70.2% | 70.6% |
| SimLex-999 Spearman (874 common pairs) | 0.183 | 0.201 |
| SimLex shared-target ordering (1,640 comparisons) | 57.0% | 56.5% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 30/30 |
| WordSim eligible pairs covered | 331/334 | 330/334 |
| SimLex eligible pairs covered | 874/882 | 874/882 |
| Model file | 518 MB | 240 MB |
| Load time (one run) | 6.18 s | 2.64 s |
| Median score latency (five pairs) | 1.65 s | 0.34 s |

**Recommendation:** try 500 CBOW cut100 first for its smaller file and lower
measured latency. The semantic results are mixed and the translated datasets
are not a gameplay test, so this is a provisional choice, not proof of better
game quality. The existing default is unchanged until its neighbors and
player experience are evaluated. The benchmark results apply only to the
specific model and dataset revisions linked above.

### Additional model comparisons

The same benchmark was run on 2026-12-29 against two additional Word2Vec
models, each compared independently with frWac 500 CBOW cut100:

```bash
curl -fL -o models/frWiki_no_phrase_no_postag_500_cbow_cut10.bin \
  https://huggingface.co/Word2vec/fauconnier_frWiki_no_phrase_no_postag_500_cbow_cut10/resolve/df3493cc84d9e99d35dbf3999f51e381a0582f06/frWiki_no_phrase_no_postag_500_cbow_cut10.bin
curl -fL -o models/french_word_vectors_v0.3.1.bin \
  https://github.com/thjbdvlt/french-word-vectors/releases/download/v0.3.1/vectors.bin
OPENBLAS_NUM_THREADS=1 poetry run python benchmark_models.py \
  --models models/frWac_no_postag_no_phrase_500_cbow_cut100.bin \
           models/frWiki_no_phrase_no_postag_500_cbow_cut10.bin \
  --ws353 models/fr-ws353.dataset --simlex models/fr-simlex.dataset
OPENBLAS_NUM_THREADS=1 poetry run python benchmark_models.py \
  --models models/frWac_no_postag_no_phrase_500_cbow_cut100.bin \
           models/french_word_vectors_v0.3.1.bin \
  --ws353 models/fr-ws353.dataset --simlex models/fr-simlex.dataset
```

| Metric | frWac 500 | frWiki 500 |
| ------ | --------- | ---------- |
| WordSim Spearman (301 common pairs) | 0.545 | 0.601 |
| WordSim shared-target ordering (531 comparisons) | 74.2% | 74.6% |
| SimLex Spearman (839 common pairs) | 0.210 | 0.253 |
| SimLex shared-target ordering (1,551 comparisons) | 56.7% | 57.4% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 28/30 |
| WordSim eligible pairs covered | 330/334 | 302/334 |
| SimLex eligible pairs covered | 874/882 | 839/882 |
| Model file | 240 MB | 134 MB |

| Metric | frWac 500 | French Word Vectors v0.3.1 |
| ------ | --------- | -------------------------- |
| WordSim Spearman (330 common pairs) | 0.513 | 0.377 |
| WordSim shared-target ordering (637 comparisons) | 70.6% | 63.3% |
| SimLex Spearman (872 common pairs) | 0.201 | 0.177 |
| SimLex shared-target ordering (1,636 comparisons) | 56.5% | 55.6% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 30/30 |
| WordSim eligible pairs covered | 330/334 | 331/334 |
| SimLex eligible pairs covered | 874/882 | 876/882 |
| Model file | 240 MB | 275 MB |

Common pairs differ between comparisons, so scores from different tables are
not directly comparable. frWiki is promising on shared pairs and is smaller,
but does not cover `impermanence` or `labyrinthique` in the hard list.
French Word Vectors covers the game lists but performs worse on these quality
metrics. Keep frWac 500 as the provisional recommendation until frWiki's
coverage and gameplay are addressed; no automatic default change is implied.
The [frWiki model](https://huggingface.co/Word2vec/fauconnier_frWiki_no_phrase_no_postag_500_cbow_cut10)
is labeled CC BY 3.0. The [French Word Vectors repository](https://github.com/thjbdvlt/french-word-vectors)
is GPL-3.0; check the model's redistribution terms separately.

The tested files' SHA-256 digests are
`b46da53cfd71fe0d508db39e71bfda8408ced648f79753af854b0fa600f7641c`
for frWiki and
`6a44973bbe8c105b5d3a15efee4ff583668bf6f66f819ef1eadca9196aee7049`
for French Word Vectors. GitHub did not provide a published digest for the
latter release; its hash identifies the file tested, not independent
verification of its integrity.

### Further frWac and Subs2Vec comparisons

The following comparisons use the same environment and datasets described
above. Download the two frWac files and the 100-dimensional CBOW Subs2Vec
model (context window 5); the latter is distributed as a compressed CSV:

```bash
curl -fL -o models/frWac_no_postag_no_phrase_500_skip_cut100.bin \
  https://huggingface.co/Word2vec/fauconnier_frWac_no_postag_no_phrase_500_skip_cut100/resolve/0eafb7289e80edb8c2e3511babc9bd8cdda1683d/frWac_no_postag_no_phrase_500_skip_cut100.bin
curl -fL -o models/frWac_non_lem_no_postag_no_phrase_500_skip_cut100.bin \
  https://huggingface.co/Word2vec/fauconnier_frWac_non_lem_no_postag_no_phrase_500_skip_cut100/resolve/17b902b2e86ecd44403a859832d4bdaaa237d1e1/frWac_non_lem_no_postag_no_phrase_500_skip_cut100.bin
curl -fL -o models/subs2vec_fr_100_5_cbow.csv.bz2 \
  'https://zenodo.org/records/22689114/files/fr_100_5_cbow_wxd.csv.bz2?download=1'
poetry run python convert_subs2vec.py \
  models/subs2vec_fr_100_5_cbow.csv.bz2 models/subs2vec_fr_100_5_cbow.bin
```

Use the benchmark command above with frWac 500 CBOW as the first model and
each new binary in turn as the second. The converter preserves the order of
the CSV, excluding keys containing whitespace because Word2Vec's binary
format uses whitespace as a separator. It rejects malformed or duplicate
keys rather than silently producing a partial model. The resulting ranking
therefore applies to the converted vocabulary, not the complete source CSV.
[Subs2Vec](https://zenodo.org/records/22689114) is distributed under CC BY 4.0.
The compressed CSV's published MD5 is `6c6a63cee038b14e58cdd8dcc081e0f0`.

| Metric | frWac 500 CBOW | frWac 500 Skip-gram |
| ------ | -------------- | ------------------- |
| WordSim Spearman (330 common pairs) | 0.513 | 0.555 |
| WordSim shared-target ordering (637 comparisons) | 70.6% | 69.9% |
| SimLex Spearman (874 common pairs) | 0.201 | 0.166 |
| SimLex shared-target ordering (1,640 comparisons) | 56.5% | 56.6% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 30/30 |
| WordSim eligible pairs covered | 330/334 | 330/334 |
| SimLex eligible pairs covered | 874/882 | 874/882 |
| Model file | 240 MB | 240 MB |
| Load time (one run) | 2.94 s | 2.17 s |
| Median score latency (five pairs) | 0.65 s | 0.50 s |

| Metric | frWac 500 CBOW | frWac 500 Skip-gram, non-lemmatized |
| ------ | -------------- | ----------------------------------- |
| WordSim Spearman (330 common pairs) | 0.513 | 0.542 |
| WordSim shared-target ordering (637 comparisons) | 70.6% | 70.0% |
| SimLex Spearman (872 common pairs) | 0.200 | 0.184 |
| SimLex shared-target ordering (1,635 comparisons) | 56.4% | 57.6% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 30/30 |
| WordSim eligible pairs covered | 330/334 | 330/334 |
| SimLex eligible pairs covered | 874/882 | 876/882 |
| Model file | 240 MB | 313 MB |
| Load time (one run) | 1.64 s | 2.23 s |
| Median score latency (five pairs) | 0.31 s | 0.94 s |

| Metric | frWac 500 CBOW | Subs2Vec 100 CBOW |
| ------ | -------------- | ----------------- |
| WordSim Spearman (330 common pairs) | 0.513 | 0.456 |
| WordSim shared-target ordering (637 comparisons) | 70.6% | 66.9% |
| SimLex Spearman (874 common pairs) | 0.201 | 0.223 |
| SimLex shared-target ordering (1,640 comparisons) | 56.5% | 58.4% |
| Easy / medium / hard target coverage | 40/40, 34/34, 30/30 | 40/40, 34/34, 30/30 |
| WordSim eligible pairs covered | 330/334 | 334/334 |
| SimLex eligible pairs covered | 874/882 | 882/882 |
| Model file | 240 MB | 372 MB converted |
| Load time (one run) | 2.82 s | 8.91 s |
| Median score latency (five pairs) | 0.69 s | 0.77 s |

The Subs2Vec conversion retained 906,997 vectors and skipped 18,136
whitespace-containing keys. It has wider coverage on these datasets and better
SimLex results, but worse WordSim results. It warrants a gameplay trial rather
than an automatic replacement.

The Skip-gram variants improve WordSim correlation but do not consistently
improve SimLex or shared-target ordering. These mixed results do not establish
one model as best for gameplay. Common-pair sets differ between comparisons.
The timings are illustrative single runs on a shared machine; the first
comparison also ran during other downloads and checksum verification.

## Word Lists

The `data/` directory contains the curated French words that the bot can pick as the
secret target word for each game round.

| File                   | Difficulty       | Description                     |
| ---------------------- | ---------------- | ------------------------------- |
| `interest_words_f.txt` | Facile (easy)    | Common, concrete everyday nouns |
| `interest_words_d.txt` | Difficile (hard) | Abstract or less frequent words |

Each file uses one word per line. Lines starting with `#` are treated as comments and
are ignored by the word loader. You can add, remove, or replace words freely — just keep
one word per line and ensure every word is present in your word2vec model vocabulary.

## Commands

All commands are prefixed with the configured `COMMAND_PREFIX` (default: `!sx`).

| Command | Who can use | Description |
| ------- | ----------- | ----------- |
| `!sx help` | Anyone | Show available commands |
| `!sx start [easy\|medium\|hard]` | Broadcaster only | Start a new game round. Defaults to the difficulty set with `setdifficulty` (initially `easy`) |
| `!sx guess <word>` | Anyone | Submit a guess for the current game |
| `!sx hint` | Anyone | Show the top 10 best guesses so far (proximity leaderboard) |
| `!sx status` | Anyone | Show current game status: attempts, best guess, and whether the word has been found |
| `!sx setprefix <prefix>` | Mod / Broadcaster | Change the command prefix (session only) |
| `!sx setcooldown <seconds>` | Mod / Broadcaster | Change the guess cooldown duration (session only) |
| `!sx setdifficulty <easy\|hard>` | Mod / Broadcaster | Set the difficulty for the **next** game (session only; does not affect the current game) |

### Examples

```text
!sx help
!sx start
!sx start hard
!sx guess maison
!sx hint
!sx status
!sx setprefix ?sx
!sx setcooldown 10
!sx setdifficulty hard
```

## Testing

The test suite is split into two layers:

| Layer | Location | What it covers |
| ----- | -------- | -------------- |
| Unit | `tests/unit/` | Individual classes and functions in isolation |
| Functional | `tests/functional/` | End-to-end scenarios: bot commands → game state → WebSocket payload received by an overlay client |

Shared fixtures and helpers live in `tests/conftest.py` (no Word2Vec model or Twitch
connection required — all external dependencies are replaced by lightweight fakes).

Run the full test suite:

```bash
poetry run pytest
```

Run only unit tests:

```bash
poetry run pytest tests/unit/
```

Run only functional tests:

```bash
poetry run pytest tests/functional/
```

Run with coverage report:

```bash
poetry run pytest --cov
```

## Changing the Command Prefix

By default the bot listens for commands starting with `!sx` (e.g. `!sx guess chat`).
You can configure a different prefix to avoid conflicts with other bots in the channel.

### At startup

Set `COMMAND_PREFIX` in your `.env` file before starting the bot:

```env
COMMAND_PREFIX=?sx
```

### At runtime (moderators and broadcaster only)

Use the `setprefix` command in Twitch chat:

```text
!sx setprefix ?sx
```

The change takes effect immediately for all subsequent messages in the session.
It is **not** persisted to the configuration file; the prefix resets to the value
in `.env` (or the default `!sx`) when the bot restarts.

Using a unique prefix is recommended if multiple bots share the same channel, so
that their commands do not interfere with each other.

## Stream Overlay

Streamantix includes a lightweight web overlay that can be added as a **Browser Source** in OBS Studio.
It displays live game information: best guess, last guess, attempt count, top-10 leaderboard, game status, and more.

### How to start the overlay

1. Enable the overlay in your `.env` file:

   ```env
   OVERLAY_ENABLED=true
   OVERLAY_PORT=8080   # optional, 8080 is the default
   ```

2. Start the bot as usual:

   ```bash
   poetry run python main.py
   ```

   The overlay server starts automatically alongside the bot on the configured port.

### OBS configuration

1. In OBS, add a new **Browser Source**.
2. Set the URL to:

   ```text
   http://localhost:8080/overlay
   ```

   If the bot is running on a different machine, replace `localhost` with the host's IP address and make sure port `8080` is reachable from the OBS machine.

3. Recommended browser source settings:
   - **Width**: 320 px
   - **Height**: 500 px
   - **Custom CSS**: `body { background: transparent; }` (already set by the overlay)
   - Enable **"Refresh browser when scene becomes active"** for reliability.

### Environment variables

| Variable          | Description                                    | Default |
| ----------------- | ---------------------------------------------- | ------- |
| `OVERLAY_ENABLED` | Set to `true` to start the overlay server      | `false` |
| `OVERLAY_PORT`    | TCP port for the overlay HTTP/WebSocket server | `8080`  |

### Network tips

- The overlay uses a WebSocket connection (`ws://<host>:<port>/ws`) for real-time updates.
- If OBS is on the same machine as the bot, use `localhost`.
- If running across machines, ensure the firewall allows inbound TCP on `OVERLAY_PORT`.
- The overlay page auto-reconnects every 3 seconds if the WebSocket drops.

## Running

```bash
poetry run python main.py
```

## Docker Deployment

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) 24+
- [Docker Compose](https://docs.docker.com/compose/) v2 (included with Docker Desktop)

### Build the image

```bash
docker build -t streamantix .
```

### Run with `docker run`

Create a `.env` file from the example (see [Setup](#setup)), then:

```bash
docker run --rm \
  --env-file .env \
  -v "$(pwd)/models:/app/models" \
  -v "$(pwd)/.secrets:/app/.secrets" \
  -p 4343:4343 \
  -p 8080:8080 \
  streamantix
```

- The first `-v` flag mounts a local `models/` directory into the container so the
  Word2Vec model is downloaded once and persisted across restarts.
- The second `-v` flag mounts `.secrets/` so OAuth tokens are persisted across restarts.
- The `-p 4343:4343` flag exposes the OAuth callback server (required for the first-time login flow).
- The `-p 8080:8080` flag is only necessary when `OVERLAY_ENABLED=true`.
- On the first run the model (~1 GB) is downloaded automatically. Subsequent
  starts skip the download if the file is already present in the mounted volume.

### First-time OAuth login inside Docker

When using the OAuth Authorization Code flow, the bot needs to complete an
interactive browser-based login on the first run. Use `docker compose run` with
the `--service-ports` flag so that port 4343 is accessible from your host:

```bash
docker compose run --service-ports streamantix python main.py auth-login
```

This starts a temporary local HTTP server inside the container on port 4343,
which is forwarded to your host. Open the printed authorization URL in your
browser, click **Authorize**, and the tokens will be saved to
`.secrets/twitch_tokens.json` on the host (via the mounted volume).

After the first login, start the bot normally:

```bash
docker compose up
```

### Run with Docker Compose

```bash
docker compose up
```

Docker Compose reads your `.env` file automatically, mounts `./models` and `./.secrets`
as persistent volumes, exposes the overlay port (default `8080`), and the OAuth
callback port (default `4343`).

To rebuild the image after code changes:

```bash
docker compose up --build
```

To run in the background:

```bash
docker compose up -d
docker compose logs -f   # stream logs
docker compose down      # stop and remove the container
```

### Persistent storage

The container writes the Word2Vec model to `/app/models` and OAuth tokens to
`/app/.secrets` inside the container. Mount host directories at those paths so
data survives container restarts:

```bash
# Named Docker volumes (recommended for production)
docker volume create streamantix-models
docker volume create streamantix-secrets
docker run --rm \
  --env-file .env \
  -v streamantix-models:/app/models \
  -v streamantix-secrets:/app/.secrets \
  streamantix
```

With Docker Compose the `./models` and `./.secrets` bind-mounts in `compose.yaml`
serve the same purpose for local development.

### Docker environment variables

All variables are documented in `.env.example`. The table below summarises the
most important ones:

| Variable | Description | Default |
| -------- | ----------- | ------- |
| `TWITCH_TOKEN` | Manual OAuth token (`oauth:…`) — optional if using OAuth flow | — |
| `TWITCH_CHANNEL` | Twitch channel name to join — **required** | — |
| `TWITCH_CLIENT_ID` | Twitch app client ID (OAuth flow) | — |
| `TWITCH_CLIENT_SECRET` | Twitch app client secret (OAuth flow) | — |
| `TWITCH_REDIRECT_URI` | OAuth redirect URI — set to `http://localhost:4343/callback` for local Docker | `http://localhost:4343/callback` |
| `TWITCH_SCOPES` | Space-separated OAuth scopes | `chat:read chat:edit` |
| `TWITCH_TOKEN_PATH` | Path to the JSON token storage file inside the container | `.secrets/twitch_tokens.json` |
| `COMMAND_PREFIX` | Prefix for bot commands | `!sx` |
| `COOLDOWN` | Cooldown between guesses (seconds) | `5` |
| `DIFFICULTY` | Game difficulty (`easy` / `hard`) | `easy` |
| `MODEL_PATH` | Path to the Word2Vec binary model inside the container | `models/frWac_no_postag_no_phrase_700_skip_cut50.bin` |
| `OVERLAY_ENABLED` | Set to `true` to start the web overlay server | `false` |
| `OVERLAY_PORT` | TCP port for the overlay HTTP/WebSocket server | `8080` |
| `OAUTH_CALLBACK_PORT` | Host-side port mapped to the container's OAuth callback server (port 4343) | `4343` |

### Troubleshooting

| Symptom | Likely cause | Fix |
| ------- | ------------ | --- |
| Container exits immediately with *"Required environment variable … is not set"* | `.env` file not passed or incomplete | Add `--env-file .env` to `docker run`, or verify all required variables in `compose.yaml` |
| Model download fails / times out | No internet access from the container | Ensure outbound HTTPS is allowed, or pre-download the model and place it in the mounted `models/` directory |
| Overlay not reachable from OBS | Port not published | Add `-p 8080:8080` to `docker run` or check the port mapping in `compose.yaml`; check firewall rules |
| OAuth callback not reachable | Port 4343 not published | Add `-p 4343:4343` to `docker run`, or set `OAUTH_CALLBACK_PORT` in your `.env` to customise the host port used by both `docker compose up` and `docker compose run --service-ports` |
| Permission denied writing to `models/` or `.secrets/` | Volume mounted as read-only or wrong ownership | Ensure the host directories are writable by UID 1000 (`chown -R 1000:1000 ./models ./.secrets`) |

## Project Structure

```text
streamantix/
├── auth/              # Twitch OAuth Authorization Code flow
│   └── twitch_auth.py # TokenManager: login, refresh, storage
├── bot/               # Twitch bot integration
│   ├── bot.py         # Bot definition and commands
│   └── cooldown.py    # Per-user cooldown logic
├── game/              # Game logic
│   ├── engine.py      # SemanticEngine (Word2Vec) and GameEngine (state/scoring)
│   └── word_utils.py  # Word loading, cleaning, and normalisation utilities
├── overlay/           # Web overlay for OBS
│   ├── server.py      # Starlette WebSocket + HTTP server
│   ├── state.py       # Game-state serialisation for the overlay
│   └── static/
│       └── index.html # OBS browser-source overlay page
├── data/              # Curated French word lists used as target words
│   ├── interest_words_f.txt  # Easy (facile) word list
│   └── interest_words_d.txt  # Hard (difficile) word list
├── models/            # Word embedding models (not versioned)
├── tests/             # Test suite
├── config.py          # Configuration loaded from environment
├── download_model.py  # Helper to download the embedding model
└── main.py            # Entry point
```

## License

AGPL-3.0-or-later
