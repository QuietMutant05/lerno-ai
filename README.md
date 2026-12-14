# Lerno.ai: a Grounded AI Tutor

Ask a question, get a short lesson or an animation, and see exactly which source backs every sentence. Lerno retrieves Wikipedia articles (or your own notes), asks Claude for an answer **with a citation on every sentence**, then **checks those citations automatically** and sends the answer back for one repair round if anything is unsupported. For animations, it writes Manim code and runs a **static safety check** before anything is rendered.

This is a rebuild of the hackathon version of Lerno (RAG over Wikipedia with LangChain, LLM-written Manim scripts, a chatbot). The rebuild focuses on the two things that break AI tutors in practice: made-up facts and unsafe generated code.

## Try it in the browser

`make web` starts a Mac-style website on http://localhost:7860 (the `Dockerfile` runs the same thing as a Hugging Face Docker Space):

- **Ask Lerno:** type a question and see which Wikipedia passages (or sample notes) it would answer from, with how the exact-word search and the meaning search each ranked them. With Claude access on the server, it then writes the answer with a source number on every sentence and flags anything unsupported.
- **Fact checker:** edit a source and an answer, tap which source each sentence cites, and watch the four grounding rules pass or flag each sentence. Examples include a made-up number and facts with no citation.
- **Code safety scanner:** paste Manim code and see the exact lines that would be blocked before rendering.

Everything except writing answers runs free with no API key. Live answers turn on when `ANTHROPIC_API_KEY` is set, and each visitor is limited to 15 an hour to keep the bill small.

### Why it matters

Students already learn from chatbots that state wrong facts with full confidence. Lerno makes every sentence checkable: students see the source, teachers can point it at their own notes so it stays on syllabus, and edtech teams get a "cite and verify" layer they can put in front of any model.

## What it does

| Endpoint | Input | Output |
|---|---|---|
| `POST /ask` | a question | an answer, sentence by sentence, each with source ids, plus a grounding report |
| `POST /lesson` | a topic and a level | objectives, sections and a multiple-choice quiz, all cited and checked |
| `POST /animate` | a concept | a Manim scene, narration lines, and whether it passed the safety check |
| `POST /manim/validate` | any Manim code | safety errors, if any |

## Architecture

```
question ─► source: Wikipedia API search + plain-text extracts (or a local folder of notes)
         ─► chunking: sentence-aligned chunks of ~900 characters that keep their section heading
         ─► hybrid retrieval: BM25 (exact terms) + TF-IDF bigram cosine (softer match), reciprocal-rank fusion
         ─► top 6 chunks, numbered [id] (Title › Section)
         ─► Claude, structured output: every sentence = {text, citations: [ids]}
         ─► grounding check per sentence:
               • every cited id must be a chunk we actually supplied
               • a factual sentence must cite something
               • ≥ 60% of its content words must appear in the cited chunks
               • every number in it must appear in the cited chunks
         ─► if anything fails: one repair round with the exact problems listed
         ─► answer + sources + grounded ratio + any sentence still unsupported

concept ─► Claude writes a Manim scene ─► AST safety check (never executes it):
               allowlisted imports only (manim, math, numpy, random ...), no eval/exec/open/__import__,
               no os/sys/subprocess/socket, no dunder attributes, must define the Scene with construct()
         ─► one repair round with the errors ─► code + "safe_to_render"
```

### Design choices

- **Structured outputs instead of free text.** The model returns a Pydantic schema, so citations are data that code can check, not markdown to parse.
- **A simple, transparent grounding check.** Word overlap and exact number matching are easy to explain and catch the common failures (invented numbers, wrong citations, claims from outside the sources). They do not catch subtle paraphrase errors; an NLI model or an LLM judge is the next step.
- **Sources are data, not instructions.** The system prompts say so explicitly, and retrieved text is placed in a clearly delimited block, to reduce prompt-injection risk from web pages.
- **Generated code is untrusted.** The safety check is necessary but not sufficient; the README and API both say to render inside a container with no network and a timeout.
- **Model access.** Claude through the official `anthropic` SDK, with effort set per request and server-side refusal fallbacks enabled. The default is a Sonnet model for speed and cost in an interactive app; set `LERNO_MODEL` to any Claude model id to change it.

## Tests (run offline, no API key)

25 tests cover chunking, retrieval quality on a small sample corpus, every grounding rule, every safety rule, the repair loops for answers, lessons and animations (with a fake model), the API, the website, and the exact request sent to the Claude API (checked against a mock HTTP transport).

```bash
make install
make test
```

## Run it for real

You need Claude API access. Sign in once with `ant auth login` (browser sign-in, no key to copy), or set `ANTHROPIC_API_KEY` in your shell. Keys never go in this repo.

```bash
make serve                                   # Wikipedia + Claude on http://localhost:8003
curl -X POST localhost:8003/ask -H 'content-type: application/json' \
     -d '{"question": "Why can a large learning rate make gradient descent diverge?"}'

make serve-local                             # answers only from the files in sample_corpus/
python scripts/ask.py "overfitting" --local sample_corpus --lesson
python scripts/ask.py "how a dot product measures similarity" --animate > scene.json
```

To render an animation, install Manim separately, save the returned `code` to a file and run `manim -pql scene.py ConceptScene`, ideally inside Docker.

## Repository map

| Path | What it gives you |
|---|---|
| `src/lerno/sources.py` | Wikipedia search and article text, or a local folder of notes |
| `src/lerno/chunking.py` | Section-aware, sentence-aligned chunking |
| `src/lerno/retrieval.py` | Hybrid BM25 + TF-IDF retrieval with reciprocal-rank fusion |
| `src/lerno/schemas.py` | The structured outputs: cited sentences, lessons, quizzes, Manim scenes |
| `src/lerno/prompts.py` | All system prompts in one place |
| `src/lerno/llm.py` | Claude client (structured output, effort, refusal fallback) and a fake model for tests |
| `src/lerno/grounding.py` | Per-sentence citation and support checks |
| `src/lerno/manim_safety.py` | Static safety check for generated Manim code |
| `src/lerno/tutor.py` | The pipeline: retrieve, generate, verify, repair |
| `src/lerno/api.py` | FastAPI service |
| `web/` | The Mac-style website: `server.py` (FastAPI) and `static/` (HTML, CSS, JavaScript, no outside assets) |
| `scripts/ask.py` | Command-line demo |
| `sample_corpus/` | Three short notes used by the tests and `make serve-local` |
| `tests/` | Offline tests, run by GitHub Actions on every push |

## Next steps

- Evaluate grounding on a labelled set (for example questions with known answers in Wikipedia) and report the share of fully supported answers, before and after the repair round.
- Replace TF-IDF with a sentence-embedding model and add a cross-encoder re-ranker.
- Swap the word-overlap check for an entailment (NLI) model.
- Render animations in a sandboxed worker queue and cache them.

## License

MIT
